/** Reproduce the synthetic calibration experiment with the browser's actual WebAssembly module. */
import { readFileSync, writeFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { strict as assert } from 'node:assert'
import {
  createSolver,
  demoCamera,
  demoLens,
  distance,
  offsetMarks,
  rotate,
  sub,
  throughLens,
} from '../ui/pose.ts'
const json = (path) => JSON.parse(readFileSync(path, 'utf8'))
const bytes = readFileSync('spatial/sightline_pose.wasm')
const version = json('spatial/version.json')
assert.equal(createHash('sha256').update(bytes).digest('hex'), version.sha256)
const solve = await createSolver(bytes)
const scene = json('demo/scene.json')
const pixels = scene.layout.corners.map(([u, v]) => [u * 1280, v * 720])
for (const folder of ['rotation', 'subtle'])
  assert.deepEqual(json('demo/' + folder + '/scene.json').layout.corners, scene.layout.corners)
const input = { ...demoLens, pixels }
const seed = 261225
// Same random displacements per axis at each scale.
const draws = 1000
let s = seed
const random = () => ((s = (Math.imul(1664525, s) + 1013904223) >>> 0) / 4294967296) * 2 - 1
const noise = Array.from({ length: draws }, () => Array.from({ length: 4 }, () => [random(), random()]))
const round = (x) => Number(x.toFixed(7))
const target = [0.72 - 0.232, 1.375 - 1.04, -0.015]
const truth = sub(target, demoCamera)
const direction = truth.map((x) => x / Math.hypot(...truth))
const error = (pose) => 1000 * distance(pose.position, demoCamera)
const estimate = (p) => {
  const pose = solve(p)
  if (!pose) return null
  const optical = rotate(pose.rotation, [0, 0, -1])
  const theta = Math.acos(
    Math.min(
      1,
      Math.max(
        -1,
        optical.reduce((a, x, i) => a + x * direction[i], 0),
      ),
    ),
  )
  return {
    solver: pose.variant,
    position_m: pose.position.map(round),
    position_error_mm: round(error(pose)),
    rms_px: round(pose.rms),
    direction_error_deg: round((theta * 180) / Math.PI),
  }
}
const ideal = estimate(input)
assert.ok(ideal.position_error_mm < 0.1 && ideal.rms_px < 0.005 && ideal.direction_error_deg < 0.001)
const centre = throughLens(target, solve(input), input)
assert.ok(Math.hypot(centre[0] - 640, centre[1] - 360) < 0.01)
function stats(list) {
  list.sort((a, b) => a - b)
  const q = (t) => round(list[Math.ceil(t * list.length) - 1])
  return { median: q(0.5), p95: q(0.95), maximum: q(1) }
}
function markError(px) {
  const solved = noise
    .map((jitter) =>
      solve({
        ...input,
        pixels: pixels.map(([x, y], i) => [x + px * jitter[i][0], y + px * jitter[i][1]]),
      }),
    )
    .filter(Boolean)
  return {
    px,
    solved: solved.length,
    position_error_mm: stats(solved.map(error)),
    rms_px: stats(solved.map((p) => p.rms)),
    solvers: Object.fromEntries(
      ['Iterative', 'SQPnP', 'EPnP'].map((method) => [
        method,
        solved.filter((p) => p.variant === method).length,
      ]),
    ),
  }
}
const report = {
  schema: 'sightline-pose/1',
  ...version,
  geometry: { image_pixels: [1280, 720], input, truth_position_m: demoCamera, truth_aim_m: target },
  ideal,
  seed,
  draws,
  uniform_mark_error: [1, 2, 5, 10].map(markError),
  fixed_offsets: [1, 2, 5, 10].map((px) => ({ px, ...estimate(offsetMarks(input, px)) })),
  focal_scale: [0.95, 1.05].map((scale) => ({
    scale,
    ...estimate({ ...input, fx: input.fx * scale, fy: input.fy * scale }),
  })),
  shelf_scale: [0.95, 1.05].map((scale) => ({
    scale,
    ...estimate({ ...input, width: input.width * scale, height: input.height * scale }),
  })),
}
const path = 'docs/pose-results.json'
if (process.argv.includes('--write')) writeFileSync(path, JSON.stringify(report, null, 2) + '\n')
else assert.deepEqual(report, json(path))
console.log('Checked PnPLab position, direction, centre and controlled perturbations.')
console.table(
  report.uniform_mark_error.map((m) => ({ px: m.px, solved: m.solved, ...m.position_error_mm })),
)
console.table([...report.focal_scale, ...report.shelf_scale])

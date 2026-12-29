/** Run the same Auki WASM module and projection as the reviewer build, with no browser. */
import { readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { strict as assert } from 'node:assert'
import { createSolver, demoLens, throughLens } from '../../ui/pose.ts'

const read = (name) => JSON.parse(readFileSync(name, 'utf8'))
const bytes = readFileSync('spatial/sightline_pose.wasm')
assert.equal(createHash('sha256').update(bytes).digest('hex'), read('spatial/version.json').sha256)
const solve = await createSolver(bytes)
const points = read(0)
assert.equal(points.length, 5)
function capture(corners) {
  const pixels = corners.map(([u, v]) => [u * 1280, v * 720])
  const input = { ...demoLens, pixels }
  const pose = solve(input)
  assert.ok(pose, 'Auki PnP Lab could not locate the shelf')
  const projected_px = points.map((p) => throughLens(p, pose, input))
  assert.ok(projected_px.every((pair) => pair?.every(Number.isFinite)))
  return {
    pixels,
    position_m: pose.position,
    rotation_xyzw: pose.rotation,
    solver: pose.variant,
    projected_px,
  }
}
const ideal = capture(read('demo/scene.json').layout.corners)
const qr = capture(read('docs/batch-results.json').cases[0].layout.corners)
console.log(JSON.stringify({ ideal, qr }))

/** Run the setup scanner and camera solver on a controlled family of renders. */
import { readFileSync, writeFileSync } from 'node:fs'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import init from '../spatial/markers/sightline_marks.js'
import { decodeMarks, scanMarks } from '../ui/markerGeometry.ts'
import { createSolver, demoCamera, demoLens, distance } from '../ui/pose.ts'
const json = (path) => JSON.parse(readFileSync(path, 'utf8'))
const bytes = readFileSync('spatial/markers/sightline_marks_bg.wasm')
const sha = (data) => createHash('sha256').update(data).digest('hex')
const version = json('spatial/markers/version.json')
assert.equal(sha(bytes), version.sha256)
const api = await init({ module_or_path: bytes })
const solve = await createSolver(readFileSync('spatial/sightline_pose.wasm'))
const folder = '.local/card-trials/'
const round = (x) => Number(x.toFixed(5))
const retry = process.argv.includes('--retry')
const records = []
for (const test of json(folder + 'cases.json')) {
  const { name, width, height, file, expectation } = test
  const data = readFileSync(folder + file)
  const output = (retry ? scanMarks : decodeMarks)(api, data, width, height)
  const { found, duplicates, corners, reason } = output
  const row = { name, width, height, expectation, found, duplicates, reason }
  if (retry) row.attempts = output.attempts
  if (corners) {
    const pixels = corners.map(([x, y]) => [x * 1280, y * 720])
    const pose = solve({ ...demoLens, pixels })
    // Keep annotation access out of decode and pose estimation.
    const gt = json('demo/scene.json').layout.corners
    const errors = pixels.map(([x, y], i) => Math.hypot(x - gt[i][0] * 1280, y - gt[i][1] * 720))
    row.centres_px = pixels.map((p) => p.map(round))
    row.errors_px = errors.map(round)
    row.max_error_px = round(Math.max(...errors))
    row.camera_error_mm = pose ? round(1000 * distance(pose.position, demoCamera)) : null
    row.camera_rms_px = pose ? round(pose.rms) : null
  }
  records.push(row)
}
console.table(
  records.map(({ name, found, reason, max_error_px, camera_error_mm }) => ({
    name,
    tags: found.length,
    reason,
    max_error_px,
    camera_error_mm,
  })),
)
const report = {
  schema: 'sightline-markers/1',
  ...version,
  setup_sha256: sha(readFileSync('demo/registration/setup.png')),
  pose_sha256: json('spatial/version.json').sha256,
  master_size: [1280, 720],
  records,
}
const path = retry ? 'docs/marker-retry.json' : 'docs/marker-results.json'
if (process.argv.includes('--write')) writeFileSync(path, JSON.stringify(report, null, 2) + '\n')
else assert.deepEqual(report, json(path))
assert.equal(records.length, 18)
for (const row of records.filter((r) => r.expectation !== 'complete')) {
  assert.equal(row.reason, row.expectation, row.name)
}

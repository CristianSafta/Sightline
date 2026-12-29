/** Scan exposures in order, with no true corners or test points in the input. */
import { readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import assert from 'node:assert/strict'
import init from '../../spatial/markers/sightline_marks.js'
import { decodeMarks } from '../../ui/markerGeometry.ts'
import { createSolver, demoLens } from '../../ui/pose.ts'

const sha = (bytes) => createHash('sha256').update(bytes).digest('hex')
function verified(dir, file) {
  const bytes = readFileSync(dir + file)
  assert.equal(sha(bytes), JSON.parse(readFileSync(dir + 'version.json', 'utf8')).sha256)
  return bytes
}
const solve = await createSolver(verified('spatial/', 'sightline_pose.wasm'))
const scanner = await init({ module_or_path: verified('spatial/markers/', 'sightline_marks_bg.wasm') })
const raw = readFileSync(0)
const split = raw.indexOf(10)
const specs = JSON.parse(raw.subarray(0, split))
const frames = raw.subarray(split + 1)
const size = 1280 * 720
assert.ok(specs.length && frames.length === size * specs.length)
const px = ([u, v]) => [1280 * u, 720 * v]
function detect({ shelf, shift, clipped }, i) {
  const gray = frames.subarray(size * i, size * (i + 1))
  const { quads, duplicates, corners, reason } = decodeMarks(scanner, gray, 1280, 720)
  const record = { sha256: sha(gray), clipped, quads: quads.map((q) => q?.map(px) ?? null), duplicates }
  if (!shelf) return record
  if (!corners) return { ...record, reason, pose: null }
  const input = {
    ...demoLens,
    cx: demoLens.cx + shift[0],
    cy: demoLens.cy + shift[1],
    pixels: corners.map(px),
  }
  const fit = solve(input)
  if (!fit) return { ...record, reason: 'solve', pose: null }
  const pose = {
    position_m: fit.position,
    rotation_xyzw: fit.rotation,
    rms_px: fit.rms,
    solver: fit.variant,
  }
  return { ...record, reason: null, pose }
}
console.log(JSON.stringify({ sha256: sha(raw), frames: specs.map(detect) }))

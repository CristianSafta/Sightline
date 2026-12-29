/** Read packed 1280 × 720 grayscale frames. No synthetic geometry enters the detector. */
import { readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { strict as assert } from 'node:assert'
import init from '../../spatial/markers/sightline_marks.js'
import { decodeMarks } from '../../ui/markerGeometry.ts'

const sha = (bytes) => createHash('sha256').update(bytes).digest('hex')
const path = 'spatial/markers/'
const binary = readFileSync(path + 'sightline_marks_bg.wasm')
assert.equal(sha(binary), JSON.parse(readFileSync(path + 'version.json', 'utf8')).sha256)
const scanner = await init({ module_or_path: binary })
const frames = readFileSync(0)
const size = 1280 * 720
assert.ok(frames.length && frames.length % size === 0)
const rows = []
for (let start = 0; start < frames.length; start += size) {
  const image = frames.subarray(start, start + size)
  const { found, duplicates, quads } = decodeMarks(scanner, image, 1280, 720)
  // A four-card placement is unavailable by design. Only test the individual field.
  if (duplicates.length) rows.push('duplicate')
  else if (!found.length) rows.push('missing')
  else if (found.length !== 1 || found[0] !== 'TL') rows.push('wrong')
  else rows.push(quads[0].map(([u, v]) => [1280 * u, 720 * v]))
}
console.log(JSON.stringify({ gray_sha256: sha(frames), rows }))

/** Reproduce the QR field-size check with the scanner and the same code used by the browser. */
import { build } from 'vite'
import { readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import assert from 'node:assert/strict'
import init from '../spatial/markers/sightline_marks.js'
import { scanMarks } from '../ui/markerGeometry.ts'

const hash = (data) => createHash('sha256').update(data).digest('hex')
const json = (file) => JSON.parse(readFileSync(file, 'utf8'))
const round = (number) => Number(number.toFixed(5))
const lab = 'spatial/markers/'
const bytes = readFileSync(lab + 'sightline_marks_bg.wasm')
const protocol = hash(readFileSync('docs/scale-protocol.md', 'utf8').replaceAll('\r\n', '\n'))
assert.equal(protocol, '2b384c59e30fcdc391b5d5db21bcf670548b5c5ac42f30da22251aa86aab0533')
assert.equal(hash(bytes), json(lab + 'version.json').sha256)
const wasm = await init({ module_or_path: bytes })
const outDir = resolve('.local/scale-script')
await build({
  configFile: false,
  publicDir: false,
  logLevel: 'error',
  build: {
    outDir,
    emptyOutDir: false,
    lib: { entry: resolve('ui/qrScale.ts'), formats: ['es'], fileName: () => 'scale.mjs' },
  },
})
const { cardScale } = await import(pathToFileURL(resolve(outDir, 'scale.mjs')).href)
const variants = [
  ['original', 1, 1],
  ['larger', 1.05, 1.05],
  ['smaller', 0.95, 0.95],
  ['wider', 1.05, 1],
  ['taller', 1, 1.05],
]
const inputDir = '.local/card-trials/'
const fresh = '.local/scale-inputs/'
const sources = process.argv.includes('--rendered') ? '.local/scale-views/' : 'tools/scene/scale/'
const allNew = ['front', 'left', 'high', 'small', 'one-small', 'raised']
const partial = process.argv.includes('--original')
const commands = json(inputDir + 'cases.json').map((c) => ({ ...c, folder: inputDir }))
if (!partial)
  for (const name of allNew)
    commands.push({ name, width: 1280, height: 720, file: name + '.gray', folder: fresh })
const read = (scan, x, y, reference = 126) =>
  cardScale(scan, { width: 1.44 * x, height: 0.76 * y }, reference)
function summarize(result) {
  const { min, max, median, alongWidth, alongHeight, widthError, heightError, worst } = result
  return Object.fromEntries(
    Object.entries({ min, max, median, alongWidth, alongHeight, widthError, heightError, worst }).map(
      ([k, v]) => [k, round(v)],
    ),
  )
}
const reference = json('docs/marker-retry.json').records
const records = []
for (const { folder, name, width, height, file } of commands) {
  const gray = readFileSync(folder + file)
  const scan = scanMarks(wasm, gray, width, height)
  const { found, attempts, duplicates, reason } = scan
  const record = { name, width, height, gray_sha256: hash(gray), found, attempts, duplicates, reason }
  if (folder === fresh) {
    record.render_sha256 = hash(readFileSync(sources + name + '.png'))
    record.render = json(sources + name + '.json')
    assert.equal(record.render.name, name)
  } else {
    const original = reference.find((c) => c.name === name)
    for (const field of ['found', 'attempts', 'duplicates', 'reason'])
      assert.deepEqual(record[field], original[field])
    const centres = scan.corners?.map(([x, y]) => [round(x * 1280), round(y * 720)])
    assert.deepEqual(centres, original.centres_px)
  }
  const nominal = read(scan, 1, 1)
  if (!nominal) {
    record.measurement = null
    record.unavailable = reason ?? 'geometry'
  } else {
    record.quads = scan.quads
    record.edges = nominal.cards.map(({ id, edges, median, alongWidth, alongHeight }) => ({
      id,
      mm: edges.map(round),
      median: round(median),
      alongWidth: round(alongWidth),
      alongHeight: round(alongHeight),
    }))
    record.measurement = Object.fromEntries(
      variants.map(([key, x, y]) => [key, summarize(read(scan, x, y))]),
    )
    if (name === 'small') record.measurement.actualPrint = summarize(read(scan, 1, 1, 119.7))
  }
  records.push(record)
}
const report = {
  schema: 'sightline-qr-scale/1',
  protocol_sha256: protocol,
  scanner_sha256: hash(bytes),
  setup_sha256: hash(readFileSync('demo/registration/setup.png')),
  reference_mm: 126,
  width_m: 1.44,
  height_m: 0.76,
  records,
}
for (const r of records) {
  const m = r.measurement?.original
  console.log(
    r.name,
    m
      ? [
          m.widthError,
          m.heightError,
          m.worst,
          r.measurement.larger.widthError,
          r.measurement.larger.heightError,
        ]
          .map((v) => v.toFixed(2))
          .join(' ')
      : r.unavailable,
  )
}
const output = 'docs/card-scale.json'
if (partial) {
  assert(!process.argv.includes('--write'))
  assert.equal(records.length, 18)
} else {
  assert.equal(records.length, 24)
  assert(!process.argv.includes('--write'), 'The measurement record is frozen.')
  assert.deepEqual(report, json(output))
}

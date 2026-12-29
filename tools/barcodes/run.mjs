/** Re-run the frozen phone benchmark locally. No archive member is extracted. */
import { chromium } from '@playwright/test'
import { createHash } from 'node:crypto'
import { readFileSync, existsSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import assert from 'node:assert/strict'
import { unzipSync } from 'fflate'
import { build } from 'vite'

const path = process.argv[2] ?? '.local/real-pack/medium_barcode_1d.zip'
const dest = process.argv[3] ?? '.local/real-pack/readings.json'
const hash = (b) => createHash('sha256').update(b).digest('hex')
const fileHash = (p) => hash(readFileSync(p, 'utf8').replaceAll('\r\n', '\n'))
const archive = readFileSync(path)
const pins = {
  source: hash(archive),
  protocol: fileHash('docs/barcode-protocol.md'),
  reader: fileHash('ui/packReader.ts'),
  wasm: hash(readFileSync('node_modules/zxing-wasm/dist/reader/zxing_reader.wasm')),
}
assert.deepEqual(pins, {
  source: '8824737b3345932bd00185cda97ba6a6e2d39756347a88e18c76b4a14c6b9749',
  protocol: '285381b8fab7013e5ebf7a0b97ab704ab40e7542470134a6b64bb36aa64034b9',
  reader: '5c85155166507d4b8efd5cbfdc5adb363a9d3b9011745e4de47d76b5f2c1b45a',
  wasm: '98354cd653ca45dd875673c34ab4b0e995672f3eda758d6ab79a1ed8b77811f1',
})
const files = unzipSync(archive, { filter: ({ name }) => /\.jpg(?:\.txt)?$/i.test(name) })
const names = Object.keys(files)
  .filter((k) => k.toLowerCase().endsWith('.jpg'))
  .sort()
assert.equal(names.length, 430)
const groups = new Map()
const items = names.map((name, i) => {
  const split = +name.split('/')[1].slice(-1)
  assert.equal(split, 1 + Math.floor(i / 215))
  const reference = new TextDecoder('utf-8', { fatal: true }).decode(files[name + '.txt']).trim()
  if (reference) {
    assert.match(reference, /^\d{13}$/)
    const sum = Array.from(reference).reduce((t, digit, j) => t + Number(digit) * (j % 2 ? 3 : 1), 0)
    assert.ok(sum > 0 && sum % 10 === 0 && !reference.startsWith('952'))
    if (!groups.has(reference)) groups.set(reference, groups.size + 1)
  }
  return { split, name, reference, id: groups.get(reference) ?? null }
})
assert.equal(groups.size, 52)
assert.equal(items.filter((i) => !i.reference).length, 3)

let single = 0
const result = await build({
  configFile: false,
  logLevel: 'error',
  plugins: [
    {
      name: 'single-pass-control',
      enforce: 'pre',
      transform(source, id) {
        if (!id.endsWith('/ui/packReader.ts?one')) return
        const steps = '[0, 30, -30, 15, -15, 45]'
        assert.equal(source.split(steps).length, 2)
        single++
        return source.replace(steps, '[0]')
      },
    },
  ],
  build: {
    minify: true,
    write: false,
    lib: { entry: resolve('tools/barcodes/probe.mjs'), formats: ['iife'], name: 'SightlineProbe' },
  },
})
assert.equal(single, 1)
const output = (Array.isArray(result) ? result[0] : result).output
assert.equal(output.length, 1)
const browser = await chromium.launch({
  channel:
    process.env.PLAYWRIGHT_CHANNEL ??
    (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined),
})
try {
  const page = await browser.newPage({ offline: true })
  const issues = []
  page.on('request', (r) => issues.push(r.url()))
  page.on('pageerror', (e) => issues.push(e.message))
  await page.addScriptTag({ content: output[0].code })
  assert.ok(await page.evaluate(() => typeof window.scan === 'function'))
  const rows = []
  console.log('Browser', browser.version(), 'with', items.length, 'original files.')
  for (const { split, name, reference, id } of items) {
    const results = await page.evaluate(
      (data) => window.scan(data),
      Buffer.from(files[name]).toString('base64'),
    )
    function label(reading) {
      if (reading === null) return 'error'
      if (!reading.length) return 'none'
      if (reading.length > 1) return 'multiple'
      if (reading[0].startsWith('952')) return 'reserved'
      if (!reference) return 'unscored'
      return reading[0] === reference ? 'hit' : 'wrong'
    }
    rows.push([split, id, ...results.map(label)])
    if (rows.length % 50 === 0) console.log(rows.length, 'complete')
  }
  assert.deepEqual(issues, [])
  const record = { pins, browser: browser.version(), rows }
  writeFileSync(dest, JSON.stringify(record) + '\n', { flag: 'wx' })
  console.log('Wrote', dest)
} finally {
  await browser.close()
}

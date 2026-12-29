/** Site-only module resolution. Standalone and installed builds keep the embedded reader. */
import { build, normalizePath } from 'vite'
import { fileURLToPath } from 'node:url'
import { readFileSync } from 'node:fs'
import assert from 'node:assert/strict'

const adapter = normalizePath(fileURLToPath(new URL('./web-reader.mjs', import.meta.url)))
assert.ok(process.argv[2], 'Expected an empty site build directory')
const { output } = await build({
  logLevel: 'error',
  build: { outDir: process.argv[2], emptyOutDir: false },
  resolve: {
    alias: {
      './packReader': adapter,
      'zxing-wasm/reader/zxing_reader.wasm?url&inline': adapter,
    },
  },
})
const entries = output.filter((f) => f.type === 'chunk')
assert.equal(entries.length, 1)
assert.ok(entries[0].code.includes('/api/reader.wasm'))
const reader = readFileSync('node_modules/zxing-wasm/dist/reader/zxing_reader.wasm')
assert.ok(!entries[0].code.includes(reader.subarray(0, 48).toString('base64')))

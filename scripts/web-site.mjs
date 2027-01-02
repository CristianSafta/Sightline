/** Build a clean copy for a distribution without reusing the developer's dist/. */
import { build, normalizePath } from 'vite'
import { fileURLToPath } from 'node:url'
import { readFileSync } from 'node:fs'
import assert from 'node:assert/strict'

const [outDir, mode] = process.argv.slice(2)
assert.ok(outDir, 'Expected an empty build directory')
assert.ok([undefined, '--installed', '--standalone'].includes(mode), 'Unknown distribution')
const outputOptions = { outDir, emptyOutDir: false }
if (mode === '--installed') {
  await build({ logLevel: 'error', build: outputOptions })
} else {
  // Both reviewer builds need a single script. Only the site loads the reader over HTTP.
  const adapter = normalizePath(fileURLToPath(new URL('./web-reader.mjs', import.meta.url)))
  const standalone = mode === '--standalone'
  const { output } = await build({
    logLevel: 'error',
    build: {
      ...outputOptions,
      manifest: false,
      modulePreload: false,
      rolldownOptions: { output: { codeSplitting: false } },
    },
    resolve: {
      alias: standalone
        ? {}
        : {
            './packReader': adapter,
            'zxing-wasm/reader/zxing_reader.wasm?url&inline': adapter,
          },
    },
  })
  const entries = output.filter((f) => f.type === 'chunk')
  assert.equal(entries.length, 1)
  assert.equal(entries[0].code.includes('/api/reader.wasm'), !standalone)
  const reader = readFileSync('node_modules/zxing-wasm/dist/reader/zxing_reader.wasm')
  assert.equal(entries[0].code.includes(reader.subarray(0, 48).toString('base64')), standalone)
}

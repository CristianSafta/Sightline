// Offline capture pass. Only the video and its presentation clock enter the picker.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { parseArgs } from 'node:util'
import { chromium } from '@playwright/test'
import ts from 'typescript'

const root = fileURLToPath(new URL('../', import.meta.url))
const {
  values: { reach },
} = parseArgs({ options: { reach: { type: 'string' } } })
assert.ok(
  reach === undefined || ['original', 'corrected'].includes(reach),
  'Use --reach original or --reach corrected',
)
const data = join(root, reach === 'corrected' ? 'demo/shopbench-reach' : 'demo/shopbench')
const paired = join(root, 'output/shopbench/reach/frames')
const digest = (bytes) => createHash('sha256').update(bytes).digest('hex')
const raw = readFileSync(join(data, 'manifest.json'))
const { cases, fps } = JSON.parse(raw)
const nearMiss = new Set([
  'stop_short',
  'two_misses',
  'retry',
  'switch_after_miss',
  'miss_grip_take',
  'two_misses_return',
  'two_misses_grip',
])
const dev = cases.filter((c) => c.split === 'dev' && (!reach || nearMiss.has(c.scenario)))
assert.equal(fps, 12)
assert.equal(dev.length, reach ? 42 : 144)
if (reach === 'corrected') assert.equal(cases.length, dev.length)
assert.equal(new Set(dev.map((c) => c.id)).size, dev.length)

// Load the original picker in dependency order without a dev server or an HTTP origin.
const source = {}
let script = 'const modules = {}; const require = key => modules[key];\n'
for (const name of ['actionSampler', 'productTrack', 'visitMoments', 'visitSelection', 'trackVideo']) {
  const path = 'ui/' + name + '.ts'
  const input = readFileSync(join(root, path), 'utf8').replaceAll('\r\n', '\n')
  source[path] = digest(input)
  const { outputText } = ts.transpileModule(input, {
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
  })
  script += 'modules["./' + name + '"] = {};\n'
  script += '((exports) => {\n' + outputText + '\n})(modules["./' + name + '"]);\n'
}
script += 'window.track = modules["./trackVideo"];'

async function select(page, row) {
  assert.match(row.id, /^[a-z0-9_-]+$/i)
  assert.equal(row.video, 'videos/' + row.id + '.mp4')
  const buffer = readFileSync(join(data, row.video))
  assert.equal(digest(buffer), row.sha256, 'Video digest mismatch for ' + row.id)
  const file = page.locator('input')
  await file.setInputFiles({ name: 'clip.mp4', mimeType: 'video/mp4', buffer })
  const result = await file.evaluate(async (input) => {
    const { scanVisit, spaced } = window.track
    const { samples, motion, proposal } = await scanVisit(input.files[0], new AbortController().signal)
    return {
      pts: samples.map((s) => s.actualSeconds),
      even5: spaced(samples.length),
      motion: motion.indices,
      key: proposal.indices,
      fallback: proposal === motion,
      warning: motion.warning,
    }
  })
  const { pts, ...selection } = result
  assert.equal(pts.length, row.frames, 'Incomplete decode for ' + row.id)
  for (const [i, t] of pts.entries()) {
    assert.ok(Math.abs(t - i / fps) <= 0.000002, 'Off-clock picture in ' + row.id + ' at ' + i)
  }
  // The denominator is odd so no half-frame tie is possible. The scoring pass
  // independently verifies these 12 indices against the Python app's sample_times.
  const even12 = Array.from({ length: 12 }, (_, i) => Math.round((i * (pts.length - 1)) / 11))
  return { id: row.id, verified_frames: pts.length, ...selection, even12 }
}

const browser = await chromium.launch({
  channel:
    process.env.PLAYWRIGHT_CHANNEL ??
    (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined),
})
try {
  const output = Array(dev.length)
  let next = 0,
    done = 0
  async function worker() {
    const page = await browser.newPage({ offline: true })
    await page.setContent('<input type="file">')
    await page.addScriptTag({ content: script })
    while (next < dev.length) {
      const i = next++
      output[i] = await select(page, dev[i])
      if (++done % 6 === 0) console.log('Verified', done, '/', dev.length, 'development videos')
    }
  }
  await Promise.all(Array.from({ length: reach ? 2 : 3 }, worker))
  const report = {
    version: 1,
    manifest_sha256: digest(raw),
    source_sha256: source,
    browser: browser.version(),
    playwright: createRequire(import.meta.url)('@playwright/test/package.json').version,
    typescript: ts.version,
    split: 'dev',
    fps,
    frame_base: 0,
    cases: output,
  }
  if (reach) mkdirSync(paired, { recursive: true })
  const path = reach ? join(paired, reach + '.json') : join(root, 'docs/shopbench-frames.json')
  writeFileSync(path, JSON.stringify(report) + '\n')
} finally {
  await browser.close()
}

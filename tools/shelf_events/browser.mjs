// Rerun the app's short-clip selector offline. No activity labels or server here.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readFileSync, existsSync, writeFileSync, mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { build } from 'vite'
import { chromium } from '@playwright/test'

const root = '.local/merl/shelf-events/short'
const mode = process.argv[2]
assert(['--prepare', '--sample', '--examples'].includes(mode))
const examples = mode === '--examples'
const hash = (b) => createHash('sha256').update(b).digest('hex')
const trials = examples
  ? Object.values(JSON.parse(readFileSync('demo/customer/films.json', 'utf8'))).map((row) => [
      { file: row.file, sha: row.sha256 },
    ])
  : mode === '--sample'
    ? [[{ file: 'part-0000.mp4' }]]
    : JSON.parse(readFileSync(join(root, 'manifest.json'), 'utf8')).recordings.map((r) => r.clips)
if (mode === '--prepare') assert.equal(trials.length, 28)
const bundle = await build({
  configFile: false,
  logLevel: 'error',
  build: {
    write: false,
    lib: { entry: 'tools/shelf_events/entry.mjs', name: 'Study', formats: ['iife'] },
  },
})
const chunks = (Array.isArray(bundle) ? bundle[0] : bundle).output.filter((x) => x.type === 'chunk')
assert.equal(chunks.length, 1)
const code = chunks[0].code
const inputs = Object.fromEntries(
  [
    'tools/shelf_events/browser.mjs',
    'tools/shelf_events/entry.mjs',
    'ui/edgeMotion.ts',
    'ui/trackVideo.ts',
    'ui/shelfScan.ts',
  ].map((p) => [p, hash(readFileSync(p, 'utf8').replace(/\r\n/g, '\n'))]),
)
const browser = await chromium.launch({
  channel:
    process.env.PLAYWRIGHT_CHANNEL ??
    (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined),
})
const faults = []
const config = { inputs, browser: browser.version() }
const target = join(root, examples ? 'examples' : 'browser')
let processed = 0,
  skips = 0
try {
  if (mode !== '--sample') mkdirSync(target, { recursive: true })
  const page = await browser.newPage({ offline: true })
  page.on('request', (r) => {
    if (!r.url().startsWith('blob:')) faults.push('Unexpected network')
  })
  page.on('pageerror', (e) => faults.push(e.message))
  await page.setContent('<input type="file">')
  await page.addScriptTag({ content: code })
  const input = page.locator('input')
  for (let i = 0; i < trials.length; i++) {
    let inspect = true
    for (const clip of trials[i]) {
      const { file, count, sha } = clip
      assert(
        examples
          ? /^visit-[AB]-(reach[AB]|grip[AB]|approach[AB]|idle)\.mp4$/.test(file)
          : /^part-\d{4}\.mp4$/.test(file),
      )
      const buffer = readFileSync(join(examples ? 'demo/customer' : root, file))
      const digest = hash(buffer)
      if (sha) assert.equal(digest, sha)
      const out = join(target, file + '.json')
      if (mode !== '--sample' && existsSync(out)) {
        const prior = JSON.parse(readFileSync(out, 'utf8'))
        assert.deepEqual(prior.config, config)
        assert.equal(prior.digest, digest)
        if (prior.result.checked) inspect = false
        if (prior.result.unreadable) skips++
        processed++
        continue
      }
      await input.setInputFiles({ name: 'local.mp4', mimeType: 'video/mp4', buffer })
      const start = Date.now()
      const result = await page.evaluate(
        async ({ examples, inspect, count }) => {
          const file = document.querySelector('input').files[0]
          const { scanVisit, withCustomerFrames, readShelfPreviews, suggestViews } = window.Study
          const signal = new AbortController().signal
          let result
          try {
            result = await scanVisit(file, signal)
          } catch (error) {
            return { unreadable: error.message }
          }
          const { samples } = result
          const list = await readShelfPreviews(samples, signal)
          const times = list.clock.map((t) => Math.round(t * 1e6))
          const frequencies = examples ? 24 : 30
          const frames = times.map((us) => Math.round((us * frequencies) / 1e6))
          if (
            !frames.every(
              (f, i) => Math.abs(times[i] - (1e6 * f) / frequencies) <= 2 && (!i || f > frames[i - 1]),
            )
          )
            throw Error('Unexpected sample clock.')
          if (frames[0] !== 0 || (count && frames.at(-1) !== count - 1)) throw Error('Missing endpoint.')
          const edge = examples ? { side: 'right', position: 0.6 } : { side: 'top', position: 0.46 }
          const views = suggestViews(list, edge)
          const suggestions = views.map(({ picked, clipped }) => ({
            picked: picked.map((i) => frames[i]),
            clipped,
          }))
          let checked = 0
          if (views.length && inspect) {
            await withCustomerFrames(file, signal, async (_, grab) => {
              let prior = -1
              for (const index of views[0].picked) {
                const sample = samples[index]
                const image = await createImageBitmap(sample.png)
                image.close()
                const frame = await grab(sample.requestedSeconds, prior, sample.actualSeconds)
                if (frame.actualSeconds !== sample.actualSeconds)
                  throw Error('Frame changed when reopening.')
                prior = sample.actualSeconds
                checked++
              }
            })
          }
          return { frames, times, suggestions, checked }
        },
        { examples, inspect, count },
      )
      const duration = Date.now() - start
      if (result.unreadable) skips++
      if (result.checked) inspect = false
      assert.deepEqual(faults, [])
      if (mode !== '--sample')
        writeFileSync(out, JSON.stringify({ config, digest, result }) + '\n', { flag: 'wx' })
      processed++
      if (mode === '--sample')
        console.log(
          'Browser',
          browser.version(),
          'took',
          duration,
          'ms',
          result.unreadable ?? 'decoded ' + result.frames.length + ' frames',
        )
      if (examples) console.log(file, result.unreadable ?? result.suggestions.map((v) => v.picked))
    }
    console.log(
      'Completed',
      i + 1,
      '/',
      trials.length,
      'recordings,',
      processed,
      'clips,',
      skips,
      'could not be sampled.',
    )
  }
  assert.deepEqual(faults, [])
} finally {
  await browser.close()
}

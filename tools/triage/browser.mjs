// One fixed, offline Chrome run. Preserve the app's time order and both motion scores.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readFileSync, existsSync, writeFileSync, mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { build } from 'vite'
import { chromium } from '@playwright/test'

const root = '.local/merl/triage'
const target = join(root, 'browser')
const hash = (b) => createHash('sha256').update(b).digest('hex')
assert.deepEqual(process.argv.slice(2), ['--prepare'])
const { protocol, recordings } = JSON.parse(readFileSync(join(root, 'manifest.json'), 'utf8'))
assert.equal(recordings.length, 18)
assert.equal(protocol, hash(readFileSync('docs/triage-protocol.md', 'utf8').replace(/\r\n/g, '\n')))
const bundle = await build({
  configFile: false,
  logLevel: 'error',
  build: { write: false, lib: { entry: 'tools/triage/entry.mjs', name: 'Study', formats: ['iife'] } },
})
const chunks = (Array.isArray(bundle) ? bundle[0] : bundle).output.filter((x) => x.type === 'chunk')
assert.equal(chunks.length, 1)
const inputs = Object.fromEntries(
  [
    'tools/triage/browser.mjs',
    'tools/triage/entry.mjs',
    'tools/shelf_events/entry.mjs',
    'ui/edgeMotion.ts',
    'ui/trackVideo.ts',
    'ui/shelfScan.ts',
  ].map((k) => [k, hash(readFileSync(k, 'utf8').replace(/\r\n/g, '\n'))]),
)
const browser = await chromium.launch({
  channel:
    process.env.PLAYWRIGHT_CHANNEL ??
    (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined),
})
try {
  mkdirSync(target, { recursive: true })
  const config = { protocol, inputs, browser: browser.version() }
  const page = await browser.newPage({ offline: true })
  const faults = []
  page.on('request', (r) => {
    if (!r.url().startsWith('blob:')) faults.push('Unexpected network request')
  })
  page.on('pageerror', (e) => faults.push(e.message))
  await page.setContent('<input type="file">')
  await page.addScriptTag({ content: chunks[0].code })
  const input = page.locator('input')
  let completed = 0
  for (const [i, rec] of recordings.entries()) {
    assert.deepEqual(rec.key, [9 + i, 2])
    for (const clip of rec.clips) {
      assert.equal(clip.file, 'part-' + String(completed++).padStart(4, '0') + '.mp4')
      const bytes = readFileSync(join(root, clip.file))
      const digest = hash(bytes)
      assert.equal(digest, clip.sha)
      const file = join(target, clip.file + '.json')
      if (existsSync(file)) {
        const prior = JSON.parse(readFileSync(file, 'utf8'))
        assert.deepEqual(prior.config, config)
        assert.equal(prior.digest, digest)
        continue
      }
      await input.setInputFiles({ name: 'clip.mp4', mimeType: 'video/mp4', buffer: bytes })
      const result = await page.evaluate(async (count) => {
        const file = document.querySelector('input').files[0]
        const signal = new AbortController().signal
        const { scanVisit, readShelfPreviews, suggestViews, edgeTrace, passages } = window.Study
        let previews
        try {
          const scan = await scanVisit(file, signal)
          previews = await readShelfPreviews(scan.samples, signal)
        } catch (err) {
          return { unreadable: err.message }
        }
        const times = previews.clock.map((t) => Math.round(t * 1e6))
        const frames = times.map((t) => Math.round((t * 30) / 1e6))
        if (
          frames[0] !== 0 ||
          frames.at(-1) !== count - 1 ||
          !frames.every((f, j) => (!j || f > frames[j - 1]) && Math.abs(times[j] * 30 - f * 1e6) <= 60)
        )
          throw Error('The browser changed the video clock.')
        const edge = { side: 'top', position: 0.46 }
        const selected = suggestViews(previews, edge)
        const trace = edgeTrace(previews.previews, edge)
        const peaks = passages(trace, previews.clock)
        if (selected.length !== peaks.length) throw Error('Changed detector output.')
        const suggestions = selected.map(({ picked, clipped }, j) => {
          const { inbound, outbound, strength } = peaks[j]
          const values = [trace[inbound].inward, trace[outbound].outward]
          if (inbound !== picked[1] || outbound !== picked[3] || Math.min(...values) !== strength)
            throw Error('Disagreement on timing.')
          return { picked: picked.map((k) => frames[k]), clipped, strength, values }
        })
        return { times, frames, suggestions }
      }, clip.count)
      assert.deepEqual(faults, [])
      writeFileSync(file, JSON.stringify({ config, digest, result }) + '\n', { flag: 'wx' })
    }
    console.log('Completed', i + 1, 'of 18 recordings,', completed, 'clips')
  }
  assert.deepEqual(faults, [])
} finally {
  await browser.close()
}

// Collect the same checked ZIPs that a reviewer gets from Try a clip.
// Only bundled, original scripted examples enter this study.
import { build } from 'vite'
import { chromium } from '@playwright/test'
import { existsSync, readFileSync, writeFileSync, mkdirSync } from 'node:fs'
import { resolve } from 'node:path'
import { createHash } from 'node:crypto'
import assert from 'node:assert/strict'
import { unzipSync } from 'fflate'

const root = resolve(process.argv[2] ?? '.local/customer/packets')
const out = resolve(root, 'images')
const read = (file) => JSON.parse(readFileSync(file))
const hash = (data) => createHash('sha256').update(data).digest('hex')
const manifest = read('demo/customer/films.json')
const timing = read('docs/visit-poses.json')
const api = await build({
  configFile: false,
  logLevel: 'error',
  build: {
    write: false,
    lib: { entry: 'tools/customer/guides.mjs', formats: ['iife'], name: 'Review' },
  },
})
const code = (Array.isArray(api) ? api[0] : api).output.find((x) => x.type === 'chunk').code
const browser = await chromium.launch({
  channel:
    process.env.PLAYWRIGHT_CHANNEL ??
    (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined),
})
const data = { browser: browser.version(), tasks: {}, index: {} }
const save = (dir, file, bytes) => {
  mkdirSync(dir, { recursive: true })
  const path = resolve(dir, file)
  if (existsSync(path)) assert.equal(hash(bytes), hash(readFileSync(path)))
  else writeFileSync(path, bytes, { flag: 'wx' })
}
try {
  const page = await browser.newPage({ offline: true, acceptDownloads: true })
  const issues = []
  page.on('pageerror', (e) => issues.push(e.message))
  await page.route('**/*', (route) => {
    if (route.request().url() === 'https://study.test/')
      return route.fulfill({ contentType: 'text/html', body: '<input type="file">' })
    issues.push(route.request().resourceType())
    return route.abort()
  })
  await page.goto('https://study.test/')
  await page.addScriptTag({ content: code })
  for (const [id, f] of Object.entries(manifest)) {
    assert.match(id, /^[AB]-(?:reach[AB]|grip[AB]|approach[AB]|idle)$/)
    assert.equal(f.file, 'visit-' + id + '.mp4')
    const buffer = readFileSync('demo/customer/' + f.file)
    assert.equal(hash(buffer), f.sha256)
    await page.locator('input').setInputFiles({ name: 'episode.mp4', mimeType: 'video/mp4', buffer })
    const results = await page.evaluate(async () => {
      const { prepareVisit, exactFrames, prepareGuides, spaced } = window.Review
      const signal = new AbortController().signal
      const strip = await prepareVisit(document.querySelector('input').files[0], signal, () => {})
      window.guides = {}
      const results = {}
      for (const [method, indices] of Object.entries({
        poses: strip.proposal.indices,
        even: spaced(strip.samples.length),
      })) {
        const frames = await exactFrames(strip, indices, signal)
        const set = await prepareGuides(frames)
        results[method] = { frames: frames.map((x) => Math.round(x.seconds * 24)), keys: [] }
        for (const p of [set.look, set.hand]) {
          window.guides[p.check] = p
          results[method].keys.push(p.check)
        }
      }
      return results
    })
    const expected = timing.rows.find((r) => r.id === id && !r.before && !r.after)
    for (const [method, { frames, keys }] of Object.entries(results)) {
      assert.deepEqual(frames, expected[method].frames)
      for (const [i, key] of keys.entries()) {
        assert.match(key, /^[a-f0-9]{20}$/)
        if (data.tasks[key]) continue
        const event = page.waitForEvent('download')
        await page.evaluate(async (key) => {
          const bytes = await window.Review.guideZIP(window.guides[key])
          const a = document.createElement('a')
          a.href = URL.createObjectURL(new Blob([bytes], { type: 'application/zip' }))
          a.download = 'visit.zip'
          a.click()
          setTimeout(() => URL.revokeObjectURL(a.href), 2000)
        }, key)
        const download = await event
        const zip = unzipSync(readFileSync(await download.path()))
        await download.delete()
        const names = i ? ['1.png', '2.png', '3.png', '4.png'] : ['1.png']
        assert.deepEqual(Object.keys(zip), ['read.txt', ...names])
        const dir = resolve(out, key)
        for (const [k, bytes] of Object.entries(zip)) save(dir, k, bytes)
        data.tasks[key] = {
          prompt: Buffer.from(zip['read.txt']).toString('utf8'),
          images: names.map((name) => hash(zip[name])),
        }
      }
    }
    data.index[id] = results
    console.log(id, Object.keys(data.tasks).length)
  }
  assert.deepEqual(issues, [])
  save(root, 'manifest.json', JSON.stringify(data, null, 2) + '\n')
} finally {
  await browser.close()
}

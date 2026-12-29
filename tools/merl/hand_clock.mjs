// Seek within one synthetic H.264 clip for each selected duration. Recover the
// frame number from the pixels, independently of the presentation timestamp.
import assert from 'node:assert/strict'
import { readFileSync, existsSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { build } from 'vite'
import { chromium } from '@playwright/test'

const folder = resolve(process.argv[2] || '.local/merl/hand-clock')
const pass = process.argv[3] || '1'
assert.match(pass, /^[0-9]{1,3}$/)
const sizes = JSON.parse(readFileSync(join(folder, 'lengths.json'), 'utf8'))
assert(sizes.length > 0 && sizes.length <= 600)
assert(sizes.every((n, i) => Number.isInteger(n) && n >= 18 && n <= 600 && (!i || n > sizes[i - 1])))
const lib = await build({
  configFile: false,
  logLevel: 'error',
  build: { write: false, lib: { entry: 'ui/trackVideo.ts', name: 'Timing', formats: ['iife'] } },
})
const code = (Array.isArray(lib) ? lib[0] : lib).output.find((x) => x.type === 'chunk').code
const browser = await chromium.launch({
  channel:
    process.env.PLAYWRIGHT_CHANNEL ??
    (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined),
})
const results = { browser: browser.version(), trials: {} }
const errors = []
try {
  const page = await browser.newPage({ offline: true })
  page.on('request', (r) => {
    if (!r.url().startsWith('blob:')) errors.push('Unexpected request')
  })
  page.on('pageerror', (e) => errors.push(e.message))
  await page.setContent('<input type="file">')
  await page.addScriptTag({ content: code })
  for (const count of sizes) {
    const buffer = readFileSync(join(folder, count + '.mp4'))
    assert(buffer.length < 8 * 1024 * 1024)
    await page.locator('input').setInputFiles({ name: 'clock.mp4', mimeType: 'video/mp4', buffer })
    const trial = await page.evaluate(async (n) => {
      const { scanVisit, spaced, withCustomerFrames } = window.Timing
      const file = document.querySelector('input').files[0]
      const signal = new AbortController().signal
      const { samples, width, height } = await scanVisit(file, signal)
      if (width !== 160 || height !== 96) throw Error('Wrong encoded dimensions')
      const canvas = new OffscreenCanvas(width, height)
      const ctx = canvas.getContext('2d', { willReadFrequently: true })
      const decode = (pixels) => {
        let value = 0
        for (let k = 0; k < 10; k++) {
          const p = 4 * (24 * width + 16 * k + 8)
          const a = pixels.data[p],
            b = pixels.data[p + 4 * 48 * width]
          if (Math.abs(a - b) < 120) throw Error('Bad clock contrast')
          if (a > b) value += 1 << k
        }
        return value
      }
      const rows = []
      for (const { actualSeconds, png } of samples) {
        const picture = await createImageBitmap(png)
        ctx.drawImage(picture, 0, 0)
        picture.close()
        const pixels = ctx.getImageData(0, 0, width, height)
        const frame = decode(pixels)
        if (frame < 0 || frame >= n || Math.abs(frame / 30 - actualSeconds) > 0.0000011)
          throw Error(
            'Image differs from timestamp for ' + n + ' frames at ' + frame + ' / ' + actualSeconds,
          )
        rows.push([frame, Math.round(actualSeconds * 1e6)])
      }
      const chosen = spaced(samples.length)
      await withCustomerFrames(file, signal, async (_, grab) => {
        let prior = -1
        for (const i of chosen) {
          const s = samples[i]
          const raw = await grab(s.requestedSeconds, prior, s.actualSeconds)
          if (rows[i][0] !== decode(raw.pixels)) throw Error('Different reviewed sample')
          prior = raw.actualSeconds
        }
      })
      return rows
    }, count)
    assert.equal(trial[0][0], 0)
    assert.equal(trial.at(-1)[0], count - 1)
    assert(trial.every(([t], i) => !i || t > trial[i - 1][0]))
    assert.deepEqual(errors, [])
    results.trials[count] = trial
    const done = Object.keys(results.trials).length
    if (done % 20 === 0 || done === sizes.length) console.log('Verified ' + done + ' synthetic clips')
  }
  writeFileSync(join(folder, 'run' + pass + '.json'), JSON.stringify(results) + '\n', { flag: 'wx' })
} finally {
  await browser.close()
}

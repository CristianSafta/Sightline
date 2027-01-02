/** Record only public, replayable evidence. Never connect to an installed instance. */
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { chromium, expect } from '@playwright/test'

const file = resolve('release/Sightline.html')
const out = resolve('.local/encounter-tour')
const viewport = { width: 1320, height: 900 }
const scale = 1.5
const python =
  process.env.SIGHTLINE_PYTHON ??
  resolve(process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python')
const info = {
  fps: 24,
  scale,
  viewport,
  stills: false,
  source: createHash('sha256').update(readFileSync(file)).digest('hex'),
  shots: {},
}
mkdirSync(out, { recursive: true })
execFileSync(python, ['-B', '-m', 'scripts.tour_frames', '--encounters'], {
  stdio: 'inherit',
  windowsHide: true,
})
for (const [key, frames, width, repeat] of [
  ['motion', 288, 1280, 1],
  ['matched', 72, 2560, 2],
]) {
  const sequence = Array.from(
    { length: frames * repeat },
    (_, i) => key + '-' + String(Math.floor(i / repeat)).padStart(3, '0') + '.jpg',
  )
  info.shots[key] = { filename: sequence[0], width, height: 720, scale: 1, regions: {}, sequence }
}
// This screenshot comes from the isolated, unconnected installed test server.
// It is the only screen here that is not available in the static demo.
const start = 'docs/images/encounter-analyze.png'
const input = readFileSync(start)
assert.equal(input.readUInt32BE(16), 1320)
assert.equal(input.readUInt32BE(20), 900)
copyFileSync(start, resolve(out, 'end.png'))
info.shots.end = {
  filename: 'end.png',
  width: 1320,
  height: 900,
  scale: 1,
  regions: { panel: { x: 0, y: 0, width: 1320, height: 687 } },
}
const channel =
  process.env.PLAYWRIGHT_CHANNEL ??
  (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined)
const browser = await chromium.launch({ channel })
try {
  const ctx = await browser.newContext({
    offline: true,
    viewport,
    deviceScaleFactor: scale,
    reducedMotion: 'reduce',
  })
  const page = await ctx.newPage()
  const errors = []
  page.on('pageerror', () => errors.push('Page error'))
  page.on('request', (r) => {
    if (/^https?:/.test(r.url())) errors.push('Unexpected network access')
  })
  page.setDefaultTimeout(30000)
  const asset = pathToFileURL(file).href
  const action = (name) => page.locator('.sl-event-main').filter({ hasText: name }).first()
  const btn = (name) => page.getByRole('button', { name, exact: true })
  const local = page.locator('.sl-provider-tabs').getByRole('button', { name: 'Gaze-LLE' })
  const studies = page.getByRole('link', { name: 'Experiments', exact: true })
  const sample = page.locator('.sl-ticks button').nth(2)
  async function shot(key, regions, keys) {
    assert.ok(!Object.hasOwn(info.shots, key), 'Duplicate capture')
    await page.mouse.move(0, 0)
    await page.evaluate(async () => {
      await document.fonts.ready
      await Promise.all(Array.from(document.images, (im) => im.decode()))
      window.scrollTo({ top: 0, behavior: 'instant' })
    })
    await page.waitForFunction(() =>
      Array.from(document.querySelectorAll('.sl-player video')).every(
        (v) => v.readyState >= 2 && !v.seeking && v.paused,
      ),
    )
    await page.evaluate(
      () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => r()))),
    )
    const boxes = {}
    for (const [name, locator] of Object.entries(regions)) {
      const el = typeof locator === 'string' ? page.locator(locator).first() : locator
      await expect(el).toBeVisible()
      const box = await el.boundingBox()
      assert.ok(box, key + ' missing ' + name)
      boxes[name] = Object.fromEntries(Object.entries(box).map(([k, v]) => [k, Math.round(v)]))
    }
    const filename = key + '.png'
    const bytes = await page.screenshot({
      path: resolve(out, filename),
      animations: 'disabled',
      fullPage: true,
    })
    const width = bytes.readUInt32BE(16) / scale,
      height = bytes.readUInt32BE(20) / scale
    const panels = keys.map((k) => boxes[k])
    const x = Math.max(0, Math.min(...panels.map((b) => b.x)) - 14)
    const y = Math.max(0, Math.min(...panels.map((b) => b.y)) - 14)
    const right = Math.min(width, Math.max(...panels.map((b) => b.x + b.width)) + 14)
    const bottom = Math.min(height, Math.max(...panels.map((b) => b.y + b.height)) + 14)
    boxes.panel = { x, y, width: right - x, height: bottom - y }
    info.shots[key] = { filename, width, height, regions: boxes }
    console.log(key, boxes.panel)
  }

  await page.goto(asset)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Two drinks, one visit')
  await expect(page.locator('.sl-density')).toBeVisible()
  const report = {
    heading: '.sl-report-head',
    bar: '.sl-toggle-bar',
    grid: '.sl-report-grid',
    strip: '.sl-strip',
    player: '.sl-player',
  }
  await shot('open', { ...report, point: sample }, ['heading', 'grid'])
  await sample.click()
  await expect(page.locator('.sl-aim')).toBeVisible()
  await expect(page.locator('.sl-point')).toBeVisible()
  await shot('estimate', { player: report.player, legend: '.sl-aim-legend' }, ['player'])
  await btn('Heatmap').click()
  const putBack = page.locator('.sl-conclusions button').filter({ hasText: 'Put back' })
  await shot('map', { ...report, action: putBack }, ['bar', 'grid'])
  await putBack.click()
  await expect(page.locator('.sl-frames canvas[data-ready]')).toHaveCount(6)
  await expect(page.locator('.sl-action-pin')).toBeVisible()
  await shot('return', { ...report, frames: '.sl-frames' }, ['player'])
  await page.locator('.sl-audit summary').click()
  await shot('receipt', { audit: '.sl-audit', reads: '.sl-coverage' }, ['audit'])
  await page.locator('.sl-audit summary').click()
  await shot('paths', { strip: '.sl-strip', paths: '.sl-products', last: '.sl-product:last-child' }, [
    'strip',
    'paths',
  ])
  await local.click()
  await expect(page.locator('.sl-strip strong')).toHaveText(['7 / 12', '—', '—', '—'])
  await shot('local', { ...report, tab: local }, ['bar', 'strip'])

  await studies.click()
  const study = page.locator('.sl-video-study')
  await expect(study).toBeVisible()
  const go = page.getByRole('link', { name: 'Video report for film C' })
  await go.click()
  await action('Reached short').click()
  await expect(page.locator('.sl-frames canvas[data-ready]')).toHaveCount(6)
  await shot('attempt', { ...report, reaches: '.sl-frames' }, ['grid'])
  await studies.click()
  await btn('End · 17.92 s').click()
  const pair = { panel: '.sl-pair-title', films: '.sl-film-pair', during: btn('15.25 s') }
  await shot('same', pair, ['panel', 'films'])
  await btn('15.25 s').click()
  await shot('change', pair, ['panel', 'films'])
  await shot('cost', { trial: study, numbers: '.sl-video-study .sl-outcomes' }, ['trial'])
  await page.locator('.sl-video-study .sl-timing summary').click()
  await shot('timing', { timing: '.sl-video-study .sl-timing', axis: '.sl-time-example' }, ['timing'])
  const field = page.locator('.sl-native-reach')
  await expect(field.locator('.sl-reach-track')).toHaveCount(3)
  await shot('field', { field, results: '.sl-reach-test' }, ['field'])
  assert.deepEqual(errors, [])
  await ctx.close()
  writeFileSync(resolve(out, 'captures.json'), JSON.stringify(info, null, 2) + '\n')
} finally {
  await browser.close()
}

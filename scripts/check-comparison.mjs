import { chromium } from '@playwright/test'
import { existsSync, mkdirSync, readFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import { resolve } from 'node:path'
import assert from 'node:assert/strict'
const file = resolve(process.argv[2] ?? 'release/Sightline.html')
const destination = resolve(process.argv[3] ?? '.local/compare-qa')
mkdirSync(destination, { recursive: true })
const channel =
  process.env.PLAYWRIGHT_CHANNEL ??
  (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined)
const browser = await chromium.launch({ channel })
try {
  const context = await browser.newContext({
    offline: true,
    viewport: { width: 1440, height: 940 },
    acceptDownloads: true,
  })
  const page = await context.newPage()
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (e) => {
    if (e.type() === 'error') errors.push(e.text().slice(0, 300))
  })
  page.on('request', (r) => {
    if (/^https?:/.test(r.url())) errors.push('Network request: ' + r.url())
  })
  page.setDefaultTimeout(12000)
  const btn = (name) => page.getByRole('button', { name, exact: true })
  const goto = async (name) => page.getByRole('link', { name, exact: true }).click()
  const capture = async (name) => {
    await page.evaluate(() => document.fonts.ready)
    await page.screenshot({ path: resolve(destination, name + '.png'), fullPage: true })
  }
  const size = async (width, height = 880) => {
    await page.setViewportSize({ width, height })
    assert.equal(
      await page.evaluate(() => document.body.scrollWidth - window.innerWidth),
      0,
      'Horizontal overflow at ' + width + ' on ' + page.url(),
    )
  }
  await page.goto(pathToFileURL(file).href + '#/photos')
  await goto('Compare surveys')
  const section = page.locator('.delta-panel')
  await section.waitFor()
  const histogram = page.locator('.bay-distribution')
  assert.match(await histogram.innerText(), /0.26%/)
  assert.match(await histogram.innerText(), /26 of 10,000/)
  assert.match(await page.locator('.bay-bins [data-active="true"]').innerText(), /14/)
  assert.match(await section.innerText(), /64 → 50 photos/)
  assert.match(await section.innerText(), /−14.7 pp/)
  await size(1366, 768)
  await capture('control')
  for (const w of [320, 355, 360, 390, 415, 450, 520, 586, 640, 705, 815, 926, 1100]) {
    await size(w)
    if ([320, 390, 926].includes(w)) await capture('control-' + w)
  }
  await size(1280)
  await histogram.locator('summary').click()
  assert.equal(await histogram.locator('tbody tr').count(), 11)
  for (const w of [320, 390, 850, 862]) await size(w)
  await btn('Gaze-LLE').click()
  assert.match(await page.locator('.delta-leaders').innerText(), /tie · A2 \/ B1/)
  assert.equal(await histogram.locator('tbody tr').count(), 18)
  for (const w of [320, 390, 850, 862]) await size(w)
  await histogram.locator('summary').click()
  await size(1280)
  await btn('Camera 0').click()
  await btn('Gaze-LLE').click()
  assert.match(await section.innerText(), /38 → 27 photos/)
  const result = async () => {
    const pending = page.waitForEvent('download')
    await btn('Export comparison').click()
    const item = await pending
    return JSON.parse(readFileSync(await item.path(), 'utf8'))
  }
  const control = await result()
  assert.equal(control.whole_bay.gap, 11)
  assert.equal(control.whole_bay.draws_equal_or_larger, 348)
  assert.equal(control.whole_bay.equal_or_larger, 0.03468966484069824)
  assert.equal(control.camera, 0)
  assert.equal(control.swaps.different, 1387)
  assert.equal(control.split, 'initial')
  assert.equal(control.draw, 0)
  const shuffled = btn('Reshuffle pairs')
  for (let i = 0; i < 11; i++) {
    await shuffled.click()
    assert.match(await section.innerText(), new RegExp('Reshuffle ' + ((i % 10) + 1) + ' of 10'))
    if (i === 0 || i === 10) {
      const swap = await result()
      assert.equal(swap.split, 'reshuffle')
      assert.equal(swap.draw, 1)
      assert.deepEqual(swap.reference_each, control.reference_each)
      assert.deepEqual(swap.swaps, control.swaps)
      assert.notDeepEqual(swap.regions, control.regions)
      for (const [j, region] of swap.regions.entries())
        assert.equal(region.before + region.after, control.regions[j].before + control.regions[j].after)
      assert.equal(
        swap.largest_zone_gap,
        Math.max(...swap.regions.map((r) => Math.abs(r.before - r.after))),
      )
    }
  }
  await btn('Reset split').click()
  assert.deepEqual(await result(), control)
  await shuffled.click()
  await btn('Camera 1').click()
  assert.equal(await btn('Reset split').isDisabled(), true)
  await shuffled.click()
  await btn('Astra · Codex').click()
  assert.match(await section.innerText(), /64 → 50 photos/)
  await btn('My surveys').click()
  const report = {
    selection: { selected: 10, pending: 0, duplicate: 0, different_size: 0, unreadable: 0 },
    method: 'manual',
    model: 'Manual import (unverified)',
    version: 'browser-v1 / photo-grid-v1',
    rows: 1,
    cols: 2,
    photos: 10,
    on_shelf: 7,
    off: 2,
    unknown: 1,
    zones: [
      { id: 'A1', name: 'Orange', count: 6 },
      { id: 'A2', name: 'Grape', count: 1 },
    ],
    period: {
      display: 'First layout',
      view: 'Two drinks',
      width: 1000,
      height: 600,
      corners: [
        [0.1, 0.1],
        [0.9, 0.1],
        [0.9, 0.9],
        [0.1, 0.9],
      ],
      start: '2026-03-07T08:00',
      end: '2026-03-07T11:00',
    },
  }
  const second = {
    ...report,
    selection: { selected: 10, pending: 3, duplicate: 2, different_size: 0, unreadable: 0 },
    period: {
      ...report.period,
      display: 'Second layout',
      start: '2026-03-08T08:00',
      end: '2026-03-08T11:00',
    },
    photos: 5,
    on_shelf: 3,
    off: 1,
    unknown: 1,
    zones: [
      { id: 'A1', name: 'Grape', count: 2 },
      { id: 'A2', name: 'Orange', count: 1 },
    ],
  }
  const read = async (i, r) =>
    page.getByLabel('Survey ' + i + ' file', { exact: true }).setInputFiles({
      name: 'report.json',
      mimeType: 'application/json',
      buffer: Buffer.from(JSON.stringify(r)),
    })
  await read(1, second)
  await read(2, { ...report, off: 4 })
  await page.getByText(/Use an unmodified Counts JSON/).waitFor()
  await read(2, second)
  await page.getByText(/The observation windows overlap/).waitFor()
  await btn('Remove survey 2').click()
  await read(2, report)
  const acceptance = page.getByRole('checkbox', { name: /I checked the framing/ })
  await acceptance.waitFor()
  assert.equal(await section.count(), 0)
  await acceptance.check()
  await btn('By position').waitFor()
  const fixed = await result()
  assert.equal(fixed.sets[1].selection.pending, 3)
  assert.match(await page.locator('.comparison-inputs').innerText(), /Some files were skipped/)
  assert.match(await page.locator('.periods').innerText(), /5 of 10 selected photos analyzed/)
  assert.equal(fixed.sets[0].photos, 10)
  assert.equal(fixed.regions[0].change, -0.2)
  assert.equal(fixed.regions[0].high, 0)
  assert.equal(fixed.regions[0].low, -0.3)
  await btn('By product').click()
  const moved = await result()
  assert.equal(moved.group_by, 'product')
  assert.equal(moved.regions[0].id, 'A1 → A2')
  assert.equal(moved.regions[0].change, -0.4)
  assert.equal(moved.regions[0].high, -0.2)
  assert.equal(moved.regions[0].low, -0.5)
  assert.doesNotMatch(JSON.stringify(moved), /corners|head|token|image|digest|file_name/)
  await page.locator('.delta-chart button').first().click()
  await page.getByText(/direction holds for every allocation/).waitFor()
  await capture('real')
  for (const w of [320, 360, 390, 415, 586, 645, 760, 926]) {
    await size(w)
    if (w === 390 || w === 320) await capture('real-' + w)
  }
  await btn('Remove survey 2').click()
  assert.equal(await section.count(), 0)
  await read(2, report)
  await acceptance.waitFor()
  assert.equal(await acceptance.isChecked(), false)
  await btn('Remove survey 1').click()
  await btn('Remove survey 2').click()
  const long = (r) => ({
    ...r,
    version: 'v'.repeat(220),
    model: 'm'.repeat(150),
    period: { ...r.period, view: 'x'.repeat(60), display: (r === second ? 'Y' : 'Z').repeat(60) },
    zones: r.zones.map((z) => ({ ...z, name: z.name.charAt(0).repeat(40) })),
  })
  await read(1, long(report))
  await read(2, long(second))
  await acceptance.check()
  await btn('By product').click()
  for (const w of [320, 390, 600, 768, 1024]) await size(w)
  assert.deepEqual(errors, [])
  await context.close()
  console.log(
    'PASS: matched controls, overlap rejection, ordering, counts, position, product, missing data, export, widths and offline.',
  )
} finally {
  await browser.close()
}

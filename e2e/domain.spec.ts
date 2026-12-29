import { test, expect, type Page } from '@playwright/test'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { readFileSync } from 'node:fs'
import { locate } from '../ui/domain'

const example = JSON.parse(readFileSync('docs/domain-example.json', 'utf8'))
const offline = process.env.SIGHTLINE_TEST_HTML
const base = (offline ? pathToFileURL(resolve(offline)).href : '/') + '#/actions?study='
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const save = async (page: Page, name: string) => {
  const pending = page.waitForEvent('download')
  await button(page, name).click()
  return JSON.parse(readFileSync(await (await pending).path(), 'utf8'))
}
const file = (data: unknown) => ({
  name: 'store-private.json',
  mimeType: 'application/json',
  buffer: Buffer.from(JSON.stringify(data)),
})
test.beforeEach(async ({ page }) => {
  if (offline) await page.context().setOffline(true)
})
test('the two products have one floor stop and distinct projected rows', async ({ page, baseURL }) => {
  const errors: string[] = []
  page.on('request', (r) => {
    if (
      /^https?:/.test(r.url()) &&
      (offline ||
        !baseURL ||
        r.method() !== 'GET' ||
        new URL(r.url()).origin !== new URL(baseURL).origin)
    )
      errors.push(r.url())
  })
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto(base + 'location')
  await page.getByRole('link', { name: 'Map a product' }).click()
  await expect(page.locator('.domain-photo img')).toHaveJSProperty('naturalWidth', 1280)
  const overlay = page.locator('.domain-overlay')
  const outcome = page.locator('.domain-verdict h2')
  const group = page.locator('.domain-history')
  const stop = page.locator('.domain-decision dd').nth(2)
  const view = async (width: number) => {
    await page.setViewportSize({ width, height: width === 320 ? 640 : 840 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
  }
  await expect(outcome).toHaveText('Zone A1')
  await expect(group).toContainText('4 of 8')
  await expect(stop).toHaveText('8.4, 5.28 m')
  await expect(overlay.locator('circle').first().locator('..')).toHaveAttribute(
    'transform',
    /translate\(750\.\d+ 240\./,
  )
  expect(await save(page, 'Example input')).toEqual(example)
  expect(await save(page, 'Save result JSON')).toEqual(locate(example))
  await view(390)
  await button(page, 'Lower pack').click()
  await expect(stop).toHaveText('8.4, 5.28 m')
  await expect(outcome).toHaveText('Zone B1')
  await expect(group).toContainText('0 of 8')
  await expect(overlay.locator('circle').first().locator('..')).toHaveAttribute(
    'transform',
    /translate\(748\.\d+ 456\./,
  )
  await page.reload()
  await expect(overlay).toBeVisible()
  await expect(outcome).toHaveText('Zone B1')
  await view(320)
  await button(page, 'Reverse depth').click()
  await expect(overlay).toContainText('155 px')
  await expect(outcome).toHaveText('Check required')
  await expect(group).toHaveCount(0)
  const mirrored = await save(page, 'Save result JSON')
  expect(mirrored).toMatchObject({
    decision: 'witness',
    zone: null,
    corner_error_m: 0,
    witness_error_m: 0.48,
  })
  expect(JSON.stringify(mirrored)).not.toMatch(/photos|pose|navmesh/)
  await button(page, 'Restore measured depth').click()
  for (const [key, reason, width] of [
    ['partial', 'incomplete', 320],
    ['stop', 'missing', 768],
    ['edge', 'boundary', 1024],
    ['revision', 'binding', 1440],
  ] as const) {
    await page.getByLabel('Location test').selectOption(key)
    await view(width)
    expect(await save(page, 'Save result JSON')).toMatchObject({ zone: null, decision: reason })
    await expect(group).toHaveCount(0)
  }
  await page.getByLabel('Location test').selectOption('valid')
  await page.getByText('How the example was checked', { exact: true }).click()
  expect((await save(page, 'Five-point check')).points).toHaveLength(5)
  const photo = group.getByRole('link', { name: 'Why zero?' })
  await expect(photo).toHaveAttribute('href', '#/photos/sample?photo=4')
  // The installed test server deliberately uses two three-second movie fixtures.
  // Only the complete sample distribution can open the eight-photo report.
  if (offline) {
    await photo.click()
    await expect(page).toHaveURL(/#\/photos\/sample\?photo=4$/)
    await expect(page.locator('.replay-moment')).toBeVisible()
  }
  expect(errors).toEqual([])
})
test('own file is schematic, private and kept distinct from the synthetic counts', async ({ page }) => {
  await page.goto(base + 'domain')
  await expect(page.locator('.domain-overlay')).toBeVisible()
  const traffic: string[] = []
  page.on('request', (r) => {
    if (/^https?:/.test(r.url())) traffic.push(r.url())
  })
  const custom = structuredClone(example)
  custom.synthetic = false
  custom.lookup.sku = 'X'.repeat(128)
  custom.shelf.columns = 3
  const raw = { ...custom, positions: { [custom.lookup.sku]: custom.positions.bottom } }
  const input = page.getByLabel('Location JSON file')
  await input.setInputFiles(file(raw))
  await expect(page.locator('.domain-sketch [data-selected=true]')).toHaveText('B2')
  await expect(page.locator('.domain-photo,.domain-history')).toHaveCount(0)
  await page.setViewportSize({ width: 320, height: 640 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
  expect(await save(page, 'Save result JSON')).toEqual(locate(raw))
  await input.setInputFiles(file({ ...raw, token: 'fake-field' }))
  await expect(page.getByText(/File not opened/)).toBeVisible()
  await expect(page.locator('.domain-sketch [data-selected=true]')).toHaveText('B2')
  await input.setInputFiles(file({ ...raw, positions: {} }))
  await expect(page.locator('.domain-sketch [data-selected=true]')).toHaveCount(0)
  await expect(page.locator('.domain-verdict')).toContainText('No position')
  expect(traffic).toEqual([])
  await button(page, 'Close file').click()
  await expect(page.locator('.domain-history')).toContainText('4 of 8')
})
test('a closer marker fit can miss the shelf and a shared survey error survives two markers', async ({
  page,
}) => {
  await page.goto(base + 'domain&sku=bottom')
  await page.getByRole('link', { name: 'Why a marker missed by a metre' }).click()
  const counts = page.locator('.portal-counts')
  const trial = page.locator('.portal-note')
  const pair = page.locator('.portal-entry[data-key=pair]')
  await expect(counts).toContainText('1004.7 mm')
  await expect(page.locator('.portal-figure svg')).toHaveAccessibleName(/79 cm behind/)
  const pose = page.getByRole('group', { name: 'Camera pose' })
  await pose.getByRole('button', { name: /Other pose/ }).click()
  await expect(counts).toContainText('34.8 mm')
  await button(page, '240 mm').click()
  await expect(counts).toContainText('115.7 mm')
  await pose.getByRole('button', { name: /Solver choice/ }).click()
  await expect(counts).toContainText('1020.1 mm')
  expect((await save(page, 'Marker readings')).scan.rows).toHaveLength(67)
  await expect(pair).toContainText('233 within · 0 missed · 37 withheld')
  const select = page.getByLabel('Surveyed marker positions')
  await select.selectOption('b_only')
  await expect(trial).toContainText('52 bad placements')
  await select.selectOption('both')
  await expect(pair).toContainText('0 within · 233 missed · 37 withheld')
  await button(page, 'Compare four more checks').click()
  await expect(page.locator('.portal-entry')).toHaveCount(6)
  for (const width of [1440, 1024, 850, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 780 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
  }
  expect((await save(page, 'Save all seven checks')).bad_offset.miss).toBe(95)
  await page.getByRole('link', { name: 'Map a product' }).click()
  await expect(page.locator('.domain-verdict h2')).toHaveText('Zone B1')
})
test('robot photos use live poses and retain the cost of missing measurements', async ({ page }) => {
  await page.goto(base + 'domain&sku=bottom&lab=1')
  await page.getByRole('link', { name: 'Try real robot photos' }).click()
  const fit = page.locator('.robot-angle b')
  await expect(fit).toHaveText(['10.0°', '78.8°'])
  await expect(page.locator('.robot-pair polygon')).toHaveCount(2)
  await expect(page.locator('.robot-err')).toContainText('0.22 px')
  await button(page, 'Four tags').click()
  await expect(fit).toHaveText(['10.0°', '10.4°'])
  await expect(page.locator('.robot-err')).toContainText('0.57 px')
  await expect(page.locator('.robot-pair polygon')).toHaveCount(8)
  await button(page, 'Show room').click()
  await expect(page.locator('.robot-pair svg').first()).toHaveAttribute('viewBox', '0 0 1920 1080')
  await button(page, 'Zoom in').click()
  const row = (name: string) => page.locator('.robot-row[data-mode=' + name + ']')
  await expect(row('rectangle')).toContainText('2 over 10° · 17 missing')
  await page.getByLabel(/Require a fit/).check()
  await expect(row('rectangle')).toContainText('1 over 10° · 18 missing')
  await expect(row('single')).toContainText('12 over 10°')
  await page.getByLabel('Robot photo group').selectOption('4')
  await expect(row('fixed')).toContainText('36 missing')
  const report = await save(page, 'Robot results')
  expect(report.photos).toBe(588)
  for (const width of [1440, 1024, 850, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 780 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
  }
  await page.getByRole('link', { name: 'Marker test' }).click()
  await page.getByRole('link', { name: 'Map a product' }).click()
  await expect(page.locator('.domain-verdict h2')).toHaveText('Zone B1')
})
test('withhold a mismatched source pair', async ({ page }) => {
  test.skip(!!offline, 'The two image resources are inline.')
  await page.route('**/api/interactions/L515-0157.png', (route) =>
    route.fulfill({ contentType: 'image/png', body: 'wrong picture' }),
  )
  await page.goto(base + 'domain&lab=robot')
  await expect(page.getByRole('alert')).toContainText('does not match')
  await expect(page.locator('.robot-angle,.robot-pair')).toHaveCount(0)
})

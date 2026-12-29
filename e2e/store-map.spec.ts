import { test, expect, type Page } from '@playwright/test'
import { pathToFileURL } from 'node:url'
import { resolve } from 'node:path'
import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import plans from '../docs/fixture-plans.json' with { type: 'json' }
import visits from '../docs/visits.json' with { type: 'json' }
import probes from '../tools/spatialcheck/probes.json' with { type: 'json' }

const validator = createRequire(import.meta.url)('gltf-validator')

const offline = process.env.SIGHTLINE_TEST_HTML
const base = (offline ? pathToFileURL(resolve(offline)).href : '/') + '#/actions?study=domain'
const b = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const file = (value: unknown) => ({
  name: 'private-display.json',
  mimeType: 'application/json',
  buffer: Buffer.from(JSON.stringify(value)),
})
async function save(page: Page, name: string) {
  const pending = page.waitForEvent('download')
  await b(page, name).click()
  return readFileSync(await (await pending).path())
}
const json = async (page: Page, name: string) => JSON.parse((await save(page, name)).toString('utf8'))
const open = (page: Page, name: string, v: unknown) =>
  page.getByLabel(name + ' file', { exact: true }).setInputFiles(file(v))
async function checkFrame(page: Page, widths: number[]) {
  for (const width of widths) {
    await page.setViewportSize({ width, height: 760 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    expect(
      await page.evaluate(() =>
        [
          ...document.querySelectorAll(
            '.store-actions,.store-board,.store-setup,.store-choose,.store-scene-title,.store-filters,.store-summary',
          ),
        ]
          .filter((el) => el.scrollWidth > el.clientWidth + 1)
          .map((el) => el.className),
      ),
    ).toEqual([])
  }
}
test.beforeEach(async ({ page }) => {
  if (offline) await page.context().setOffline(true)
})
// The installed fixture server has no full paired photo study. The static site
// test exercises this path with the complete distribution as well.
if (offline)
  test('the count links preserve the reader, original day and relevant photos', async ({ page }) => {
    await page.goto(base + '&survey=1')
    const period = page.getByLabel('Survey and plan')
    await period.selectOption('first')
    await b(page, 'Astra · Codex').click()
    await expect(page.locator('.store-reading strong')).toHaveText('0 / 8')
    const trace = page.getByRole('link', { name: 'Trace the photo counts' })
    await trace.click()
    const link = page.locator('.visit-origin')
    await expect(link).toContainText('June 1 · A2 · Blood orange · 0 / 8')
    await expect(b(page, 'Astra · Codex')).toHaveAttribute('aria-pressed', 'true')
    await link.getByRole('button', { name: 'Photo 6', exact: true }).click()
    await expect(b(page, 'Script')).toHaveAttribute('aria-pressed', 'true')
    await page.goBack()
    await expect(period).toHaveValue('first')
    await expect(b(page, 'Astra · Codex')).toHaveAttribute('aria-pressed', 'true')
    await b(page, 'Gaze-LLE').click()
    await trace.click()
    await expect(link).toContainText('June 1 · A2 · Blood orange · 2 / 8')
    await expect(link.getByRole('button')).toHaveText(['Photo 2', 'Photo 6'])
    await link.getByRole('button', { name: 'Photo 2' }).click()
    await expect(page.locator('.visit-proof')).toContainText('Photo 2 of 8')
    await link.getByRole('link').click()
    await expect(period).toHaveValue('first')
    await period.selectOption('moved')
    await trace.click()
    await expect(link).toContainText('June 2 · A1 · Blood orange · 1 / 8')
    await b(page, 'Astra · Codex').click()
    await expect(link).toContainText('June 2 · A1 · Blood orange · 0 / 8')
    await link.getByRole('link').click()
    await expect(b(page, 'Astra · Codex')).toHaveAttribute('aria-pressed', 'true')
    await expect(period).toHaveValue('moved')
    await page.reload()
    await expect(page.locator('.store-reading strong')).toHaveText('0 / 8')
    await trace.click()
    await expect(page.locator('.visit-proof')).toContainText('Photo 7 of 8')
    await checkFrame(page, [320, 390, 1440])
  })
test('a moved product, a stale plan and a placed GLB are independently inspectable', async ({
  page,
}) => {
  const faults: string[] = []
  page.on('pageerror', (e) => faults.push(e.message))
  await page.goto(base)
  await page.getByRole('link', { name: 'Place survey counts' }).click()
  const title = page.locator('.store-info h2')
  await expect(title).toHaveText('A1 · Blood orange')
  await expect(page.locator('.store-reading strong')).toHaveText('1 / 8')
  await expect(page.locator('.store-point')).toHaveText('8, 1.61, 5.76 m')
  const color = await page.locator('.store-scene').evaluate((el) => getComputedStyle(el).backgroundColor)
  expect(color).toBe('rgb(11, 26, 47)')
  await checkFrame(page, [320, 390, 650, 896, 1170, 1440])
  await page.locator('.store-scene [data-zone="B2"]').click()
  await expect(title).toHaveText('B2 · Coconut milk')
  await b(page, 'Back to A1').click()
  await b(page, 'Astra · Codex').click()
  await expect(page.locator('.store-reading strong')).toHaveText('0 / 8')
  await expect(page.locator('.store-summary')).toContainText('7 unknown')
  const select = page.getByLabel('Survey and plan')
  await select.selectOption('stale')
  await expect(page.locator('.store-stop li')).toHaveCount(3)
  await expect(b(page, 'Map JSON')).toHaveCount(0)
  await expect(b(page, 'Placed GLB')).toHaveCount(0)
  await b(page, 'Use the June 2 plan').click()
  await expect(select).toHaveValue('moved')
  await select.selectOption('first')
  await b(page, 'Gaze-LLE').click()
  await expect(title).toHaveText('A2 · Blood orange')
  const map = await json(page, 'Map JSON')
  expect(map).toMatchObject({
    lookup_zone: 'A2',
    totals: { photos: 8, on_shelf: 2, unknown: 5, off: 1 },
    synthetic: true,
  })
  expect(map.zones[1]).toMatchObject({ count: 2, centre_m: [8, 1.61, 5.28] })
  await page.getByText('Check the surface coordinates', { exact: true }).click()
  expect(await json(page, 'Surface probes JSON')).toEqual(probes)
  const bytes = await save(page, 'Placed GLB')
  const result = await validator.validateBytes(new Uint8Array(bytes))
  expect(result.issues.numErrors).toBe(0)
  expect(result.issues.numWarnings).toBe(0)
  expect(bytes.toString('utf8', 0, 4)).toBe('glTF')
  const content = bytes.toString('utf8', 20, 20 + bytes.readUInt32LE(12))
  expect(content).not.toMatch(/blood|camera|appl[e]|period|2026-06|Demo drinks|method|Gaze|SKU/i)
  const doc = JSON.parse(content)
  expect(doc.scenes[0].extras).toMatchObject({
    schema: 'sightline-placed-shelf/1',
    photos: 8,
    unknown: 5,
  })
  expect(doc.nodes[0]).toMatchObject({
    name: 'domain_from_shelf',
    matrix: [0, 0, -1, 0, 0, 1, 0, 0, 1, 0, 0, 0, 8, 1.04, 6, 1],
  })
  expect(doc.nodes[2].extras).toEqual({ id: 'A2', count: 2, share_of_photos: 0.25 })
  expect(faults).toEqual([])
})

test('review files from an independent setup and reject stale or private metadata', async ({ page }) => {
  await page.goto(base + '&survey=1')
  await page.getByText('Reproduce this with files', { exact: true }).click()
  const plan = await json(page, 'Example plan')
  const report = await json(page, 'Example counts')
  const expected = await json(page, 'Map JSON')
  expect(plan).toEqual(plans[1])
  expect(report).toEqual(visits.reports[3].report)
  const events: string[] = []
  page.on('request', (r) => {
    if (/^https?:/.test(r.url())) events.push(r.url())
  })
  await b(page, 'Your survey').click()
  await expect(page.locator('.store-board')).toHaveCount(0)
  await open(page, 'Open fixture plan', { ...plan, secret: 'ignored' })
  await expect(page.getByText(/original fields/)).toBeVisible()
  await open(page, 'Open fixture plan', plan)
  const accept = page.getByRole('checkbox', { name: /physical display/ })
  await expect(b(page, 'Open Counts JSON')).toBeDisabled()
  await accept.check()
  await open(page, 'Open Counts JSON', report)
  await expect(page.locator('.store-info')).toBeVisible()
  expect(await json(page, 'Map JSON')).toEqual(expected)
  await accept.uncheck()
  await expect(page.locator('.store-board')).toHaveCount(0)
  await accept.check()
  await open(page, 'Open Counts JSON', visits.reports[2].report)
  await expect(page.locator('.store-stop')).toBeVisible()
  await open(page, 'Open Counts JSON', report)
  await expect(page.locator('.store-info')).toBeVisible()
  await open(page, 'Open Counts JSON', { ...report, period: undefined })
  await expect(page.locator('.store-board')).toHaveCount(0)
  await expect(page.getByText(/No comparison setup/)).toBeVisible()
  await checkFrame(page, [320, 390, 860, 1120])
  await b(page, 'Change plan').click()
  await expect(page.locator('.store-plan')).toHaveCount(0)
  expect(events).toEqual([])
})

test('build a plan from a local location response and the separate grid before seeing counts', async ({
  page,
}) => {
  const p = structuredClone(plans[0])
  const lookup = { ...p.location.lookup, on_navmesh: { x: 8.4, z: 5.28 } }
  const positions = { ...p.location.positions, unused: { x: 1, y: 2, z: 3 } }
  const input = { ...p.location, lookup, positions }
  await page.goto(base)
  await page.getByLabel('Location JSON file').setInputFiles(file(input))
  await expect(page.locator('.domain-sketch')).toBeVisible()
  await page.getByRole('link', { name: 'Place survey counts' }).click()
  await expect(page.locator('.store-inputs')).toContainText('A2')
  await expect(b(page, 'Use this plan')).toBeDisabled()
  await open(page, 'Grid JSON', { ...p.grid, cols: 1 })
  await expect(page.getByText(/need the same number/)).toBeVisible()
  await open(page, 'Grid JSON', p.grid)
  await page.getByLabel('Fixed view', { exact: true }).fill(p.window.view)
  await page.getByLabel('Product layout', { exact: true }).fill(p.window.display)
  await page.getByLabel('Plan active from').fill(p.window.start)
  await page.getByLabel('Plan active until').fill(p.window.end)
  await page.getByLabel('Expected name of A2').fill(p.zone_name)
  await checkFrame(page, [320, 390, 650, 980, 1280])
  await b(page, 'Use this plan').click()
  expect(await json(page, 'Save plan')).toEqual(p)
  await page.getByRole('checkbox', { name: /physical display/ }).check()
  await open(page, 'Open Counts JSON', visits.reports[0].report)
  await expect(page.locator('.store-info h2')).toHaveText('A2 · Blood orange')
  await page.reload()
  await expect(page.locator('.store-plan')).toHaveCount(0)
  await expect(page.locator('.store-info')).toHaveCount(0)
  await expect(b(page, 'Your survey')).toHaveAttribute('aria-pressed', 'true')
  await expect(b(page, 'Use this plan')).toBeDisabled()
})

import { expect, test, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import type { Visit } from '../ui/encounters/data'
import type { Shelf } from '../ui/encounters/shelf'
const demos = ['Berry pickup and return', 'Short reach and apple return', 'Apple touch and berry hold']

async function localOnly(page: Page) {
  await page.route('**/api/capabilities', async (route) => {
    const response = await route.fetch()
    await route.fulfill({
      json: { ...(await response.json()), astra: false, gaze: true, detector: true },
    })
  })
  await page.goto('/#/analyze')
}
const option = (page: Page) => page.getByRole('checkbox', { name: /Map the shelf with Auki QR/ })

test('QR demos read real normalized posters and project the selected reading locally', async ({
  page,
}) => {
  const record = JSON.parse(readFileSync(resolve('demo/encounters/report.json'), 'utf8')) as Visit
  const id = 'a'.repeat(32)
  let moving = false
  let submitted: { shelf: Shelf; media_id: string; astra: boolean } | undefined
  await page.route('**/api/encounters', async (route) => {
    if (route.request().method() !== 'POST') return route.continue()
    submitted = route.request().postDataJSON()
    await route.fulfill({ status: 202, json: { id } })
  })
  await page.route('**/api/encounters/' + id, async (route) => {
    const local = record.lanes.local!
    await route.fulfill({
      json: {
        ...record,
        source: undefined,
        id,
        media_id: submitted!.media_id,
        shelf: submitted!.shelf,
        lanes: {
          local: {
            ...local,
            result: {
              ...local.result,
              camera_moved: moving,
              gaze: [{ ms: 0, x: 0.6, y: 0.38, state: 'target', head: null, reason: null }],
            },
          },
        },
      },
    })
  })
  await localOnly(page)
  for (const demo of demos) {
    const summary = page.getByText('Try a synthetic video with Auki QR cards')
    await summary.click()
    await page.getByRole('button', { name: demo }).click()
    await expect(option(page)).toBeChecked()
    await expect(page.getByText('4 cards found · First frame')).toBeVisible()
    await expect(page.getByLabel('Width (m)')).toHaveValue('0.78')
    if (demo !== demos.at(-1)) await page.getByRole('button', { name: 'Change video' }).click()
  }
  await page.getByRole('combobox', { name: 'Rows' }).selectOption('3')
  await page.getByRole('button', { name: 'Run Gaze-LLE' }).click()
  const summary = page.locator('.sl-qr-report summary')
  await expect(summary).toContainText('1/1 gaze')
  expect(submitted?.astra).toBe(false)
  expect(submitted?.shelf).toMatchObject({
    rows: 3,
    cols: 2,
    source: 'frame',
    camera: { height_m: 0.38 },
  })
  await summary.click()
  const pending = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export shelf JSON' }).click()
  const download = await pending
  const json = JSON.parse(readFileSync(await download.path(), 'utf8'))
  expect(json.gaze[0].projection.cell).toBe('A1')
  expect(json.camera.camera_to_shelf.position_m[2]).toBeCloseTo(1.924, 2)
  expect(json.camera.camera_to_shelf.reprojection_rms_px).toBeLessThan(0.5)
  expect(json).not.toHaveProperty('media_id')
  await page.setViewportSize({ width: 375, height: 780 })
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth - innerWidth),
  ).toBeLessThanOrEqual(1)
  moving = true
  await page.reload()
  await expect(page.getByText(/Shelf projections are disabled/)).toBeVisible()
  await expect(page.locator('canvas.sl-density')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Export shelf JSON' })).toHaveCount(0)
})

test('regular visits skip QR work by default and missing cards never create a grid', async ({
  page,
}) => {
  await localOnly(page)
  await page
    .getByLabel('Shopper video', { exact: true })
    .setInputFiles(resolve('demo/encounters/two-drinks.mp4'))
  await expect(option(page)).not.toBeChecked()
  const run = page.getByRole('button', { name: 'Run Gaze-LLE' })
  await expect(run).toBeEnabled()
  await option(page).check()
  await expect(page.getByText(/Missing QR cards/)).toBeVisible()
  await expect(run).toBeDisabled()
  await expect(page.locator('.sl-qr-image')).toHaveCount(0)
  await page.getByRole('button', { name: 'Use a setup photo' }).click()
  await page
    .getByLabel('Choose setup photo', { exact: true })
    .setInputFiles(resolve('demo/registration/setup.png'))
  await page.getByRole('button', { name: 'Apply four corners' }).click()
  await expect(page.getByText('4 cards found · Setup photo')).toBeVisible()
  await expect(run).toBeEnabled()
  await page.getByRole('checkbox', { name: /Estimate camera position/ }).check()
  await expect(run).toBeDisabled()
  await option(page).uncheck()
  await expect(run).toBeEnabled()
})

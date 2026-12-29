import { test, expect, type Page } from '@playwright/test'
import type { PhotoReport, PhotoSetup } from '../ui/photo'

const counts: PhotoReport = {
  method: 'manual',
  model: 'Manual import (unverified)',
  version: 'browser-v1 / photo-grid-v1',
  rows: 1,
  cols: 2,
  photos: 4,
  on_shelf: 2,
  off: 1,
  unknown: 1,
  zones: [
    { id: 'A1', name: 'Breakfast tea', count: 2 },
    { id: 'A2', name: 'Coffee', count: 0 },
  ],
  selection: { selected: 6, pending: 1, duplicate: 1, different_size: 0, unreadable: 0 },
}
const period: PhotoSetup = {
  view: 'Camera 7',
  display: 'Drinks',
  width: 640,
  height: 360,
  start: '2026-12-01T10:00',
  end: '2026-12-01T11:00',
  corners: [
    [0, 0],
    [1, 0],
    [1, 1],
    [0, 1],
  ],
}
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const file = (text: string) => ({
  name: 'private-filename.json',
  mimeType: 'application/json',
  buffer: Buffer.from(text),
})

async function open(page: Page, text: string, action = 'Open counts') {
  const picker = page.waitForEvent('filechooser')
  await button(page, action).click()
  await (await picker).setFiles(file(text))
  const dialog = page.getByRole('dialog', { name: 'Photo counts' })
  await expect(dialog).toBeVisible()
  await expect(page.getByLabel('Counts JSON file')).toHaveValue('')
  await expect(dialog).not.toContainText('private-filename')
  return dialog
}

test('opens undated and dated counts locally with no requests, saves or source photos', async ({
  page,
  request,
}) => {
  await page.setViewportSize({ width: 320, height: 640 })
  await page.goto('/#/photos')
  await expect(button(page, 'Open counts')).toBeVisible()
  const reports = '/api/photos/reports'
  const before = await (await request.get(reports)).json()
  const storage = await page.context().storageState({ indexedDB: true })
  const traffic: string[] = []
  page.on('request', (r) => traffic.push(r.url()))
  await page.context().setOffline(true)
  const dialog = await open(page, JSON.stringify(counts))
  await expect(dialog).toContainText('Manual import (unverified)')
  await expect(dialog).toContainText('no source photos')
  await expect(dialog).toContainText('without uploading or saving')
  await expect(dialog).toContainText('Only 4 of 6 selected photos analyzed')
  await expect(dialog.locator('.totals-breakout strong')).toHaveText(['2', '1', '1'])
  await expect(dialog.locator('.photo-map')).toContainText('Breakfast tea')
  await expect(dialog.locator('.photo-map')).toContainText('50.0%')
  await expect(dialog.locator('img, video, canvas')).toHaveCount(0)
  await expect(button(page, 'Save survey')).toHaveCount(0)
  expect(await dialog.evaluate((el) => el.scrollWidth - el.clientWidth)).toBe(0)
  const dated = { ...counts, period, method: 'astra', model: 'Survey model', version: 'photo-grid-v1' }
  await open(page, JSON.stringify(dated), 'Open another')
  await expect(dialog).toContainText('GPT-6.3 Astra (unverified)')
  await expect(dialog).toContainText('Camera 7 · Drinks')
  await expect(dialog).toContainText('2026-12-01 10:00 to 2026-12-01 11:00')
  await expect(dialog).not.toContainText('Manual import')
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await expect(button(page, 'Open counts')).toBeFocused()
  expect(traffic).toEqual([])
  expect(await page.context().storageState({ indexedDB: true })).toEqual(storage)
  await page.context().setOffline(false)
  expect(await (await request.get(reports)).json()).toEqual(before)
})

test('clears previous counts on error, hides file details and can reopen a practice report', async ({
  page,
}) => {
  await page.goto('/#/photos')
  const practice = JSON.stringify({
    ...counts,
    model: 'Practice photo · manual import',
    photos: 1,
    on_shelf: 0,
    off: 0,
    unknown: 1,
    selection: undefined,
    zones: counts.zones.map((z) => ({ ...z, count: 0 })),
  })
  const dialog = await open(page, practice)
  await expect(dialog).toContainText('Practice photo')
  await expect(dialog).toContainText('No target could be resolved')
  for (const [content, message] of [
    [JSON.stringify({ ...counts, image: 'private-value' }), 'fields and totals'],
    [JSON.stringify({ ...counts, off: 2 }), 'fields and totals'],
    [practice.replace('"photos"', '"photos":0,"photos"'), 'duplicate fields'],
    ['{"private-value"', 'Could not read'],
    [' '.repeat(32769), '32 KiB'],
  ]) {
    await open(page, content, 'Open another')
    await expect(dialog.getByRole('alert')).toContainText(message)
    await expect(dialog).not.toContainText(/private-value|Practice photo/)
    await expect(dialog.locator('.photo-map')).toHaveCount(0)
  }
  await open(page, practice, 'Open another')
  await expect(dialog).toContainText('Practice photo')
  await expect(dialog.getByRole('alert')).toHaveCount(0)
  await button(page, 'Done').click()
  await expect(dialog).toHaveCount(0)
  await page.getByRole('link', { name: 'Compare surveys' }).click()
  await button(page, 'My surveys').click()
  await page.getByLabel('Survey 1 file').setInputFiles(file(practice))
  await expect(page.getByRole('alert')).toContainText('No comparison setup')
})

test('3D export from a counts file needs only dimensions and carries no store or camera metadata', async ({
  page,
}) => {
  await page.goto('/#/photos')
  await expect(button(page, 'Open counts')).toBeVisible()
  await page.context().setOffline(true)
  const traffic: string[] = []
  page.on('request', (r) => traffic.push(r.url()))
  const source = { ...counts, period, method: 'astra', model: 'Survey model', version: 'photo-grid-v1' }
  await open(page, JSON.stringify(source))
  const spatial = page.getByRole('dialog', { name: '3D shelf' })
  const reveal = button(page, 'View counts in 3D')
  await reveal.click()
  await expect(spatial).toContainText('Counts only')
  await expect(spatial).toContainText('2 of 4 photos · 50.0%')
  await expect(spatial.locator('img,video,canvas')).toHaveCount(0)
  await expect(button(page, 'Camera')).toHaveCount(0)
  await expect(button(page, 'Camera JSON')).toHaveCount(0)
  await expect(button(page, 'Shelf GLB')).toBeDisabled()
  await spatial.getByLabel('Width (m)').fill('1.8')
  await spatial.getByLabel('Height (m)').fill('.3')
  await expect(spatial.locator('[data-zone]')).toHaveCount(2)
  await expect(spatial).toContainText('GPT-6.3 Astra (unverified)')
  for (const width of [980, 610, 360, 320]) {
    await page.setViewportSize({ width, height: 704 })
    expect(
      await spatial.evaluate((d) =>
        Math.max(
          ...[
            d,
            ...d.querySelectorAll('.dialog-head,.dialog-footer,.dialog-body,.sp-model,.sp-options'),
          ].map((x) => x.scrollWidth - x.clientWidth),
        ),
      ),
    ).toBeLessThanOrEqual(1)
  }
  const exportFile = page.waitForEvent('download')
  await button(page, 'Shelf GLB').click()
  const file = await exportFile
  expect(file.suggestedFilename()).toBe('sightline-photo-shelf.glb')
  const bytes = Buffer.concat(await (await file.createReadStream()).toArray())
  const raw = bytes.toString('utf8', 20, 20 + bytes.readUInt32LE(12))
  const extras = JSON.parse(raw).scenes[0].extras
  expect(extras).toMatchObject({
    schema: 'sightline-photo-shelf/1',
    method: 'GPT-6.3 Astra (unverified)',
    width_m: 1.8,
    height_m: 0.3,
    photos: 4,
    selected: 6,
    skipped: 2,
    synthetic: null,
    unit: 'photos',
  })
  expect(raw).not.toMatch(
    /Camera 7|Drinks|2026-12|private-filename|photo-grid|Survey model|duration_ms|jpeg|period|corners/i,
  )
  await page.keyboard.press('Escape')
  await expect(reveal).toBeFocused()
  expect(traffic).toEqual([])
})

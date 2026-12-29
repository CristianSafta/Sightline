import { expect, test } from '@playwright/test'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

test('a grid file carries only confirmed shelf geometry from a survey to a camera check', async ({
  page,
}) => {
  const offline = process.env.SIGHTLINE_TEST_HTML
  if (offline) await page.context().setOffline(true)
  await page.goto((offline ? pathToFileURL(resolve(offline)).href : '/') + '#/photos')
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  const select = (name: string) => page.getByRole('combobox', { name, exact: true })
  const allow = page.getByRole('checkbox', { name: /permission to use/ })
  const grid = page.getByLabel('Shelf grid file', { exact: true })
  const upload = (buffer: Buffer) => ({ name: 'grid.json', mimeType: 'application/json', buffer })
  const photo = await page.evaluate(() => {
    const canvas = document.createElement('canvas')
    canvas.width = 1600
    canvas.height = 900
    canvas.getContext('2d')!.fillRect(0, 0, 1600, 900)
    return canvas.toDataURL('image/png').split(',')[1]
  })
  await button('New photo survey').click()
  await page.getByLabel('Choose photos').setInputFiles({
    name: 'private.png',
    mimeType: 'image/png',
    buffer: Buffer.from(photo, 'base64'),
  })
  await allow.check()
  await button('Set up survey').click()
  await select('Rows').selectOption('3')
  await select('Columns').selectOption('1')
  await button('Top left').press('ArrowRight')
  const corner = await button('Top left').getAttribute('style')
  const label = page.getByPlaceholder('Zone A1')
  await label.fill('Private name')
  const waiting = page.waitForEvent('download')
  await button('Grid JSON').click()
  const download = await waiting
  expect(download.suggestedFilename()).toBe('sightline-grid.json')
  const contents = Buffer.concat(await (await download.createReadStream()).toArray())
  const saved = JSON.parse(contents.toString())
  expect(saved).toEqual({
    schema: 'sightline-grid-v1',
    width: 1280,
    height: 720,
    rows: 3,
    cols: 1,
    corners: Array.from({ length: 4 }, () => [expect.any(Number), expect.any(Number)]),
  })

  await button('Mark shopper').click()
  const head = button('Head box top left')
  await head.press('ArrowRight')
  const box = await head.getAttribute('style')
  await button('Shelf corners').click()
  await select('Rows').selectOption('2')
  await button('Top left').press('ArrowDown')
  const picker = page.waitForEvent('filechooser')
  await button('Open grid').click()
  await (await picker).setFiles(upload(contents))
  const preview = page.locator('.grid-file-preview')
  await expect(preview).toContainText('1280 × 720 px · 3 rows × 1 column')
  await expect(preview).toContainText('camera position and crop')
  await expect(select('Rows')).toHaveValue('2')
  await expect(label).toHaveValue('Private name')
  await preview.getByRole('button', { name: 'Cancel' }).click()
  await expect(button('Apply grid')).toHaveCount(0)
  await grid.setInputFiles(upload(contents))
  await expect(button('Apply grid')).toBeVisible()
  await grid.setInputFiles(upload(Buffer.from(JSON.stringify({ ...saved, width: 1200 }))))
  await expect(page.getByRole('alert')).toContainText('1200 × 720')
  await expect(button('Apply grid')).toHaveCount(0)
  await grid.setInputFiles(upload(Buffer.from(JSON.stringify({ ...saved, names: {} }))))
  await expect(page.getByRole('alert')).toContainText('Grid JSON')
  await expect(label).toHaveValue('Private name')
  await expect(select('Rows')).toHaveValue('2')
  await grid.setInputFiles(upload(contents))
  await button('Apply grid').click()
  await expect(label).toHaveValue('')
  await expect(select('Rows')).toHaveValue('3')
  await expect(button('Top left')).toHaveAttribute('style', corner!)
  await button('Mark shopper').click()
  await expect(head).toHaveAttribute('style', box!)

  await button('Choose files').click()
  await button('Discard survey').click()
  await page.setViewportSize({ width: 360, height: 740 })
  await page.getByRole('checkbox', { name: 'Check this camera', exact: true }).check()
  await allow.check()
  await button('Set up check').click()
  await button('Enter targets').click()
  const target = select('Target for photo 1')
  await target.selectOption('A1')
  await button('Back to shelf').click()
  await grid.setInputFiles(upload(contents))
  await expect(preview).toBeVisible()
  const overflow = await page
    .locator('.dialog-body,.grid-file,.grid-file-preview')
    .evaluateAll((elements) => Math.max(...elements.map((el) => el.scrollWidth - el.clientWidth)))
  expect(overflow).toBeLessThanOrEqual(1)
  await button('Apply grid').click()
  await expect(select('Columns')).toHaveValue('1')
  await button('Enter targets').click()
  await expect(target).toHaveValue('')
  await target.selectOption('C1')
  await button('Lock targets').click()
  await expect(button('Shelf corners')).toBeDisabled()
  await expect(grid).toHaveCount(0)
})

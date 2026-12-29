import { test, expect } from '@playwright/test'
import { resolve } from 'node:path'

test('QR calibration stays in this tab and requires explicit application', async ({ page }) => {
  const errors: string[] = []
  const posts: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('request', (r) => {
    if (r.method() !== 'GET') posts.push(r.url())
  })
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  await page.setViewportSize({ width: 390, height: 740 })
  await page.goto('/#/library')
  await page.getByRole('banner').getByRole('button', { name: 'New analysis' }).click()
  await button('Photo survey').click()
  const still = resolve('demo/stills/subtle-00250.jpg')
  await page.getByLabel('Choose photos').setInputFiles([still])
  await page.getByRole('checkbox', { name: /permission to use/ }).check()
  await button('Set up survey').click()
  const tl = page.locator('button.handle.corner').first()
  const left = () => tl.evaluate((el) => parseFloat((el as HTMLElement).style.left))
  await expect(tl).toBeVisible()
  const before = await left()
  const modal = page.getByRole('dialog', { name: 'Place the grid with QR cards' })
  const upload = modal.getByLabel('Choose setup photo')
  await button('Use QR cards').click()
  await upload.setInputFiles({
    name: 'invalid.jpg',
    mimeType: 'image/jpeg',
    buffer: Buffer.from([1, 2]),
  })
  await expect(modal).toContainText('could not be opened')
  await upload.setInputFiles(still)
  await expect(modal).toContainText('0 / 4 read')
  await expect(button('Apply four corners')).toBeDisabled()
  await upload.setInputFiles(resolve('demo/registration/setup.png'))
  await expect(button('Apply four corners')).toBeEnabled()
  await expect(modal).toContainText('4 / 4 read')
  const ink = modal.locator('.ink-test')
  await ink.locator('summary').first().click()
  const entry = (name: string) => ink.getByLabel(name, { exact: true })
  await entry('Width (m)').fill('1.44')
  await entry('Height (m)').fill('0.76')
  await expect(ink.locator('.ink-reading')).toHaveCount(0)
  await entry('QR side (mm)').fill('0')
  await expect(ink).toContainText('Enter a positive')
  await entry('QR side (mm)').fill('126')
  await expect(ink.locator('.ink-reading b')).toHaveText(['125.7 mm', '125.7 mm'])
  await entry('Width (m)').fill('1.512')
  await expect(ink.locator('.ink-reading b')).toHaveText(['131.9 mm', '125.7 mm'])
  await entry('Height (m)').fill('0.798')
  await expect(ink.locator('.ink-reading b')).toHaveText(['131.9 mm', '132.0 mm'])
  await entry('QR side (mm)').fill('119.7')
  await expect(ink.locator('.ink-reading strong').first()).toHaveText(/\+10\.\d%/)
  await ink.locator('.ink-cards summary').click()
  await expect(ink.getByRole('table')).toBeVisible()
  expect(await left()).toBe(before)
  for (const width of [320, 390, 510, 750, 768, 1024]) {
    await page.setViewportSize({ width, height: 740 })
    expect(await modal.evaluate((e) => e.scrollWidth - e.clientWidth)).toBeLessThanOrEqual(1)
  }
  await page.setViewportSize({ width: 1280, height: 800 })
  for (const [name, w, h, error] of [
    ['front', '126.2', '125.3', '2.7'],
    ['left', '125.6', '125.7', '1.1'],
    ['high', '125.6', '125.7', '0.7'],
    ['small', '119.2', '119.6', '5.5'],
    ['one-small', '126.2', '125.1', '10.8'],
    ['raised', '125.7', '125.7', '1.3'],
  ]) {
    await upload.setInputFiles(still)
    await expect(modal).toContainText('0 / 4 read')
    await upload.setInputFiles(resolve('tools/scene/scale/' + name + '.png'))
    await ink.locator('summary').first().click()
    await entry('Width (m)').fill('1.44')
    await entry('Height (m)').fill('0.76')
    await entry('QR side (mm)').fill('126')
    await expect(ink.locator('.ink-reading b')).toHaveText([w + ' mm', h + ' mm'])
    await expect(ink.locator('.ink-cards summary')).toContainText(error + '%')
    expect(await left()).toBe(before)
  }
  await upload.setInputFiles(still)
  await expect(modal).toContainText('0 / 4 read')
  await expect(ink).toHaveCount(0)
  await upload.setInputFiles(resolve('demo/registration/setup.png'))
  await expect(ink).toBeVisible()
  await ink.locator('summary').first().click()
  for (const field of ['Width (m)', 'Height (m)', 'QR side (mm)'])
    await expect(entry(field)).toHaveValue('')
  await expect(ink.locator('.ink-reading')).toHaveCount(0)
  expect(await left()).toBe(before)
  await button('Apply four corners').click()
  await expect(modal).toHaveCount(0)
  await expect.poll(left).toBeCloseTo(32.7143, 1)
  await button('Use QR cards').click()
  await page.keyboard.press('Escape')
  await expect(modal).toHaveCount(0)
  await expect(button('Mark shopper')).toBeVisible()
  expect(posts).toEqual([])
  expect(errors).toEqual([])
})

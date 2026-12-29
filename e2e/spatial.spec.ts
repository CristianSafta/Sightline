import { expect, test } from '@playwright/test'

test('a local operator supplies measurements before mapping and can remove the camera', async ({
  page,
}) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  const methods: string[] = []
  page.on('request', (r) => methods.push(r.method()))
  await page.goto('/#/study/demo')
  await page.getByRole('button', { name: '3D shelf' }).click()
  const d = page.getByRole('dialog')
  const action = (name: string) => d.getByRole('button', { name, exact: true })
  await expect(d.getByRole('img', { name: 'First frame and marked shelf' })).toBeVisible()
  await expect
    .poll(() =>
      d
        .getByRole('img', { name: 'First frame and marked shelf' })
        .evaluate((e) => (e as HTMLImageElement).naturalWidth),
    )
    .toBe(640)
  await expect(action('Shelf GLB')).toBeDisabled()
  await expect(action('Camera JSON')).toHaveCount(0)
  await d.getByLabel('Width (m)').fill('1.44')
  await d.getByLabel('Height (m)').fill('0.01')
  await expect(d).toContainText('Check both dimensions')
  await expect(action('Shelf GLB')).toBeDisabled()
  await d.getByLabel('Height (m)').fill('.76')
  await expect(action('Shelf GLB')).toBeEnabled()
  await expect(d.locator('[data-zone]')).toHaveCount(6)
  const job = page.waitForEvent('download')
  await action('Shelf GLB').click()
  const download = await job
  expect(download.suggestedFilename()).toBe('sightline-shelf.glb')
  const checkbox = d.getByRole('checkbox')
  const solver = page.waitForResponse('**/api/pose.wasm')
  await checkbox.check()
  expect((await solver).status()).toBe(200)
  await d.getByLabel('Focal x (px)').fill('710')
  await d.getByLabel('Focal y (px)').fill('710')
  await expect(action('Camera JSON')).toBeEnabled()
  await expect(d).not.toContainText('Position error')
  await action('Camera').click()
  await expect(d.locator('.sp-texture canvas')).toHaveCount(1)
  await d.getByLabel('Centre y (px)').fill('361')
  await expect(action('Camera JSON')).toHaveCount(0)
  await expect(d.locator('.sp-texture canvas')).toHaveCount(0)
  await checkbox.uncheck()
  await expect(action('Shelf GLB')).toBeEnabled()
  await action('Close dialog').click()
  await page.getByRole('button', { name: '3D shelf' }).click()
  await expect(d.getByLabel('Width (m)')).toHaveValue('')
  await expect(action('Shelf GLB')).toBeDisabled()
  expect(methods.every((m) => m === 'GET')).toBe(true)
  expect(errors).toEqual([])
})

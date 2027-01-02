import { expect, test, type Page } from '@playwright/test'

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
test('still photo inspection, independent choice, filters and a link to the exact clip sample', async ({
  page,
  request,
}) => {
  // Exercise the UI against the generated browser fixture, not real model output.
  const original = await (await request.get('/api/studies/demo')).json()
  const { layout } = original
  const pick = (zone: string) => ({ zone, reason: 'Synthetic interface fixture' })
  const shots = Array.from({ length: 12 }, (_, n) => ({
    sid: n < 8 ? 'demo' : 'subtle',
    title: 'Fixture',
    ms: n % 2 ? 2750 : 250,
    head: layout.head,
    asset: '/api/media/scene/frame.webp',
    reference: n % 2 ? 'off' : 'A1',
    photo: pick(n % 2 ? 'off' : 'A1'),
    gaze: pick('unknown'),
    video: pick('A1'),
  }))
  await page.route('**/api/catalog', async (route) => {
    const reply = await route.fetch()
    await route.fulfill({ response: reply, json: { ...(await reply.json()), photo_study: true } })
  })
  await page.route('**/api/photo-study', (route) => route.fulfill({ json: { layout, photos: shots } }))
  await page.goto('/#/study/demo')
  await button(page, 'Research tools').click()
  await page.getByRole('link', { name: 'Photos', exact: true }).click()
  await expect(button(page, 'A2, 95 photos, 18.6%')).toBeVisible()
  await page.getByRole('link', { name: 'Inspect 12 synthetic examples' }).click()
  await expect(page.getByRole('heading', { name: 'One photo at a time' })).toBeVisible()
  await expect(page.locator('.example-scores tbody tr').last()).toContainText('0 / 12')
  await expect(page.locator('.example-scores tbody tr').last()).toContainText('—')
  await button(page, 'New photo survey').click()
  await expect(page.getByLabel('Choose photos')).toBeAttached()
  await button(page, 'Close dialog').click()
  for (const width of [
    320, 345, 375, 390, 450, 500, 635, 700, 701, 750, 780, 840, 924, 940, 980, 1080, 1200, 1450,
  ]) {
    await page.setViewportSize({ width, height: 794 })
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth - innerWidth),
      'Page overflow at ' + width,
    ).toBeLessThanOrEqual(1)
    const nav = await page.locator('nav').evaluate((e) => e.scrollWidth - e.clientWidth)
    expect(nav, 'Header overflow at ' + width).toBeLessThanOrEqual(1)
  }
  await page.setViewportSize({ width: 390, height: 744 })
  await button(page, 'Steady head').click()
  await expect(button(page, 'Open photo 2')).toBeDisabled()
  await expect(button(page, 'Open photo 9')).toHaveAttribute('aria-pressed', 'true')
  await button(page, 'Try a blind read').click()
  await expect(page.getByText('Scripted target')).toHaveCount(0)
  await expect(page.locator('.example-scores')).toHaveCount(0)
  await button(page, 'Off shelf').click()
  await expect(page.locator('.example-methods')).toContainText('Your call')
  await button(page, 'Next photo').click()
  await expect(page.getByText('Scripted target')).toHaveCount(0)
  await button(page, 'Show all estimates').click()
  const event = page.waitForEvent('download')
  await button(page, 'Export study').click()
  const content = await (await (await event).createReadStream()).toArray()
  expect(JSON.parse(Buffer.concat(content).toString()).photos).toHaveLength(4)
  await button(page, 'Head turns').click()
  await button(page, 'Open photo 2').click()
  await page.getByRole('link', { name: 'Watch at 00:02.75' }).click()
  await expect(page.getByRole('slider', { name: 'Video time' })).toHaveValue('2750')
  await expect
    .poll(() => page.locator('video').evaluate((e) => (e as HTMLVideoElement).currentTime))
    .toBe(2.75)
})

import { test, expect } from '@playwright/test'
import { pathToFileURL } from 'node:url'
import { resolve } from 'node:path'

const offline = process.env.SIGHTLINE_TEST_HTML
const start = (offline ? pathToFileURL(resolve(offline)).href : '/') + '#/actions?study='

test('two cameras, retimed start and exact shelf images', async ({ page, baseURL }) => {
  if (offline) await page.context().setOffline(true)
  const errors: string[] = []
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('request', (r) => {
    if (
      /^https?:/.test(r.url()) &&
      (offline ||
        !baseURL ||
        new URL(r.url()).origin !== new URL(baseURL).origin ||
        r.method() !== 'GET')
    )
      errors.push(r.url())
  })
  const click = async (name: string) => page.getByRole('button', { name, exact: true }).click()
  await page.goto(start + 'inspection')
  await page.getByRole('link', { name: 'Compare two cameras', exact: true }).click()
  const figures = page.locator('.angle-gallery figure')
  const ready = async () => {
    await expect(figures.locator('image')).toHaveCount(2)
    await expect(page.locator('.angle-gallery [role="alert"]')).toHaveCount(0)
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth - innerWidth))
      .toBe(0)
  }
  await ready()
  const number = page.locator('.angle-compare b')
  await expect(number).toHaveText('11.3%')
  await page.setViewportSize({ width: 320, height: 640 })
  await click('Start 0.5 seconds earlier')
  await ready()
  await expect(number).toHaveText('0.2%')
  await expect(figures.first()).toContainText('45.5 s')
  await expect(figures.first()).toBeInViewport({ ratio: 0.9 })
  await page.reload()
  await ready()
  await expect(number).toHaveText('0.2%')
  await click('Restore original start')
  for (const [i, title] of [
    'The dark shape',
    'A white rim',
    'The missed check',
    'The orange pot',
    'One more second',
  ].entries()) {
    await page.setViewportSize({ width: [320, 390, 768, 1024, 1440][i], height: 820 })
    await click(title)
    for (const c of ['Camera 1', 'Camera 2']) {
      await click(c)
      await ready()
      await click('Full shelf crop')
      expect(await figures.last().locator('svg').getAttribute('viewBox')).toEqual(
        c === 'Camera 1' ? '0 0 196 440' : '0 0 363 647',
      )
      await click('Zoom to detail')
      if (i !== 3) {
        await click('Start 0.5 seconds earlier')
        await ready()
        await click('Restore original start')
      } else {
        await expect(page.locator('.angle-missing')).toBeVisible()
      }
    }
  }
  const download = page.waitForEvent('download')
  await click('All 56 windows')
  const file = await download
  const data = JSON.parse(Buffer.concat(await (await file.createReadStream()).toArray()).toString())
  expect(data.study.rows).toHaveLength(56)
  expect(Object.keys(data.media.frames)).toHaveLength(28)
  expect(errors).toEqual([])
})

test('damaged camera bytes do not appear under a valid caption', async ({ page }) => {
  test.skip(!!offline, 'Loopback response substitution')
  await page.route('**/api/interactions/angle-edge-2-before.webp', (r) =>
    r.fulfill({ contentType: 'image/webp', body: Buffer.from('x') }),
  )
  await page.goto(start + 'angles')
  await expect(page.getByRole('alert')).toContainText('Photo check failed')
  await expect(page.locator('.angle-frame image')).toHaveCount(1)
  await page.getByRole('button', { name: 'Camera 1' }).click()
  await expect(page.getByRole('alert')).toHaveCount(0)
  await expect(page.locator('.angle-frame image')).toHaveCount(2)
})

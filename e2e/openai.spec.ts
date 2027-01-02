import { test, expect } from '@playwright/test'
import { randomBytes } from 'node:crypto'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

const offline = process.env.SIGHTLINE_TEST_HTML
const path = '/api/openai/connection'
const header = { 'X-Sightline': '1' }

test('OpenAI settings never ask for credentials in the portable demo', async ({ page }) => {
  test.skip(!offline)
  await page.goto(pathToFileURL(resolve(offline!)).href + '#/shopper?view=try')
  await page.locator('.app-header').getByRole('button', { name: 'Connect OpenAI' }).click()
  await expect(page.getByRole('dialog')).toContainText('Start Sightline.cmd')
  await expect(page.locator('input[type="password"]')).toHaveCount(0)
})

test('connect from the dashboard, review an existing clip and disconnect without submitting images', async ({
  page,
  request,
}) => {
  test.skip(!!offline)
  const key = 'sk-' + randomBytes(40).toString('hex')
  const calls: string[] = []
  const leaks: string[] = []
  const trigger = page.locator('.app-header .oa-trigger')
  const dialog = page.getByRole('dialog')
  const field = page.getByLabel('OpenAI project key')
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  await page.route('**/api/openai/check', (route) => route.fulfill({ json: { model: 'gpt-6.3-astra' } }))
  page.on('request', (req) => {
    if (
      req.url().includes(key) ||
      req.postDataBuffer()?.includes(key) ||
      JSON.stringify(req.headers()).includes(key)
    )
      leaks.push('request')
    if (req.method() !== 'GET') calls.push(new URL(req.url()).pathname)
  })
  page.on('console', (event) => {
    if (event.text().includes(key)) leaks.push('console')
  })
  try {
    await page.goto('/')
    await trigger.click()
    await expect(field).toHaveAttribute('type', 'password')
    await field.fill(key)
    await page.keyboard.press('Escape')
    await expect(dialog).toHaveCount(0)
    expect(calls).toEqual([])
    await page.getByRole('link', { name: 'Experiments', exact: true }).click()
    await page.getByRole('link', { name: 'Compare the animations', exact: true }).click()
    await page.getByRole('link', { name: 'Try a clip', exact: true }).click()
    await page.getByLabel('Local visit file').setInputFiles('demo/customer/visit-A-reachB.mp4')
    await page.locator('.oa-clip .oa-inline').click()
    await expect(field).toHaveValue('')
    await field.fill('invalid')
    await button('Connect').click()
    await expect(dialog.getByRole('alert')).toBeVisible()
    await expect(field).toHaveValue('')
    await field.fill(key)
    const encrypted = page.waitForRequest((r) => r.method() === 'POST' && r.url().endsWith(path))
    await field.press('Enter')
    await expect(dialog).toContainText('Key connected for this session')
    expect((await encrypted).postDataBuffer()?.length).toBe(384)
    expect(calls).toEqual(['/api/openai/prepare', path])
    expect(leaks).toEqual([])
    expect(
      await page.evaluate(
        (needle) =>
          JSON.stringify([
            localStorage,
            sessionStorage,
            document.cookie,
            document.documentElement.innerHTML,
          ]).includes(needle),
        key,
      ),
    ).toBe(false)
    await button('Check access').click()
    await expect(dialog).toContainText('Astra model access confirmed')
    await button('Done').click()
    await button('Use Astra on this clip').click()
    await expect(button('Analyze with Astra')).toBeDisabled()
    await expect(trigger).toHaveAccessibleName('OpenAI settings')
    await trigger.click()
    await button('Disconnect').click()
    await expect(field).toHaveValue('')
    await button('Cancel').click()
    await expect(trigger).toHaveAccessibleName('Connect OpenAI')
    await expect(page.locator('.vw-marking')).toBeVisible()
    expect((await (await request.get('/api/catalog')).json()).astra).toBe(false)
    expect(calls).toEqual(['/api/openai/prepare', path, '/api/openai/check', path])
    expect(leaks).toEqual([])
  } finally {
    await request.delete(path, { headers: header })
  }
})

test('connection control fits narrow screens', async ({ page }) => {
  test.skip(!!offline)
  await page.goto('/#/shopper?view=try')
  await expect(page.getByLabel('Local visit file')).toHaveCount(1)
  await page.evaluate(() => document.fonts.ready)
  for (const width of [1440, 1336, 1280, 1151, 1111, 1001, 937, 886, 801, 768, 551, 414, 360, 320]) {
    await page.setViewportSize({ width, height: 820 })
    expect(
      await page.locator('.app-header .inner').evaluate((el) => el.scrollWidth - el.clientWidth),
      'header at ' + width,
    ).toBeLessThanOrEqual(1)
  }
  await page.locator('.app-header .oa-trigger').click()
  await expect(page.getByLabel('OpenAI project key')).toBeVisible()
  expect(
    await page.getByRole('dialog').evaluate((el) => el.scrollWidth - el.clientWidth),
  ).toBeLessThanOrEqual(1)
})

import { expect, test, type Page } from '@playwright/test'
import type { Comparable } from '../ui/comparison'

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const baseline: Comparable = {
  method: 'astra',
  model: 'gpt-6.3-astra-2026-09-01',
  version: 'photo-grid-v1',
  rows: 1,
  cols: 2,
  photos: 40,
  on_shelf: 20,
  off: 10,
  unknown: 10,
  zones: [
    { id: 'A1', name: 'Tea', count: 10 },
    { id: 'A2', name: 'Coffee', count: 10 },
  ],
  period: {
    view: 'Camera 1',
    display: 'Original',
    width: 480,
    height: 288,
    start: '2026-12-01T10:00',
    end: '2026-12-01T11:00',
    corners: [
      [0.4, 0.1],
      [0.9, 0.1],
      [0.9, 0.9],
      [0.4, 0.9],
    ],
  },
}

async function reuse(page: Page, astra: boolean) {
  const requests: { method: string; consent: boolean; revision: number }[] = []
  await page.route('**/api/openai/connection', (route) =>
    route.fulfill({ json: { source: astra ? 'session' : 'none', revision: 42 } }),
  )
  await page.route('**/api/catalog', async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...(await response.json()), astra } })
  })
  // Intercept every prediction before it leaves the browser. No provider or model is involved.
  await page.route('**/api/photos/predict', async (route) => {
    const { method, consent, revision } = route.request().postDataJSON()
    requests.push({ method, consent, revision })
    await route.fulfill({
      json: {
        method,
        zone: 'A1',
        token: 'fixture',
        reason: 'Test response',
        model: 'gpt-6.3-astra-2026-09-02',
        version: baseline.version,
        cost_usd: null,
        score: null,
        point: null,
        elapsed_ms: 1,
      },
    })
  })
  await page.goto('/#/library')
  await page.getByRole('banner').getByRole('button', { name: 'New analysis' }).click()
  await button(page, 'Photo survey').click()
  const bodies = await page.evaluate(() =>
    [480, 480, 485].map((width, index) => {
      const canvas = document.createElement('canvas')
      canvas.width = width
      canvas.height = 288
      const context = canvas.getContext('2d')!
      context.fillStyle = '#648b85'
      context.fillRect(0, 0, width, 288)
      context.fillStyle = '#f3b86b'
      context.fillRect(50 + index * 10, 60, 65, 60)
      return canvas.toDataURL('image/png').split(',')[1]
    }),
  )
  await page.getByLabel('Choose photos').setInputFiles(
    bodies.map((body, index) => ({
      name: 'sample-' + index + '.png',
      mimeType: 'image/png',
      buffer: Buffer.from(body, 'base64'),
    })),
  )
  await page.getByRole('checkbox', { name: /permission to use/ }).check()
  await button(page, 'Set up survey').click()
  await page.getByText('Reuse a survey grid').click()
  await page.getByLabel('Grid file', { exact: true }).setInputFiles({
    name: 'counts.json',
    mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify(baseline)),
  })
  await expect(page.getByRole('dialog')).toContainText('Loaded Camera 1')
  return requests
}

test('a repeat checks setup before billing and pauses after a different resolved model', async ({
  page,
}) => {
  const requests = await reuse(page, true)
  const dialog = page.getByRole('dialog')
  const send = button(page, 'Send to Astra')
  const check = page.getByRole('checkbox', { name: /checked this shelf/ })
  const bill = page.getByRole('checkbox', { name: /authorize one billed/ })
  const estimator = page.getByRole('combobox', { name: 'Estimator', exact: true })
  const start = page.getByLabel('Start time')
  const end = page.getByLabel('End time')
  await button(page, 'Mark shopper').click()
  await expect(estimator).toHaveValue('astra')
  await expect(send).toBeDisabled()
  await expect(check).toBeDisabled()
  await start.fill(baseline.period.start)
  await end.fill(baseline.period.end)
  await expect(dialog).toContainText('observation windows overlap')
  await expect(bill).toBeDisabled()
  await start.fill('2026-12-08T10:00')
  await end.fill('2026-12-08T11:00')
  await estimator.selectOption('manual')
  await expect(dialog).toContainText('Choose GPT-6.3 Astra')
  await expect(button(page, 'Prepare guide')).toBeDisabled()
  await estimator.selectOption('astra')
  await button(page, 'Shelf corners').click()
  await button(page, 'Top left').press('ArrowRight')
  await expect(dialog).toContainText('The grid changed')
  await button(page, 'Restore previous grid').click()
  await expect(dialog).not.toContainText('The grid changed')
  await page.getByLabel('Current photo').selectOption('2')
  await expect(dialog).toContainText('matching the previous 480 × 288')
  await page.getByLabel('Current photo').selectOption('0')
  await button(page, 'Mark shopper').click()
  await expect(check).toHaveAccessibleName(/default orange box.*photo 1/)
  await expect(page.getByAltText('Inside the default head box')).toBeVisible()
  await check.check()
  await bill.check()
  await expect(send).toBeEnabled()
  await button(page, 'Head box top left').press('ArrowDown')
  await expect(check).not.toBeChecked()
  await expect(bill).not.toBeChecked()
  await expect(page.getByAltText('Inside the default head box')).toHaveCount(0)
  await check.check()
  await bill.check()
  await end.fill('2026-12-08T11:05')
  await expect(bill).not.toBeChecked()
  expect(requests).toEqual([])
  await bill.check()
  await send.click()
  await expect(dialog).toContainText('Further requests are paused')
  await button(page, 'Remove estimate').click()
  await expect(dialog).toContainText('The original charge still applies')
  await button(page, 'Cancel').click()
  await expect(dialog).toContainText('Further requests are paused')
  await button(page, 'Review counts').click()
  await page.getByLabel('Survey name').fill('Next week')
  await expect(button(page, 'Save survey')).toBeDisabled()
  await expect(button(page, 'Counts JSON')).toBeDisabled()
  await button(page, 'Back').click()
  await button(page, 'Next unanalysed').click()
  await expect(check).toHaveAccessibleName(/default orange box.*photo 2/)
  await expect(check).toBeDisabled()
  await expect(send).toBeDisabled()
  await button(page, 'Review comparison issue').press('Enter')
  await expect(page.getByRole('region', { name: 'Comparison with previous visit' })).toBeFocused()
  await button(page, 'Continue independently').click()
  await expect(check).toBeEnabled()
  await expect(check).not.toBeChecked()
  await expect(send).toBeDisabled()
  await expect(estimator).toHaveValue('astra')
  await button(page, 'Review counts').click()
  await expect(dialog).toContainText('Only 1 of 3')
  await expect(page.getByRole('checkbox', { name: /Include shelf setup/ })).not.toBeChecked()
  await expect(button(page, 'Save survey')).toBeEnabled()
  await button(page, 'Back').click()
  await button(page, 'Previous photo').click()
  await button(page, 'Remove estimate').click()
  await button(page, 'Remove estimate').click()
  await expect(check).not.toBeChecked()
  await expect(bill).not.toBeChecked()
  await expect(send).toBeDisabled()
  expect(requests).toEqual([{ method: 'astra', consent: true, revision: 42 }])
})

test('an unavailable estimator requires an explicit choice before using a different method', async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 640 })
  const requests = await reuse(page, false)
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('Configure the API key')
  await button(page, 'Mark shopper').click()
  await expect(button(page, 'Send to Astra')).toBeDisabled()
  expect(await dialog.evaluate((el) => el.scrollWidth - el.clientWidth)).toBe(0)
  await button(page, 'Continue independently').click()
  await expect(page.getByRole('combobox', { name: 'Estimator', exact: true })).toHaveValue('manual')
  await expect(dialog).not.toContainText('Loaded Camera 1')
  await expect(button(page, 'Prepare guide')).toBeDisabled()
  await button(page, 'Shelf corners').click()
  await expect(page.getByPlaceholder('Zone A1')).toHaveValue('Tea')
  expect(requests).toEqual([])
})

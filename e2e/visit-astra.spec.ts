import { expect, test, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'

test.skip(!!process.env.SIGHTLINE_TEST_HTML, 'Live visits require the installed server')
const btn = (page: Page, name: string) => page.getByRole('button', { name, exact: true })

async function choose(page: Page, detector = false) {
  await page.route('**/api/openai/connection', (route) =>
    route.fulfill({ json: { source: 'session', revision: detector ? 1 : 7 } }),
  )
  await page.route('**/api/catalog', async (route) => {
    const r = await route.fetch()
    await route.fulfill({ response: r, json: { ...(await r.json()), visit_astra: true, detector } })
  })
  await page.goto('/#/shopper?view=try')
  await expect(btn(page, 'Choose local clip')).toBeVisible()
  await expect(page.getByLabel('Example visit')).toHaveCount(0)
  await page.getByLabel('Local visit file').setInputFiles('demo/customer/visit-A-reachB.mp4')
  await expect(page.getByRole('heading', { name: 'Analyze this visit with Astra' })).toBeVisible()
}

for (const suggested of [true, false]) {
  test(`opening close-up with ${suggested ? 'one head' : 'multiple heads'} preserves the original evidence`, async ({
    page,
  }) => {
    const requests: string[] = []
    let uploaded: string[] = []
    await page.route('**/api/photos/suggest-head', async (route) => {
      requests.push('local')
      const body = route.request().postDataJSON()
      expect(Object.keys(body).sort()).toEqual(['image', 'layout', 'permission'])
      expect(body.permission).toBe(true)
      await route.fulfill({
        json: suggested
          ? { status: 'suggested', head: [0.08, 0.12, 0.22, 0.5] }
          : { status: 'multiple', head: null },
      })
    })
    await page.route('**/api/visit-astra/*', async (route) => {
      const step = route.request().url().split('/').at(-1)!
      requests.push(step)
      if (step === 'label') uploaded = route.request().postDataJSON().pictures
      const response =
        step === 'select'
          ? { picks: [1, 6, 10, 12, 18], revision: 1 }
          : {
              paired: true,
              upper: { x: 720, y: 300, name: 'Tea' },
              lower: { x: 715, y: 700, name: 'Coffee' },
              look: 'U',
              reach: 'B',
              item: 'H',
              contact: 3,
              out: 4,
              back: 0,
            }
      await route.fulfill({ json: { ...response, model: 'gpt-6.3-astra', usage: { cost_usd: 0.01 } } })
    })
    await choose(page, true)
    const option = page.getByRole('checkbox', { name: /Include an eye close-up/ })
    const approval = page.getByRole('checkbox', { name: /I have permission/ })
    await expect(option).not.toBeChecked()
    await approval.check()
    await option.check()
    await expect(approval).not.toBeChecked()
    expect(requests).toEqual([])
    await approval.check()
    await btn(page, 'Analyze with Astra').click()
    await expect(page.locator('.av-field b')).toHaveText(['Unclear', 'Lower row', 'Held out'])
    expect(requests).toEqual(['select', 'local', 'label'])
    expect(uploaded).toHaveLength(5)
    const matches = await page.locator('.vw-frames img').evaluateAll(async (images, payload) => {
      const canvas = document.createElement('canvas')
      const context = canvas.getContext('2d', { willReadFrequently: true })!
      const result = []
      for (const [i, img] of images.entries()) {
        await (img as HTMLImageElement).decode()
        const bytes = Uint8Array.from(atob(payload[i]), (s) => s.charCodeAt(0))
        const sent = await createImageBitmap(new Blob([bytes], { type: 'image/png' }))
        canvas.width = sent.width
        canvas.height = sent.height
        const pixels = (image: CanvasImageSource) => {
          context.drawImage(image, 0, 0)
          return context.getImageData(0, 0, canvas.width, canvas.height).data
        }
        const original = pixels(img as HTMLImageElement)
        const submitted = pixels(sent)
        sent.close()
        result.push(original.every((byte, j) => byte === submitted[j]))
      }
      return result
    }, uploaded)
    expect(matches).toEqual([!suggested, true, true, true, true])
    if (suggested) {
      await btn(page, 'Show original').click()
      await expect(btn(page, 'Show close-up')).toBeVisible()
      await btn(page, 'Show close-up').click()
      await page.setViewportSize({ width: 360, height: 800 })
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(360)
    } else {
      await expect(page.getByText(/No suitable close-up/)).toBeVisible()
    }
    expect(requests).toHaveLength(3)
    await page.route('**/api/photos/predict', async (route) => {
      requests.push('check')
      const body = route.request().postDataJSON()
      expect(Object.keys(body).sort()).toEqual([
        'answer',
        'consent',
        'image',
        'layout',
        'method',
        'permission',
        'revision',
      ])
      expect(body).toMatchObject({
        consent: true,
        revision: 1,
        permission: true,
        method: 'astra',
        answer: '',
        layout: { rows: 2, cols: 1, names: {} },
      })
      await route.fulfill({
        json: {
          method: 'astra',
          model: 'gpt-6.3-astra',
          version: 'photo-grid-v1',
          token: 'test',
          zone: 'A1',
          reason: 'Visible eye and head direction suggest this zone.',
          score: null,
          point: null,
          cost_usd: 0.014,
          elapsed_ms: 42,
        },
      })
    })
    await btn(page, 'Preview first-look check').click()
    if (!suggested) {
      await expect(page.getByRole('alert').first()).toContainText('A single head could not be located')
      await expect(btn(page, 'Send picture 1 to Astra')).toHaveCount(0)
      expect(requests).toEqual(['select', 'local', 'label', 'local'])
      return
    }
    await expect(page.getByRole('img', { name: /First look check/ })).toBeVisible()
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(360)
    expect(requests).toEqual(['select', 'local', 'label', 'local'])
    await btn(page, 'Picture 3').click()
    await expect(btn(page, 'Send picture 1 to Astra')).toHaveCount(0)
    await btn(page, 'Picture 1').click()
    await btn(page, 'Send picture 1 to Astra').click()
    await expect(page.locator('.av-field b')).toHaveText(['Upper row', 'Lower row', 'Held out'])
    await expect(page.getByText(/Original reading · Unclear/)).toBeVisible()
    await expect(page.getByText(/Three requests/)).toContainText('$0.0340')
    await expect(btn(page, 'Send picture 1 to Astra')).toHaveCount(0)
    expect(requests).toEqual(['select', 'local', 'label', 'local', 'check'])
    await btn(page, 'Count this visit').click()
    const pending = page.waitForEvent('download')
    await btn(page, 'Counts JSON').click()
    const counts = JSON.parse(readFileSync(await (await pending).path(), 'utf8'))
    expect(counts.counts).toEqual([{ look: 'A', reach: 'B', item: 'H', n: 1 }])
  })
}

test('Astra chooses the key pictures and labels without operator markers, then saves only counts', async ({
  page,
  request,
}) => {
  const calls: string[] = []
  await page.route('**/api/visit-astra/*', async (route) => {
    const req = route.request(),
      payload = req.postDataJSON()
    const stage = req.url().split('/').at(-1)!
    calls.push(stage)
    expect(Object.keys(payload).sort()).toEqual(['consent', 'pictures', 'revision'])
    expect(payload.revision).toBe(7)
    expect(payload.consent).toBe(true)
    const frames = payload.pictures as string[]
    expect(frames).toHaveLength(stage === 'select' ? 18 : 5)
    for (const encoded of frames) {
      const raw = Buffer.from(encoded, 'base64')
      expect(raw.toString('ascii', 1, 4)).toBe('PNG')
      expect(raw.readUInt32BE(16)).toBe(stage === 'select' ? 320 : 1280)
    }
    const result =
      stage === 'select'
        ? { picks: [1, 6, 10, 12, 18], revision: 7 }
        : {
            paired: true,
            upper: { x: 600, y: 300, name: 'Upper test item' },
            lower: { x: 610, y: 630, name: 'Lower test item' },
            look: 'A',
            reach: 'B',
            item: 'R',
            contact: 3,
            out: 4,
            back: 5,
          }
    await route.fulfill({ json: { ...result, model: 'gpt-6.3-astra', usage: { cost_usd: 0.021 } } })
  })
  await choose(page)
  const run = btn(page, 'Analyze with Astra')
  await expect(run).toBeDisabled()
  expect(calls).toEqual([])
  await page.getByRole('checkbox').check()
  await run.click()
  await expect(page.locator('.av-field b')).toHaveText([
    'Upper row',
    'Lower row',
    'Out and back',
    'Back on shelf',
  ])
  expect(calls).toEqual(['select', 'label'])
  await expect(page.locator('.av-frame .vw-pin')).toHaveCount(2)
  await expect(page.locator('.av-frame img')).toHaveAttribute('alt', 'Astra selection 4')
  await btn(page, 'Picture 5').click()
  await expect(page.locator('.av-frame img')).toHaveAttribute('alt', 'Astra selection 5')
  await page.setViewportSize({ width: 360, height: 790 })
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(360)
  await btn(page, 'Count this visit').click()
  await expect(page.locator('.vw-counts')).toContainText('Astra API')
  await expect(btn(page, 'Recheck hand')).toHaveCount(0)
  const pending = page.waitForEvent('download')
  await btn(page, 'Counts JSON').click()
  const exportText = readFileSync(await (await pending).path(), 'utf8')
  expect(JSON.parse(exportText)).toMatchObject({
    source: 'local',
    reader: 'astra',
    counts: [{ look: 'A', reach: 'B', item: 'R', n: 1 }],
  })
  expect(exportText).not.toMatch(/test item|base64|fileName|png|timestamps|\.mp4/)
  const saved = page.waitForResponse(
    (r) => r.url().endsWith('/api/customer-reports') && r.request().method() === 'POST',
  )
  await btn(page, 'Finish and save counts').click()
  const row = await (await saved).json()
  try {
    expect(row.reader).toBe('astra')
    await expect(page.locator('.vw-main')).toContainText('Saved on this computer')
    await page.getByRole('link', { name: 'Counts', exact: true }).click()
    await page.getByLabel('Visit counts file').setInputFiles({
      name: 'counts.json',
      mimeType: 'application/json',
      buffer: Buffer.from(exportText),
    })
    await expect(page.locator('.vp-tools')).toContainText('Astra API')
  } finally {
    await request.delete('/api/customer-reports/' + row.id, { headers: { 'X-Sightline': '1' } })
  }
})

test('a failed first request offers local review without retrying', async ({ page }) => {
  let calls = 0
  await page.route('**/api/visit-astra/*', async (route) => {
    calls++
    await route.fulfill({ status: 422, json: { detail: 'Check project permissions.' } })
  })
  await choose(page)
  await page.getByRole('checkbox').check()
  await btn(page, 'Analyze with Astra').click()
  await expect(page.getByRole('alert').first()).toContainText('Check project permissions.')
  await expect(btn(page, 'Analyze with Astra')).toBeDisabled()
  await btn(page, 'Review on this device instead').click()
  await expect(page.locator('.vw-marking')).toBeVisible()
  expect(calls).toBe(1)
})

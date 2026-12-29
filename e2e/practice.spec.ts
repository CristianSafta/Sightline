import { readFileSync } from 'node:fs'
import { expect, test, type Page } from '@playwright/test'

// The disposable test server has no stills. Supply the first packaged synthetic
// still only. The actual installed guide and manual prediction handlers run.
const { layout, labels } = JSON.parse(readFileSync('demo/scene.json', 'utf8'))
const video = JSON.parse(readFileSync('demo/video.json', 'utf8')).observations[0]
const sample = JSON.parse(readFileSync('demo/stills/demo.json', 'utf8')).cases[0]
const asset = '/api/photo-study/demo/' + sample.ms + '.jpg'
const photo = readFileSync('demo/stills/demo-' + String(sample.ms).padStart(5, '0') + '.jpg')
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })

async function open(page: Page, gaze: boolean, wrongFirst = false) {
  await page.route('**/api/catalog', async (route) => {
    const response = await route.fetch()
    await route.fulfill({
      response,
      json: { ...(await response.json()), photo_study: true, gaze, astra: true },
    })
  })
  await page.route('**/api/photo-study', (route) =>
    route.fulfill({
      json: {
        layout,
        photos: [
          {
            sid: 'demo',
            asset,
            head: sample.head,
            jpeg_sha256: sample.jpeg_sha256,
            photo: sample.answer,
            ms: sample.ms,
            reference: labels[0].zone,
            video,
          },
        ],
      },
    }),
  )
  await page.route('**' + asset, async (route) => {
    const body = wrongFirst ? photo.subarray(0, 150) : photo
    wrongFirst = false
    await route.fulfill({ body, contentType: 'image/jpeg' })
  })
  await page.goto('/#/photos')
  await button(page, 'New photo survey').click()
}

test('two-row sample uses the row reader with a new guide and counts one upper answer', async ({
  page,
  request,
}) => {
  await open(page, false)
  const reports = '/api/photos/reports'
  const before = await (await request.get(reports)).json()
  await button(page, 'Try a sample photo').click()
  await button(page, 'Two rows').click()
  await expect(page.getByPlaceholder('Zone A1')).toHaveValue('Upper row')
  await button(page, 'Mark shopper').click()
  await page.getByRole('checkbox', { name: /checked this shelf/ }).check()
  await button(page, 'Prepare guide').click()
  await button(page, 'Fill example answer').click()
  const decoded = JSON.parse(await page.getByLabel('Photo answer').inputValue())
  expect(decoded.choice).toBe('A1.head')
  expect(decoded.check).not.toBe(sample.check)
  await button(page, 'Import answer').click()
  await expect(page.locator('.practice-evidence')).toContainText('A3 · Upper row')
  await button(page, 'Review counts').click()
  await expect(page.locator('.photo-map')).toContainText('Upper row')
  await expect(button(page, 'Save survey')).toHaveCount(0)
  expect(await (await request.get(reports)).json()).toEqual(before)
})

test('installed synthetic practice binds the saved choice and never enables billing or library writes', async ({
  page,
  request,
}) => {
  const methods: string[] = []
  const writes: string[] = []
  const dialog = page.getByRole('dialog')
  const reports = '/api/photos/reports'
  const initial = await (await request.get(reports)).json()
  page.on('request', (r) => {
    if (r.method() === 'POST') {
      const path = new URL(r.url()).pathname
      writes.push(path)
      if (path === '/api/photos/predict') methods.push(r.postDataJSON().method)
    }
  })
  await page.setViewportSize({ width: 390, height: 734 })
  await open(page, true)
  await button(page, 'Try a sample photo').click()
  await expect(dialog).toHaveAccessibleName('Practice photo')
  await expect(page.getByPlaceholder('Zone A2')).toHaveValue(layout.names.A2)
  await expect(dialog.getByText('Reuse a survey grid')).toHaveCount(0)
  await button(page, 'Mark shopper').click()
  const method = page.getByRole('combobox', { name: 'Estimator', exact: true })
  await expect(method).toHaveValue('manual')
  await expect(method.locator('option')).toHaveText(['Gaze-LLE · local', 'Import JSON'])
  await expect(dialog.getByText('Scripted target')).toHaveCount(0)
  const prepare = async () => {
    await page.getByRole('checkbox', { name: /checked this shelf/ }).check()
    await button(page, 'Prepare guide').click()
    await expect(page.getByRole('link', { name: 'Download marked photo' })).toBeVisible()
    return (await page.getByLabel('Photo prompt').inputValue()).match(/"check" to "([0-9a-f]{16})"/)?.[1]
  }
  const check = await prepare()
  expect(check).toHaveLength(16)
  await button(page, 'Fill example answer').click()
  const answer = page.getByLabel('Photo answer')
  expect(JSON.parse(await answer.inputValue())).toEqual({ choice: sample.answer.choice, check })
  await button(page, 'Head box top left').press('ArrowDown')
  expect(await prepare()).not.toBe(check)
  await expect(button(page, 'Fill example answer')).toHaveCount(0)
  await button(page, 'Import answer').click()
  await expect(dialog.getByRole('alert')).toContainText('does not match')
  await button(page, 'Shelf corners').click()
  await button(page, 'Restore sample marks').click()
  await button(page, 'Mark shopper').click()
  expect(await prepare()).toBe(check)
  await button(page, 'Fill example answer').click()
  await button(page, 'Import answer').click()
  await expect(dialog.locator('.photo-outcome')).toContainText('Practice photo')
  await expect(dialog.locator('.practice-evidence dd')).toHaveText([labels[0].zone, video.zone])
  await expect(dialog.locator('.practice-evidence')).toContainText('00:00.25')
  await button(page, 'Review counts').click()
  await expect(dialog).toHaveAccessibleName('Practice counts')
  await expect(button(page, 'Save survey')).toHaveCount(0)
  await expect(dialog.getByLabel('Survey name')).toHaveCount(0)
  await expect(dialog.getByRole('checkbox', { name: /Include shelf setup/ })).toHaveCount(0)
  const download = page.waitForEvent('download')
  await dialog.getByRole('button', { name: 'Counts JSON' }).click()
  const output = Buffer.concat(await (await (await download).createReadStream()).toArray()).toString()
  const counts = JSON.parse(output)
  expect(counts.model).toMatch(/^Practice photo/)
  expect(counts).toMatchObject({ method: 'manual', photos: 1, unknown: 1 })
  expect(output).not.toMatch(/period|token|filename|digest|choice|check|image|head/i)
  await button(page, 'Close dialog').click()
  await button(page, 'Discard survey').click()
  expect(methods).toEqual(['manual', 'manual'])
  expect(writes.every((path) => path === '/api/photos/guide' || path === '/api/photos/predict')).toBe(
    true,
  )
  expect(await (await request.get(reports)).json()).toEqual(initial)
})

test('inconsistent stills are rejected and practice never leaks into a new user survey', async ({
  page,
}) => {
  await open(page, false, true)
  await expect(page.getByText('The sample photo could not be verified.')).toBeVisible()
  await expect(button(page, 'Try a sample photo')).toHaveCount(0)
  await button(page, 'Retry sample').click()
  await button(page, 'Try a sample photo').click()
  await button(page, 'Mark shopper').click()
  await expect(page.getByRole('combobox', { name: 'Estimator' })).toHaveCount(0)
  await expect(button(page, 'Prepare guide')).toBeDisabled()
  await button(page, 'Choose files').click()
  await page
    .getByLabel('Choose photos')
    .setInputFiles({ name: 'own.jpg', mimeType: 'image/jpeg', buffer: photo })
  await expect(button(page, 'Set up survey')).toBeDisabled()
  await page.getByRole('checkbox', { name: /permission to use/ }).check()
  await button(page, 'Set up survey').click()
  await expect(page.getByPlaceholder('Zone A2')).toHaveValue('')
  await button(page, 'Mark shopper').click()
  await expect(page.getByRole('combobox', { name: 'Estimator' })).toHaveValue('manual')
  await page.getByRole('checkbox', { name: /checked this shelf/ }).check()
  await button(page, 'Prepare guide').click()
  await expect(page.getByLabel('Photo answer')).toHaveValue('')
  await expect(button(page, 'Fill example answer')).toHaveCount(0)
  await button(page, 'Close dialog').click()
  await button(page, 'Discard survey').click()
})

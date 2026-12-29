import { expect, test, type Page } from '@playwright/test'
import { strFromU8, unzipSync } from 'fflate'

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const approve = (page: Page) => page.getByRole('checkbox', { name: /checked this shelf/ })
const standard = [320, 180]

async function lock(page: Page, sizes: number[][]) {
  const errors: string[] = []
  page.on('pageerror', (error) => errors.push(error.message))
  await page.route('**/api/catalog', async (route) => {
    const response = await route.fetch()
    await route.fulfill({
      response,
      json: { ...(await response.json()), detector: true, gaze: false, astra: false },
    })
  })
  await page.goto('/#/photos')
  const images = await page.evaluate(
    (frames) =>
      frames.map(([width, height], i) => {
        const canvas = document.createElement('canvas')
        canvas.width = width
        canvas.height = height
        const ctx = canvas.getContext('2d')!
        ctx.fillStyle = '#365579'
        ctx.fillRect(0, 0, width, height)
        ctx.fillStyle = '#fff'
        ctx.fillRect(120 + i * 24, 50, 14, 90)
        return canvas.toDataURL('image/png').split(',')[1]
      }),
    sizes,
  )
  await button(page, 'New photo survey').click()
  await page.getByLabel('Choose photos').setInputFiles(
    images.map((image, i) => ({
      name: 'fixture-' + i + '.png',
      mimeType: 'image/png',
      buffer: Buffer.from(image, 'base64'),
    })),
  )
  await page.getByLabel('Check this camera').check()
  await page.getByRole('checkbox', { name: /permission to use/ }).check()
  await button(page, 'Set up check').click()
  await page.getByRole('combobox', { name: 'Columns' }).selectOption('1')
  await button(page, 'Enter targets').click()
  await page.getByRole('combobox', { name: 'Estimator' }).selectOption('manual')
  for (const i of sizes.keys()) {
    await page.getByLabel('Target for photo ' + (i + 1)).selectOption(i % 2 ? 'off' : 'A1')
  }
  await button(page, 'Lock targets').click()
  return errors
}

function answer(prompt: string, choice: string) {
  const check = prompt.match(/^Set "check" to "([a-f0-9]{16})"\./m)![1]
  return JSON.stringify({ check, choice })
}

async function replies(page: Page, choices: Record<string, string>) {
  const pending = page.waitForEvent('download')
  await button(page, 'Download guides ZIP').click()
  const archive = unzipSync(Buffer.concat(await (await (await pending).createReadStream()).toArray()))
  const text = Object.entries(choices)
    .map(([id, choice]) => answer(strFromU8(archive[id + '/task.txt']), choice))
    .join('\n')
  await page.getByLabel('Batch replies').fill(text)
  await button(page, 'Check replies').click()
  return text
}

test('a bad first response or later batch leaves the check and replies ready to retry', async ({
  page,
}) => {
  const errors = await lock(page, [standard, standard, standard])
  const requests: string[] = []
  await page.route('**/api/photos/predict', async (route) => {
    const body = route.request().postDataJSON()
    expect(body).toMatchObject({ method: 'manual', consent: false })
    requests.push(JSON.parse(body.answer).choice)
    const response = await route.fetch()
    expect(response.ok()).toBe(true)
    // Corrupt only the first individual result and the second reply in the first batch attempt.
    const patch =
      requests.length === 1 ? { method: 'gaze' } : requests.length === 4 ? { zone: 'A2' } : {}
    await route.fulfill({ response, json: { ...(await response.json()), ...patch } })
  })
  await approve(page).check()
  await button(page, 'Prepare guide').click()
  const draft = answer(await page.getByLabel('Photo prompt').inputValue(), 'A1.head')
  await page.getByLabel('Photo answer').fill(draft)
  await button(page, 'Import answer').click()
  await expect(page.getByRole('alert')).toContainText('Could not verify the estimate')
  await expect(page.getByLabel('Photo answer')).toHaveValue(draft)
  await expect(button(page, 'Review check')).toHaveCount(0)
  await button(page, 'Import answer').click()
  await button(page, 'Next unanalysed').click()
  for (const i of [1, 2]) {
    await expect(page.getByLabel('Current photo')).toHaveValue(String(i))
    await approve(page).check()
    await button(page, 'Add to batch').click()
  }
  await button(page, 'Open batch · 2').click()
  const text = await replies(page, { p002: 'off', p003: 'A1.head' })
  await button(page, 'Import 2 answers').click()
  await expect(page.getByRole('alert')).toContainText('No answers were imported.')
  await expect(page.getByLabel('Batch replies')).toHaveValue(text)
  await button(page, 'Import 2 answers').click()
  await expect(page.getByRole('dialog', { name: 'Camera check results' })).toContainText('3 correct')
  expect(requests).toEqual(['A1.head', 'A1.head', 'off', 'A1.head', 'off', 'A1.head'])
  expect(errors).toEqual([])
})

test('the locked frame excludes mismatches before the first individual or group approval', async ({
  page,
}) => {
  const errors = await lock(page, [standard, [256, 180], standard, [320, 200]])
  const current = page.getByLabel('Current photo')
  await current.selectOption('1')
  await expect(page.getByRole('alert')).toContainText('320 × 180. This one is 256 × 180.')
  await expect(current.locator('option:checked')).toContainText('different size')
  await expect(approve(page)).toHaveCount(0)
  await expect(button(page, 'Add to batch')).toHaveCount(0)
  await expect(page.getByRole('button', { name: /Review heads locally/ })).toHaveCount(0)
  await button(page, 'Next unanalysed').click()
  await expect(current).toHaveValue('2')
  let scans = 0
  await page.route('**/api/photos/suggest-head', (route) => {
    scans++
    return route.fulfill({ json: { status: 'suggested', head: [0.09, 0.26, 0.24, 0.54] } })
  })
  await button(page, 'Review heads locally · 3').click()
  await expect(page.getByText('Scan complete')).toBeVisible()
  expect(scans).toBe(2)
  await expect(page.getByText('Different image size')).toBeVisible()
  await expect(button(page, 'Confirm shelf and head in photo 4')).toHaveCount(0)
  await button(page, 'Confirm shelf and head in photo 3').click()
  await button(page, 'Queue 1 guide').click()
  await replies(page, { p003: 'A1.head' })
  await button(page, 'Import 1 answer').click()
  await expect(page.getByRole('dialog', { name: 'Camera check results' })).toContainText(
    '1 of 4 selected photos analyzed · 2 different size · 1 pending',
  )
  await button(page, 'Back to photos').click()
  await expect(current.locator('option').nth(3)).toContainText('different size')
  await button(page, 'Next unanalysed').click()
  await expect(current).toHaveValue('0')
  await expect(approve(page)).toBeEnabled()
  expect(errors).toEqual([])
})

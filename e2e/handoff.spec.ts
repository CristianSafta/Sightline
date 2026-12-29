import { test, expect, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import { resolve } from 'node:path'
import { unzipSync, strFromU8 } from 'fflate'

const photo = (digits: string) => ({
  name: 'Private_filename_' + digits + '.jpg',
  mimeType: 'image/jpeg',
  buffer: readFileSync('demo/stills/demo-' + digits + '.jpg'),
})
const button = (p: Page, name: string) => p.getByRole('button', { name, exact: true })
const offline = process.env.SIGHTLINE_TEST_HTML
const job = async (page: Page, name: string) => {
  const pending = page.waitForEvent('download')
  await button(page, name).click()
  const download = await pending
  return Buffer.concat(await (await download.createReadStream()).toArray())
}
const files = async (page: Page) => {
  if (offline) await page.context().setOffline(true)
  await page.goto((offline ? pathToFileURL(resolve(offline)).href : '/') + '#/photos')
  await button(page, 'New photo survey').click()
  await page
    .getByLabel('Choose photos')
    .setInputFiles([photo('00250'), photo('02750'), photo('00250'), photo('05250')])
  await page.getByRole('checkbox', { name: /permission to use/ }).check()
  await button(page, 'Set up survey').click()
  await page.getByPlaceholder('Zone A1').fill('Unshared product')
  await button(page, 'Mark shopper').click()
  if (!offline)
    await page.getByRole('combobox', { name: 'Estimator', exact: true }).selectOption('manual')
}
test('batch binds shuffled replies, reserves duplicates and keeps only counted answers', async ({
  page,
  request,
}) => {
  const calls: string[] = []
  const problems: string[] = []
  page.on('pageerror', (e) => problems.push(e.message))
  page.on('request', (r) => {
    if (offline && /^https?:/.test(r.url())) problems.push('Network request')
    if (r.url().endsWith('/api/photos/predict')) {
      const body = r.postDataJSON()
      if (body.method !== 'manual' || body.consent !== false) problems.push('Paid or local prediction')
      calls.push(body.method)
    }
  })
  const b = (name: string) => button(page, name)
  const checkbox = page.getByRole('checkbox', { name: /checked this shelf/ })
  const current = page.getByLabel('Current photo', { exact: true })
  await files(page)
  for (const index of [0, 1, 3]) {
    await expect(current).toHaveValue(String(index))
    await expect(b('Add to batch')).toBeDisabled()
    await checkbox.check()
    await b('Add to batch').click()
    if (index === 1) {
      await expect(page.getByText(/copy of this photo is queued/)).toBeVisible()
      await b('Next unanalysed').click()
    }
  }
  await expect(b('Review counts')).toHaveCount(0)
  await b('Open batch · 3').click()
  const zipped = await job(page, 'Download guides ZIP')
  const entries = unzipSync(zipped)
  expect(Object.keys(entries).sort()).toEqual(
    [
      'README.txt',
      ...['p001', 'p002', 'p004'].flatMap((k) => [k + '/guide.png', k + '/task.txt']),
    ].sort(),
  )
  expect(zipped.includes('Private_filename')).toBe(false)
  expect(zipped.includes('Unshared product')).toBe(false)
  expect(zipped.includes('A1.head')).toBe(true)
  const draft = (id: string, choice: string) => {
    const raw = strFromU8(entries[id + '/task.txt'])
    expect(raw).not.toMatch(/example answer|Unshared|Private|CHECK_HERE/)
    const check = raw.match(/"check" to "([a-f0-9]{16})"/)?.[1]
    expect(check).toHaveLength(16)
    expect(entries[id + '/guide.png'].slice(0, 4)).toEqual(new Uint8Array([137, 80, 78, 71]))
    return JSON.stringify({ check, choice })
  }
  const one = draft('p001', 'unknown.unclear')
  const two = draft('p002', 'A1.head')
  const last = draft('p004', 'off')
  const answer = page.getByLabel('Batch replies')
  const check = b('Check replies')
  await answer.fill(one + '\n' + two + '\n' + one)
  await check.click()
  await expect(page.getByRole('alert')).toContainText('No answers were imported')
  expect(calls).toHaveLength(0)
  await answer.fill(last + '\n' + one)
  await check.click()
  await expect(page.getByText('2 of 3 matched')).toBeVisible()
  await expect(page.getByText('1 photo will stay queued for later.')).toBeVisible()
  if (!offline) {
    // Fail the second check on the server. Do not commit the successful prefix.
    let seen = 0
    await page.route('**/api/photos/predict', (route) =>
      ++seen === 2
        ? route.fulfill({ status: 422, json: { detail: 'Check failed.' } })
        : route.continue(),
    )
    await b('Import 2 answers').click()
    await expect(page.getByRole('alert')).toContainText('Check failed. No answers were imported.')
    await page.unroute('**/api/photos/predict')
    await expect(b('Import 2 answers')).toBeEnabled()
  }
  await b('Import 2 answers').click()
  const d = page.getByRole('dialog')
  await expect(d).toContainText('Only 2 of 4')
  await expect(d).toContainText('1 pending')
  await expect(d).toContainText('1 duplicate')
  if (!offline) {
    await page.getByLabel('Survey name').fill('Handoff trial')
    await expect(b('Save survey')).toBeDisabled()
  }
  await b('Open batch').click()
  await answer.fill(one)
  await check.click()
  await expect(page.getByRole('alert')).toContainText('does not match')
  await page
    .getByLabel('Open replies')
    .setInputFiles({ name: 'p002.json', mimeType: 'application/json', buffer: Buffer.from(two) })
  await b('Import 1 answer').click()
  await expect(d).toContainText('Only 3 of 4')
  const raw = (await job(page, 'Counts JSON')).toString('utf8')
  const totals = JSON.parse(raw)
  expect(totals).toMatchObject({
    photos: 3,
    on_shelf: 1,
    off: 1,
    unknown: 1,
    method: 'manual',
    selection: { selected: 4, pending: 0, duplicate: 1 },
  })
  expect(totals.zones[0]).toEqual({ id: 'A1', name: 'Unshared product', count: 1 })
  await b('Inspect A1 · Unshared product · 1 photo').click()
  await expect(page.getByAltText('Survey photo')).toBeVisible()
  await expect(d).toContainText('Photo 2 · A1 · Unshared product')
  await b('Back to counts').click()
  await b('Inspect Outside bay · 1 photo').click()
  await expect(d).toContainText('Photo 4 · Outside bay')
  await b('View in survey').click()
  await expect(current).toHaveValue('3')
  await b('Review counts').click()
  expect(raw).not.toMatch(/Private_|p001|A1\.head|\.jpg|token|digest|check|head/i)
  await b('Back').click()
  await current.selectOption('1')
  await expect(page.locator('.photo-outcome')).toContainText('Unshared product')
  await current.selectOption('3')
  await expect(page.locator('.photo-outcome')).toContainText('Outside bay')
  await b('Review counts').click()
  if (!offline) {
    expect(calls).toHaveLength(5)
    const pending = page.waitForResponse(
      (r) => r.url().endsWith('/api/photos/reports') && r.request().method() === 'POST',
    )
    await b('Save survey').click()
    const response = await pending
    expect(response.status()).toBe(201)
    const saved = await response.json()
    try {
      expect(saved.report).toEqual(totals)
    } finally {
      await request.delete('/api/photos/reports/' + saved.id, { headers: { 'X-Sightline': '1' } })
    }
  } else {
    expect(calls).toHaveLength(0)
    await expect(b('Save survey')).toHaveCount(0)
    await b('Close dialog').click()
    await b('Discard survey').click()
    await page
      .getByLabel('Counts JSON file')
      .setInputFiles({ name: 'survey.json', mimeType: 'application/json', buffer: Buffer.from(raw) })
    await expect(d).toContainText('Unshared product')
    await expect(d.locator('img')).toHaveCount(0)
  }
  expect(problems).toEqual([])
})

test('changing an approved head invalidates its old reply and clearing the queue releases the grid', async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 760 })
  const b = (name: string) => button(page, name)
  await files(page)
  const add = async () => {
    await page.getByRole('checkbox', { name: /checked this shelf/ }).check()
    await b('Add to batch').click()
    await expect(page.getByLabel('Current photo', { exact: true })).toHaveValue('1')
    await b('Open batch · 1').click()
  }
  await add()
  const files1 = unzipSync(await job(page, 'Download guides ZIP'))
  const check = strFromU8(files1['p001/task.txt']).match(/"check" to "([a-f0-9]{16})"/)?.[1]
  await b('Back to photos').click()
  await b('Previous photo').click()
  await b('Remove from batch').click()
  await b('Head box top left').press('ArrowRight')
  await add()
  await page.getByLabel('Batch replies').fill(JSON.stringify({ check, choice: 'A1.head' }))
  await b('Check replies').click()
  await expect(page.getByRole('alert')).toContainText('does not match')
  const overflow = await page
    .getByRole('dialog')
    .evaluate((d) =>
      Math.max(
        ...[d, ...d.querySelectorAll('.dialog-body,.dialog-footer,.batch-step')].map(
          (e) => e.scrollWidth - e.clientWidth,
        ),
      ),
    )
  expect(overflow).toBeLessThanOrEqual(1)
  await b('Clear batch').click()
  await b('Remove all from batch').click()
  await expect(b('Shelf corners')).toBeEnabled()
  await b('Shelf corners').click()
  await expect(page.getByPlaceholder('Zone A1')).toHaveValue('Unshared product')
})
test('100 approved photos download in five groups and return as one matched JSONL file', async ({
  page,
  request,
}) => {
  test.setTimeout(200000)
  const b = (name: string) => button(page, name)
  if (offline) await page.context().setOffline(true)
  await page.goto((offline ? pathToFileURL(resolve(offline)).href : '/') + '#/photos')
  await b('New photo survey').click()
  const fixture = await page.evaluate(() => {
    const canvas = document.createElement('canvas')
    canvas.width = 320
    canvas.height = 180
    const ctx = canvas.getContext('2d')!
    return Array.from({ length: 100 }, (_, i) => {
      ctx.fillStyle = '#365579'
      ctx.fillRect(0, 0, 320, 180)
      ctx.fillStyle = '#fcfcfc'
      ctx.fillRect(100, 12, 210, 155)
      ctx.fillStyle = '#01bcbc'
      ctx.fillRect(32, 34, 48, 43)
      ctx.fillStyle = '#2541bc'
      ctx.fillRect(103 + i * 2, 50, 8, 100)
      return canvas.toDataURL('image/png').split(',')[1]
    })
  })
  await page.getByLabel('Choose photos').setInputFiles(
    fixture.map((f, i) => ({
      name: 'Private-' + i + '.png',
      mimeType: 'image/png',
      buffer: Buffer.from(f, 'base64'),
    })),
  )
  await page.getByRole('checkbox', { name: /permission to use/ }).check()
  await b('Set up survey').click()
  await b('Mark shopper').click()
  if (!offline)
    await page.getByRole('combobox', { name: 'Estimator', exact: true }).selectOption('manual')
  const field = page.getByRole('checkbox', { name: /checked this shelf/ })
  const ordinal = page.getByLabel('Current photo', { exact: true })
  for (let i = 0; i < 100; i++) {
    await expect(ordinal).toHaveValue(String(i))
    await expect(field).not.toBeChecked()
    await field.check()
    await b('Add to batch').click()
  }
  await b('Open batch · 100').click()
  const select = page.getByLabel('Download group')
  await expect(select.locator('option')).toHaveCount(5)
  const replies = []
  for (let n = 0; n < 5; n++) {
    await select.selectOption(String(n))
    const contents = unzipSync(await job(page, 'Download guides ZIP'))
    expect(Object.keys(contents)).toHaveLength(41)
    for (let j = 0; j < 20; j++) {
      const ordinal = n * 20 + j + 1
      const tag = 'p' + String(ordinal).padStart(3, '0')
      const check = strFromU8(contents[tag + '/task.txt']).match(/"check" to "([a-f0-9]{16})"/)?.[1]
      expect(check).toHaveLength(16)
      expect(contents[tag + '/guide.png'].length).toBeGreaterThan(100)
      replies.push(
        JSON.stringify({ check, choice: ['A1.head', 'unknown.unclear', 'off', 'B3.eyes'][ordinal % 4] }),
      )
    }
  }
  await page.getByLabel('Open replies').setInputFiles({
    name: 'answers.jsonl',
    mimeType: 'application/x-ndjson',
    buffer: Buffer.from(replies.reverse().join('\n')),
  })
  await expect(page.getByText('100 of 100 matched')).toBeVisible()
  await b('Import 100 answers').click()
  await expect(page.getByRole('heading', { name: 'Review photo counts' })).toBeVisible({
    timeout: 45000,
  })
  const result = JSON.parse((await job(page, 'Counts JSON')).toString())
  expect(result).toMatchObject({
    photos: 100,
    on_shelf: 50,
    off: 25,
    unknown: 25,
    selection: { selected: 100, pending: 0, duplicate: 0 },
  })
  expect(result.zones.map((z: { count: number }) => z.count)).toEqual([25, 0, 0, 0, 0, 25])
  await b('Inspect B3 · 25 photos').click()
  await page.getByLabel('Matching photo', { exact: true }).selectOption('24')
  await expect(page.getByRole('dialog')).toContainText('Photo 99 · B3')
  await b('Back to counts').click()
  if (!offline) {
    await page.getByLabel('Survey name').fill('100 synthetic frames')
    const response = page.waitForResponse(
      (r) => r.url().endsWith('/api/photos/reports') && r.request().method() === 'POST',
    )
    await b('Save survey').click()
    const raw = await response
    expect(raw.status()).toBe(201)
    const saved = await raw.json()
    try {
      expect(saved.report).toEqual(result)
    } finally {
      await request.delete('/api/photos/reports/' + saved.id, { headers: { 'X-Sightline': '1' } })
    }
  }
})

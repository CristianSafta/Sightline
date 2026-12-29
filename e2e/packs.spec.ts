import { test, expect, type Page } from '@playwright/test'
import { pathToFileURL } from 'node:url'
import { resolve } from 'node:path'

const offline = process.env.SIGHTLINE_TEST_HTML
const app = (offline ? pathToFileURL(resolve(offline)).href : '/') + '#/actions?study='
const receipt = { name: 'private.json', mimeType: 'application/json' }
const counts = {
  method: 'manual',
  model: 'Imported',
  version: '1',
  rows: 1,
  cols: 2,
  photos: 3,
  on_shelf: 2,
  unknown: 1,
  off: 0,
  zones: [
    { id: 'A1', name: 'Old product', count: 2 },
    { id: 'A2', name: '', count: 0 },
  ],
}
const upc = '036000291452'
const berry = '9520000000011'
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const save = async (page: Page) => {
  const download = page.waitForEvent('download')
  await button(page, 'Save JSON').click()
  const stream = await (await download).createReadStream()
  return Buffer.concat(await stream.toArray())
}
async function blank(page: Page) {
  const fill = (label: string, text: string) => page.getByLabel(label, { exact: true }).fill(text)
  await button(page, 'Your shelf').click()
  await fill('Fixture', 'Café · Freezer 9')
  await fill('Plan revision', 'v3')
  await fill('Slot 1', 'A4')
  await fill('Planned product 1', 'Rice')
  await fill('Approved UPC-A or EAN-13 1', upc)
  await button(page, 'Lock plan and check').click()
}
async function photo(page: Page, multiple = false) {
  const url = await page.evaluate((multi) => {
    const canvas = document.createElement('canvas')
    canvas.width = multi ? 1040 : 520
    canvas.height = 240
    const c = canvas.getContext('2d')!
    c.fillStyle = 'white'
    c.fillRect(0, 0, canvas.width, canvas.height)
    c.fillStyle = 'black'
    const bars = [
      '10100011010111101010111100011010001101000110101010110110011101001100110101110010011101101100101',
    ]
    if (multi)
      bars.push(
        '10101100010011011010011100011010100111000110101010111001011100101110010111001011001101100110101',
      )
    bars.forEach((pattern, n) =>
      [...pattern].forEach((bar, i) => {
        if (bar === '1') c.fillRect(520 * n + 70 + i * 4, 20, 4, 180)
      }),
    )
    return canvas.toDataURL('image/png')
  }, multiple)
  return {
    name: 'phone-private.png',
    mimeType: 'image/png',
    buffer: Buffer.from(url.split(',')[1], 'base64'),
  }
}
test.beforeEach(async ({ page }) => {
  if (offline) await page.context().setOffline(true)
})
test('audit an accepted mistake, scan both samples and reopen the conflicting history', async ({
  page,
}) => {
  await page.goto(app + 'products')
  const area = page.locator('.scan-budget')
  await expect(area.locator('.scan-outcome h3')).toContainText('4 of 6')
  const slider = area.getByRole('slider', { name: 'Independent checks' })
  for (let i = 0; i < 4; i++) await slider.press('ArrowRight')
  await expect(area.locator('.scan-note')).toContainText('4–6')
  await area.getByRole('button', { name: /^Open picture 14 / }).click()
  await expect(page.getByLabel('Product picture')).toHaveValue('14')
  await expect(page.locator('.product-truth')).toContainText('Banana')
  await area.getByRole('link', { name: /Check a pack/ }).click()
  await expect(page.getByRole('img', { name: 'Example EAN-13 ' + berry })).toBeVisible()
  await button(page, 'Read sample label').click()
  await expect(page.locator('.pack-confirm b')).toHaveText(berry)
  await expect(button(page, 'Save JSON')).toBeDisabled()
  await button(page, 'Confirm digits').click()
  await expect(page.locator('.pack-receipt')).toHaveAttribute('data-state', 'different')
  await button(page, 'Check again').click()
  await button(page, 'Read sample label').click()
  await button(page, 'Confirm digits').click()
  const record = await save(page)
  const v = JSON.parse(record.toString())
  expect(v.practice).toBe(true)
  expect(v.outcomes[0]).toEqual({ slot: 'B', state: 'conflict', attempts: 2 })
  await button(page, 'Restart').click()
  const open = page.getByLabel('Open pack check')
  await open.setInputFiles({
    ...receipt,
    buffer: Buffer.from(record.toString().replace('"conflict"', '"match"')),
  })
  await expect(page.getByText(/Use an unmodified Sightline pack/)).toBeVisible()
  await expect(page.locator('.pack-log')).toHaveCount(0)
  await open.setInputFiles({ ...receipt, buffer: record })
  await expect(page.locator('.pack-receipt')).toHaveAttribute('data-state', 'conflict')
  expect((await save(page)).equals(record)).toBe(true)
})

test('load two survey slots, compare real photo inputs locally, leave the second open', async ({
  page,
  baseURL,
}) => {
  const errors: string[] = []
  page.on('request', (r) => {
    if (
      /^https?:/.test(r.url()) &&
      (offline ||
        !baseURL ||
        r.method() !== 'GET' ||
        new URL(r.url()).origin !== new URL(baseURL).origin ||
        r.url().includes('phone-private'))
    )
      errors.push(r.url())
  })
  page.on('pageerror', (err) => errors.push(err.message))
  const click = (s: string) => button(page, s).click()
  await page.goto(app + 'packs')
  await page.setViewportSize({ width: 320, height: 640 })
  await click('Your shelf')
  await page
    .getByLabel('Load photo counts for a pack check')
    .setInputFiles({ ...receipt, buffer: Buffer.from(JSON.stringify(counts)) })
  await expect(page.getByLabel('Slot 1', { exact: true })).toHaveValue('A1')
  await page.getByLabel('Fixture', { exact: true }).fill('Chilled')
  await page.getByLabel('Plan revision').fill('v1')
  for (const n of [1, 2]) {
    await page.getByLabel('Planned product ' + n).fill(n === 1 ? 'A'.repeat(60) : 'Apples')
    await page.getByLabel('Approved UPC-A or EAN-13 ' + n).fill(n === 1 ? berry : '4006381333931')
  }
  await click('Lock plan and check')
  await expect(page.getByText(/952 is reserved/)).toBeVisible()
  await page.getByLabel('Approved UPC-A or EAN-13 1').fill(upc)
  await click('Lock plan and check')
  await expect(page.locator('.pack-reader')).toContainText('Old product')
  const picker = page.getByLabel('Choose a barcode photo')
  await picker.setInputFiles(await photo(page, true))
  await expect(page.getByText(/More than one code/)).toBeVisible()
  await picker.setInputFiles(await photo(page))
  await expect(page.locator('.pack-confirm b')).toHaveText('0' + upc)
  await click('Confirm digits')
  await expect(page.locator('.pack-receipt')).toHaveAttribute('data-state', 'match')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
  await click('Next unchecked slot')
  await expect(page.locator('.pack-target span')).toHaveText('Slot A2')
  await click('I can’t read it')
  await click('Record unreadable')
  await page.getByRole('link', { name: 'Compare products' }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await click('Cancel')
  const data = await save(page)
  expect(data.toString()).not.toMatch(/private|data:image|shot|filename|base64/)
  const v = JSON.parse(data.toString())
  expect(v.plan.slots[0].survey).toEqual({ name: 'Old product', count: 2 })
  expect(v.checks[0].source).toBe('photo')
  expect(v.outcomes[1].state).toBe('unreadable')
  expect(v.practice).toBe(false)
  expect(errors).toEqual([])
})

test('reject a second tap on Check and keep unsaved entries through navigation', async ({ page }) => {
  await page.setViewportSize({ width: 768, height: 1024 })
  await page.goto(app + 'packs')
  await blank(page)
  await page.getByLabel('Type or scan digits').fill(upc)
  await button(page, 'Check').dblclick({ delay: 70 })
  await expect(button(page, 'Confirm digits')).toBeVisible()
  await expect(page.locator('.pack-log')).toHaveCount(0)
  await button(page, 'Confirm digits').click()
  await button(page, 'New list').click()
  await button(page, 'Cancel').click()
  await expect(page.locator('.pack-log')).toContainText('0' + upc)
  await button(page, 'Practice').click()
  await button(page, 'Discard changes').click()
  await expect(page.locator('.pack-log')).toHaveCount(0)
})

test('a slow barcode read cannot lock a later plan or permit a race with a file import', async ({
  page,
}) => {
  await page.goto(app + 'packs')
  const example = await save(page)
  await page.evaluate(() => {
    const native = File.prototype.arrayBuffer
    File.prototype.arrayBuffer = async function () {
      // The offline practice photo also reads a File for its checksum on
      // remount. Delay just the two operations under test.
      if (this.name !== 'practice.png' && this.name !== 'private.json') return native.call(this)
      const gate = new Promise<void>((done) => {
        window.addEventListener('continue-file', () => done(), { once: true })
      })
      document.body.dataset.reading = this.name
      document.body.dataset.file = 'waiting'
      await gate
      document.body.dataset.file = 'ready'
      return native.call(this)
    }
  })
  const waiting = async (name: string) => {
    await expect(page.locator('body')).toHaveAttribute('data-reading', name)
    await expect(page.locator('body')).toHaveAttribute('data-file', 'waiting')
  }
  const release = async () => {
    await page.evaluate(() => dispatchEvent(new Event('continue-file')))
    await expect(page.locator('body')).toHaveAttribute('data-file', 'ready')
  }
  await button(page, 'Read sample label').click()
  await waiting('practice.png')
  await blank(page)
  await release()
  await save(page)
  await page.getByLabel('Open pack check').setInputFiles({ ...receipt, buffer: example })
  await waiting(receipt.name)
  await expect(page.locator('.pack-stage')).toHaveAttribute('inert', '')
  await expect(page.locator('.pack-queue')).toContainText('Freezer 9')
  await release()
  await expect(page.locator('.pack-photo img')).toBeVisible()
  await expect(button(page, 'Open JSON')).toBeEnabled()
})

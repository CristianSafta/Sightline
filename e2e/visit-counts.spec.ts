import { expect, test, type Page } from '@playwright/test'
import { randomBytes } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { toDownload, type VisitTable } from '../ui/visitReport'
import { codeVisit } from '../ui/visitPaths'

const offline = process.env.SIGHTLINE_TEST_HTML
const home = offline ? pathToFileURL(resolve(offline)).href : '/'
const url = home + '#/shopper?view=counts'
const problems = new WeakMap<Page, string[]>()
const button = (p: Page, name: string) => p.getByRole('button', { name, exact: true })
const report = (items: Record<string, number>): VisitTable => ({
  source: 'local',
  reader: 'operator',
  counts: Object.entries(items).map(([key, n]) => ({ ...codeVisit(key), n })),
})
const file = (name: string, data: unknown) => ({
  name,
  mimeType: 'application/json',
  buffer: Buffer.from(JSON.stringify(data)),
})
test.beforeEach(async ({ page, baseURL }) => {
  if (offline) await page.context().setOffline(true)
  const issues: string[] = []
  problems.set(page, issues)
  page.on('pageerror', (e) => issues.push(e.message))
  page.on('request', (r) => {
    if (!/^https?:/.test(r.url())) return
    if (offline || !baseURL || r.method() !== 'GET' || new URL(r.url()).origin !== baseURL)
      issues.push(r.url())
  })
})
test.afterEach(async ({ page }) => {
  expect(problems.get(page)).toEqual([])
})
test('Counts shows both experiment totals without filters or sliders', async ({ page }) => {
  await page.goto(url)
  const totals = page.getByRole('table', { name: 'Astra readings of the same scripted visits' })
  await expect(page.locator('.vp-finding')).toContainText('14 scripted visits')
  await expect(page.locator('.vp-finding h2')).toContainText('6 of 12 reaches')
  await expect(totals.locator('tbody th')).toHaveText(['Same row', 'Other row', 'No reach', 'Unclear'])
  await expect(totals.locator('tbody td')).toHaveText(['6', '4', '6', '5', '2', '2', '0', '3'])
  await expect(totals.locator('tfoot td')).toHaveText(['14', '14'])
  await expect(page.locator('.vp-note')).toContainText('viewed the last picture twice')
  await expect(button(page, 'Compare reports')).toHaveCount(0)
  await expect(page.getByRole('slider')).toHaveCount(0)
  await expect(page.getByRole('combobox')).toHaveCount(0)
  const details = button(page, 'Visit details')
  await expect(details).toHaveAttribute('aria-expanded', 'false')
  await expect(page.locator('.vp-graph')).toHaveCount(0)
  await page.setViewportSize({ width: 320, height: 710 })
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
  await details.click()
  await button(page, 'Pair 2').click()
  await expect(totals.locator('tfoot td')).toHaveText(['14', '14'])
  await details.click()
  await expect(page.locator('.vp-graph')).toHaveCount(0)
  await expect(button(page, 'Counts JSON')).toHaveCount(0)
})

test('saved visit counts still open and export without comparisons or local IDs', async ({
  page,
  request,
}) => {
  test.skip(!!offline, 'SQLite is installed only')
  const path = '/api/customer-reports'
  const headers = { 'X-Sightline': '1' }
  const id = randomBytes(16).toString('hex')
  const sample = report({ AAR: 3, BBR: 1 })
  const r = await request.post(path, { headers, data: { id, ...sample } })
  expect(r.status()).toBe(201)
  try {
    await page.goto(home + '#/library')
    const row = page.locator('.vw-saved-row').first()
    await row.locator(':scope > summary').click()
    await expect(button(page, 'Compare reports')).toHaveCount(0)
    const pending = page.waitForEvent('download')
    await row.getByRole('button', { name: 'Counts JSON' }).click()
    const result = readFileSync(await (await pending).path(), 'utf8')
    expect(result).not.toContain(id)
    expect(JSON.parse(result)).toEqual(toDownload(sample))
    await row.getByRole('button', { name: 'Explore these counts' }).click()
    await expect(page.getByRole('dialog').locator('.vp-matches')).toContainText('4 / 4')
  } finally {
    await request.delete(path + '/' + id, { headers })
  }
})

test('late file reads cannot undo a new choice or reopen closed counts', async ({ page }) => {
  await page.addInitScript(() => {
    const read = File.prototype.text
    File.prototype.text = async function () {
      const text = await read.call(this)
      if (this.name.startsWith('delayed')) {
        document.body.dataset.waiting = this.name
        await new Promise<void>((resume) =>
          window.addEventListener(this.name, () => resume(), { once: true }),
        )
        document.body.dataset.done = this.name
      }
      return text
    }
  })
  await page.goto(url)
  const input = page.getByLabel('Visit counts file')
  const matches = page.locator('.vp-matches')
  const delayed = async (name: string, data: unknown) => {
    await input.setInputFiles(file(name, data))
    await expect(page.locator('body')).toHaveAttribute('data-waiting', name)
  }
  const release = async (name: string) => {
    await page.evaluate((name) => window.dispatchEvent(new Event(name)), name)
    await expect(page.locator('body')).toHaveAttribute('data-done', name)
  }
  const old = toDownload(report({ AAR: 4 }))
  await delayed('delayedA.json', old)
  await input.setInputFiles(file('new.json', toDownload(report({ AAR: 1 }))))
  await expect(matches).toContainText('1 / 1')
  await release('delayedA.json')
  await expect(matches).toContainText('1 / 1')
  await delayed('delayedB.json', old)
  await button(page, 'Close file').click()
  await release('delayedB.json')
  await expect(page.locator('.vp-totals')).toBeVisible()
  await expect(matches).toHaveCount(0)
})

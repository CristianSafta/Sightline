import { expect, test, type Page } from '@playwright/test'
import { execFileSync } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { toDownload, type VisitTable } from '../ui/visitReport'
import { codeVisit } from '../ui/visitPaths'

const python =
  process.env.SIGHTLINE_TEST_PYTHON ??
  (process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python')
const offline = process.env.SIGHTLINE_TEST_HTML
const home = offline ? pathToFileURL(resolve(offline)).href : '/'
const url = home + '#/shopper?view=counts'
const problems = new WeakMap<Page, string[]>()
const button = (p: Page, name: string) => p.getByRole('button', { name, exact: true })
const selected = (p: Page) => p.locator('.vc-ask select')
const rates = (p: Page) => p.locator('.vc-side strong')
const claim = (p: Page) => p.locator('.vc-verdict h3')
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
async function download(p: Page) {
  const wait = p.waitForEvent('download')
  await button(p, 'Comparison JSON').click()
  const saved = await (await wait).path()
  expect(
    execFileSync(python, ['-B', '-S', '-m', 'scripts.visit_comparison', saved], { encoding: 'utf8' }),
  ).toContain('Recounted both reports')
  return JSON.parse(readFileSync(saved, 'utf8'))
}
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
test('linked visits separate identical marginals and carry unclear results through the comparison', async ({
  page,
}) => {
  await page.goto(url)
  const open = button(page, 'Compare reports')
  await open.click()
  await expect(rates(page)).toHaveText(['100%', '0%'])
  await expect(claim(page)).toHaveText('Report A has the higher share')
  await expect(page.locator('.vc-verdict p')).toHaveText('B minus A is −100 percentage points.')
  await button(page, 'Change one visit').click()
  await expect(page.locator('.vc-verdict p')).toContainText('−100 to −50')
  await button(page, 'Try 2 visits').click()
  await expect(claim(page)).toHaveText('One group could be empty')
  await page.getByText('Show the counts at each end of the range').click()
  await expect(page.locator('.vc-details tbody tr').last().locator('td').last()).toHaveText('2')
  await selected(page).selectOption('back')
  await expect(page.locator('.vc-slider input')).toHaveValue('0')
  await expect(claim(page)).toHaveText('Both shares are the same')
  await button(page, 'Same visits').click()
  await expect(selected(page)).toHaveValue('return')
  await expect(rates(page)).toHaveText(['100%', '25–100%'])
  await expect(page.locator('.vc-base')).toHaveText([
    '4 eligible before corrections',
    '1–4 eligible before corrections',
  ])
  await expect(claim(page)).toHaveText('A tie is possible')
  await expect(page.locator('.vc-verdict p')).toContainText('−75 to 0')
  await button(page, 'Swap reports').click()
  await expect(rates(page)).toHaveText(['25–100%', '100%'])
  await expect(page.locator('.vc-verdict p')).toContainText('0 to +75')
  await page.setViewportSize({ width: 320, height: 680 })
  for (const q of [
    'same',
    'topReturn',
    'bottomReturn',
    'lifted',
    'back',
    'looked',
    'reached',
    'return',
  ]) {
    await selected(page).selectOption(q)
    await expect
      .poll(() => page.locator('.vc-dialog').evaluate((d) => d.scrollWidth - d.clientWidth))
      .toBe(0)
  }
  const saved = await download(page)
  expect(saved.result).toMatchObject({
    question: 'return',
    a: { yes: 1, no: 0, open: 3, outside: 10 },
    b: { yes: 4, no: 0, open: 0, outside: 10 },
  })
  await page.keyboard.press('Escape')
  await expect(open).toBeFocused()
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
})

test('two files, one correction allowance and no misleading rate on an empty group', async ({
  page,
}) => {
  const first = report({ AAH: 1, AAR: 1, AAS: 5, UUS: 3 })
  const second = report({ UBR: 2, ABR: 1 })
  await page.goto(url)
  await page.getByLabel('Visit counts file').setInputFiles(file('start.json', toDownload(first)))
  await expect(button(page, 'Close file')).toBeVisible()
  await button(page, 'Compare reports').click()
  await expect(claim(page)).toHaveCount(0)
  const b = page.getByLabel('Counts file for B')
  const a = page.getByLabel('Counts file for A')
  await b.setInputFiles(file('wrong.json', { ...toDownload(second), total: 90 }))
  await expect(page.locator('.vc-body')).toContainText('Report B did not change')
  await expect(claim(page)).toHaveCount(0)
  await b.setInputFiles(file('private-b.json', toDownload(second)))
  await selected(page).selectOption('return')
  await expect(rates(page)).toHaveText(['50%', '100%'])
  await expect(claim(page)).toHaveText('Report B has the higher share')
  await button(page, 'Change one visit').click()
  await expect(claim(page)).toHaveText('A tie is possible')
  await a.setInputFiles(file('no.json', { ...toDownload(first), clip: 'irrelevant' }))
  await expect(page.locator('.vc-body')).toContainText('Report A did not change')
  const check = await download(page)
  expect(check.a).toEqual(first)
  expect(check.b).toEqual(second)
  expect(check.result).toMatchObject({
    question: 'return',
    budget: 1,
    eraseAt: 1,
    range: { min: { difference: 0 }, max: { difference: 6, scale: 6 } },
  })
  expect(JSON.stringify(check)).not.toMatch(/private-b|start\.json|irrelevant/)
  await a.setInputFiles(file('a'.repeat(120) + '.json', toDownload(report({ AAS: 2 }))))
  await expect(rates(page)).toHaveText(['—', '100%'])
  await expect(claim(page)).toHaveText('No comparison available')
  await expect(page.locator('.vc-budget')).toHaveCount(0)
  await page.setViewportSize({ width: 320, height: 710 })
  await expect
    .poll(() => page.locator('.vc-dialog').evaluate((d) => d.scrollWidth - d.clientWidth))
    .toBe(0)
  await button(page, 'Use starting report').click()
  await expect(claim(page)).toHaveCount(0)
  await page.keyboard.press('Escape')
  await expect(button(page, 'Close file')).toBeVisible()
})

test('comparing saved counts reads multiple pages and keeps local ids out of the file', async ({
  page,
  request,
}) => {
  test.skip(!!offline, 'SQLite is installed only')
  const path = '/api/customer-reports'
  const headers = { 'X-Sightline': '1' }
  const ids: string[] = []
  try {
    for (let j = 0; j < 8; j++) {
      const id = randomBytes(16).toString('hex')
      const data = { id, ...report(j === 7 ? { AAR: 3, BBR: 1 } : { ABH: 2, BAR: j + 1 }) }
      const r = await request.post(path, { headers, data })
      expect(r.status()).toBe(201)
      ids.push(id)
    }
    await page.goto(home + '#/library')
    await page.locator('.vw-saved-row summary').first().click()
    await page.locator('.vw-saved-row').first().getByRole('button', { name: 'Compare reports' }).click()
    await expect(rates(page)).toHaveText(['100%'])
    await button(page, 'Browse saved reports for B').click()
    await expect(page.locator('.vc-history h3')).toBeFocused()
    await button(page, 'Keep previous choice').click()
    await expect(button(page, 'Browse saved reports for B')).toBeFocused()
    await page.keyboard.press('Enter')
    await expect(page.locator('.vc-list > button')).toHaveCount(6)
    await button(page, 'Next page of saved reports').click()
    await expect(page.locator('.vc-history h3')).toContainText('Page 2')
    await expect(page.locator('.vc-history h3')).toBeFocused()
    await page.locator('.vc-list > button').first().click()
    await expect(button(page, 'Browse saved reports for B')).toBeFocused()
    await expect(rates(page)).toHaveText(['100%', '0%'])
    const saved = await download(page)
    for (const id of ids) expect(JSON.stringify(saved)).not.toContain(id)
    expect(saved.b).toEqual(report({ ABH: 2, BAR: 2 }))
    await button(page, 'Browse saved reports for B').click()
    await page.locator('.vc-list > button').first().click()
    await expect(page.locator('.vc-dialog')).toContainText('Both sides show the same saved report')
    await page.keyboard.press('Escape')
    for (const id of ids) expect((await request.get(path + '/' + id)).status()).toBe(200)
  } finally {
    for (const id of ids) await request.delete(path + '/' + id, { headers })
  }
})

test('late file reads cannot undo a newer choice, opposite sides can finish independently', async ({
  page,
}) => {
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
  await button(page, 'Compare reports').click()
  const a = page.getByLabel('Counts file for A'),
    b = page.getByLabel('Counts file for B')
  const ab = report({ AAR: 2, ABH: 3 }),
    cd = report({ BBR: 1, ABR: 4 })
  const submit = async (slot: typeof a, name: string, data: unknown) => {
    await slot.setInputFiles(file(name, data))
    await expect(page.locator('body')).toHaveAttribute('data-waiting', name)
  }
  const release = async (name: string) => {
    await page.evaluate((name) => window.dispatchEvent(new Event(name)), name)
    await expect(page.locator('body')).toHaveAttribute('data-done', name)
  }
  await submit(a, 'delayedA.json', toDownload(ab))
  await submit(b, 'delayedB.json', toDownload(cd))
  await release('delayedB.json')
  await expect(button(page, 'Comparison JSON')).toBeDisabled()
  await release('delayedA.json')
  await expect(rates(page)).toHaveText(['40%', '20%'])
  await submit(a, 'delayedStale.json', toDownload(cd))
  await a.setInputFiles(file('new.json', toDownload(report({ AAR: 1 }))))
  await expect(rates(page)).toHaveText(['100%', '20%'])
  await release('delayedStale.json')
  const saved = await download(page)
  expect(saved.a).toEqual(report({ AAR: 1 }))
  expect(saved.b).toEqual(cd)
  await submit(a, 'delayedInvalid.json', {})
  await submit(b, 'delayedOther.json', toDownload(ab))
  await button(page, 'Same visits').click()
  await release('delayedInvalid.json')
  await release('delayedOther.json')
  await expect(rates(page)).toHaveText(['100%', '25–100%'])
  await expect(page.locator('.vc-body')).not.toContainText('did not change')
  await expect(button(page, 'Comparison JSON')).toBeEnabled()
})

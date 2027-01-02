/** Exercise the installed UI via python -m scripts.shopper_story with a disposable library. */
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { existsSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { chromium, expect } from '@playwright/test'

const [action, port, out, home] = process.argv.slice(2)
assert.ok(['save', 'reopen'].includes(action) && /^\d+$/.test(port))
assert.equal(process.env.SIGHTLINE_HOME, home)
assert.match(home, /[\\/]shopper-proof[\\/]work-[^/\\]+[\\/]home$/)
assert.ok(!process.env.OPENAI_API_KEY)
const base = 'http://127.0.0.1:' + port
const channel =
  process.env.PLAYWRIGHT_CHANNEL ??
  (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined)
const browser = await chromium.launch({ channel })
const scale = 1.5
const issues = []
const records = { action, browser: browser.version(), posts: [], visits: [], shots: {} }
try {
  const ctx = await browser.newContext({
    viewport: { width: 1280, height: 1000 },
    deviceScaleFactor: scale,
    reducedMotion: 'reduce',
    acceptDownloads: true,
    serviceWorkers: 'block',
  })
  const page = await ctx.newPage()
  const button = (name) => page.getByRole('button', { name, exact: true })
  page.setDefaultTimeout(30000)
  await page.route('**/*', async (route) => {
    const request = route.request()
    const url = new URL(request.url())
    if (
      url.origin !== base ||
      (request.method() !== 'GET' &&
        (action !== 'save' || request.method() !== 'POST' || url.pathname !== '/api/customer-reports'))
    ) {
      issues.push('Unexpected request ' + request.method() + ' ' + url.pathname)
      return route.abort()
    }
    if (request.method() === 'POST') records.posts.push(request.postDataJSON())
    return route.continue()
  })
  page.on('pageerror', (e) => issues.push(e.message))
  page.on('response', (r) => {
    if (r.status() >= 400) issues.push(r.status() + ' ' + r.url())
  })
  async function film(key, selectors) {
    await page.mouse.move(2, 2)
    await page.evaluate(async () => {
      window.scrollTo(0, 0)
      await document.fonts.ready
      await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))
    })
    const regions = {}
    for (const [name, q] of Object.entries(selectors)) {
      const el = typeof q === 'string' ? page.locator(q) : q
      const rect = await el.boundingBox()
      assert.ok(rect, key + ' missing ' + name)
      regions[name] = Object.fromEntries(Object.entries(rect).map(([k, v]) => [k, Math.round(v)]))
    }
    const filename = key + '.png'
    const image = await page.screenshot({
      path: resolve(out, filename),
      animations: 'disabled',
      fullPage: true,
    })
    records.shots[key] = {
      filename,
      regions,
      width: image.readUInt32BE(16) / scale,
      height: image.readUInt32BE(20) / scale,
    }
  }
  if (action === 'save') {
    const order = [
      'A-reachB',
      'B-reachA',
      'A-reachA',
      'B-reachB',
      ...['A', 'B'].flatMap((look) =>
        ['gripA', 'gripB', 'approachA', 'approachB', 'idle'].map((end) => look + '-' + end),
      ),
    ]
    await page.goto(base + '/#/shopper?view=try&clip=' + order[0])
    for (const [i, id] of order.entries()) {
      console.log('Checking ' + (i + 1) + ' of ' + order.length + ' · ' + id)
      if (i) {
        await button('Add another visit').click()
        await page.getByLabel('Example visit').selectOption(id)
        await button('Open example clip').click()
      }
      const pics = page.locator('.vw-frames button')
      await expect(pics).toHaveCount(5, { timeout: 45000 })
      await expect(button('Key views')).toHaveAttribute('aria-pressed', 'true')
      if (!i) {
        await pics.nth(2).click()
        await page.locator('.vw-preview img').evaluate((e) => e.decode())
        await film('choose', {
          panel: '.vw-picker',
          action: button('Review five pictures'),
          frames: '.vw-frames',
        })
      }
      await button('Review five pictures').click()
      await expect(page.locator('.vw-read')).toContainText('1 of 5', { timeout: 30000 })
      if (!i) await button('Import replies').click()
      await expect(button('Load recorded replies')).toHaveCount(0)
      for (let j = 0; j < 4; j++) await button('Next picture').click()
      await expect(page.locator('.vw-green')).toContainText('All five viewed')
      await button('Load recorded replies').click()
      await expect(button('Count this visit')).toBeDisabled()
      await button('Check both replies').click()
      if (id.includes('-reach')) {
        // Renderer reference. For key views, only visit picture 3 shows the
        // entire can off the shelf. Picture 5 shows its final placement.
        await expect(button('Count this visit')).toBeDisabled()
        await button('Out in picture 3').click()
        await expect(button('Count this visit')).toBeDisabled()
        await button('Back in picture 5').click()
      } else {
        await expect(page.locator('.ie-box')).toHaveCount(0)
      }
      await expect(button('Count this visit')).toBeEnabled()
      if (!i) {
        await expect(page.locator('.vw-instructions')).toContainText(
          'Upper row → Lower row · Out and back',
        )
        await film('replies', {
          panel: '.vw-final aside',
          action: button('Count this visit'),
          answer: '.vw-instructions > p.se-note',
        })
      }
      await button('Count this visit').click()
      await expect(page.locator('.vw-counts h3')).toContainText(String(i + 1) + ' visit')
      records.visits.push(id)
    }
    await expect(page.locator('.vw-counts')).toContainText('6 crossed rows')
    await film('save', {
      panel: '.vw-main .sh-grid',
      action: button('Finish and save counts'),
      matrix: '.vw-matrix',
    })
  } else {
    await page.goto(base + '/#/library')
    await expect(page.locator('.vw-saved-row')).toHaveCount(1)
    await page.locator('.vw-saved-row>summary').click()
    await expect(page.locator('.vw-counts')).toContainText('6 crossed rows')
    await film('reopened', { panel: '.vw-saved', action: button('Counts JSON'), matrix: '.vw-matrix' })
  }
  const pending = page.waitForEvent('download')
  await button('Counts JSON').click()
  const bytes = Buffer.concat(await (await (await pending).createReadStream()).toArray())
  records.counts_sha256 = createHash('sha256').update(bytes).digest('hex')
  writeFileSync(resolve(out, action === 'save' ? 'counts.json' : 'reopened.json'), bytes)
  if (action === 'save') {
    await button('Finish and save counts').click()
    await expect(page.locator('.vw-main')).toContainText('Saved on this computer')
  } else {
    await button('Explore these counts').click()
    await expect(page.getByRole('dialog').locator('.vp-matches')).toContainText('14 / 14')
    await page.getByRole('dialog').getByRole('button', { name: 'Check first looks' }).click()
    await expect(page.getByRole('dialog').locator('.lr-bar b')).toHaveText(['6 same · 6 crossed'])
  }
  await ctx.close()
  assert.deepEqual(issues, [])
  assert.equal(records.posts.length, action === 'save' ? 1 : 0)
  writeFileSync(resolve(out, action + '.json'), JSON.stringify(records, null, 2) + '\n')
} finally {
  await browser.close()
}

/** Prove the two synthetic surveys from their pictures, first replies and exact counts files. */
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { chromium, expect } from '@playwright/test'

const file = resolve(process.argv[2] ?? 'release/Sightline.html')
const out = resolve(process.argv[3] ?? '.local/visits-qa')
mkdirSync(out, { recursive: true })
const digest = (bytes) => createHash('sha256').update(bytes).digest('hex')
const record = JSON.parse(readFileSync('docs/visits.json', 'utf8'))
const scenes = ['demo', 'demo/rotation'].map((d) =>
  JSON.parse(readFileSync(d + '/scene.json', 'utf8').replace(/^\uFEFF/, '')),
)
const targets = scenes.map((s) =>
  record.inputs.images.original.map(
    ({ ms }) => s.labels.find((l) => l.start_ms <= ms && l.end_ms > ms).zone,
  ),
)
assert.deepEqual(targets[0], targets[1])
const channel =
  process.env.PLAYWRIGHT_CHANNEL ??
  (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined)
const browser = await chromium.launch({ channel })
try {
  const ctx = await browser.newContext({
    offline: true,
    acceptDownloads: true,
    viewport: { width: 1366, height: 860 },
  })
  const page = await ctx.newPage()
  await page.addInitScript(() => {
    const urls = new Map()
    const create = URL.createObjectURL.bind(URL)
    URL.createObjectURL = (data) => {
      const path = create(data)
      if (data.type === 'image/jpeg') urls.set(path, data)
      return path
    }
    window.hashInput = async (img) => {
      await img.decode()
      const bytes = await urls.get(img.currentSrc).arrayBuffer()
      return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)), (n) =>
        n.toString(16).padStart(2, '0'),
      ).join('')
    }
  })
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (e) => {
    if (e.type() === 'error') errors.push(e.text().slice(0, 200))
  })
  page.on('request', (r) => {
    if (/^https?:/.test(r.url())) errors.push(r.url())
  })
  page.setDefaultTimeout(10000)
  const b = (name) => page.getByRole('button', { name, exact: true })
  const link = (name) => page.getByRole('link', { name, exact: true })
  const download = async (name) => {
    const pending = page.waitForEvent('download')
    await b(name).click()
    const item = await pending
    assert.equal(await item.failure(), null)
    return readFileSync(await item.path())
  }
  const capture = async (name) => {
    await page.evaluate(async () => {
      await document.fonts.ready
      await Promise.all([...document.images].map((i) => i.decode()))
    })
    await page.screenshot({ path: resolve(out, name + '.png'), fullPage: true })
  }
  const proof = page.locator('.visit-proof')
  const side = page.locator('.visit-side')
  await page.goto(pathToFileURL(file).href + '#/photos/sample')
  await link('Follow a moved product').click()
  await expect(proof).toContainText('Photo 6 of 8')
  await expect(page.locator('.delta-intro')).toContainText('Right count, wrong photo')
  await expect(side.nth(1)).toContainText('Error')
  await expect(page.locator('.product-steps')).toContainText('−12.5 pp overall')
  await capture('moved-products')
  await b('Rotated Script photo 7').click()
  await expect(proof).toBeFocused()
  await expect(b('Script')).toHaveAttribute('aria-pressed', 'true')
  await expect(side.nth(1).locator('.picked')).toHaveText('A1')
  await expect(side.nth(1)).toContainText('Withheld')
  await b('Rotated Counted photo 6').click()
  await expect(b('Estimate')).toHaveAttribute('aria-pressed', 'true')
  await expect(side.nth(1).locator('.picked')).toHaveText('A1')
  await b('See the missed target · 7').click()
  await expect(proof).toContainText('Photo 7 of 8')
  await expect(side.nth(1).locator('.picked')).toHaveCount(0)
  await b('See the wrong call · 6').click()
  await b('Photo').click()
  await expect(proof.locator('.head-marker')).toHaveCount(0)
  await b('Estimate').click()
  const methods = page.locator('.visit-methods')
  await methods.locator('summary').click()
  const whole = JSON.parse(await download('Both methods, targets and query results'))
  assert.deepEqual(whole.record, record)
  assert.deepEqual(whole.targets, targets[0])
  for (const first of [2, 0]) {
    const local = first === 2
    const reports = record.reports.slice(first, first + 2)
    await b(local ? 'Gaze-LLE · local' : 'Astra · Codex').click()
    for (const [i, sideName] of ['Earlier', 'Later'].entries()) {
      const raw = await download(sideName + ' counts JSON')
      assert.equal(digest(raw), reports[i].counts_sha256)
      assert.deepEqual(JSON.parse(raw), reports[i].report)
    }
    for (let n = 0; n < 8; n++) {
      await b('Show photo ' + (n + 1)).click()
      for (const [i, mode] of ['original', 'rotated'].entries()) {
        const shot = side.nth(i)
        const src = record.inputs.images[mode][n]
        const zone = reports[i].choices[n]
        const target = targets[i][n]
        const text = (id) =>
          id === 'off'
            ? 'Outside'
            : id === 'unknown'
              ? 'Unknown'
              : id + ' · ' + scenes[i].layout.names[id]
        await expect(shot.locator('dd').nth(0)).toHaveText(text(zone))
        await expect(shot.locator('dd').nth(1)).toHaveText(
          target === 'unknown' ? 'Transition' : text(target),
        )
        const picked = await shot.locator('.picked').allTextContents()
        assert.deepEqual(picked, zone.length === 2 ? [zone] : [])
        assert.equal(
          await shot.locator('img').evaluate(async (img) => {
            await img.decode()
            return img.naturalWidth
          }),
          1280,
        )
        const hash = await shot.locator('img').evaluate((img) => window.hashInput(img))
        assert.equal(hash, src.image_sha256)
      }
    }
    await b('Show photo 6').click()
    if (!local) {
      await expect(side.first().locator('dd').nth(2)).toHaveText('Upper row')
      await expect(page.locator('.delta-intro')).toContainText('4 row assignments')
      await capture('astra-six-cells')
    }
    const change = JSON.parse(await download('Export comparison'))
    assert.match(change.basis, /fictional/)
    assert.equal(change.group_by, 'product')
    assert.equal(change.product_moves.length, 6)
    const rows = page.locator('.delta-chart button')
    for (const [i, m] of change.product_moves.entries()) {
      const zone = reports[0].report.zones[i]
      const dest = reports[1].report.zones.find((z) => z.name === zone.name)
      const earlier = reports[0].report.zones.find((z) => z.id === dest.id)
      assert.equal(m.product, zone.name)
      assert.equal(m.position_change, (earlier.count - zone.count) / 8)
      assert.equal(m.change_at_destination, (dest.count - earlier.count) / 8)
      assert.equal(m.product_change, (dest.count - zone.count) / 8)
      assert.equal(change.regions[i].change, m.product_change)
      if ((await rows.nth(i).getAttribute('aria-pressed')) !== 'true') await rows.nth(i).click()
      await expect(page.locator('.product-steps h3')).toContainText(zone.name)
      const counts = await page.locator('.product-stages strong').allTextContents()
      assert.deepEqual(
        counts,
        [zone.count, earlier.count, dest.count].map((k) => k + ' / 8'),
      )
      const trails = page.locator('.visit-trail>div')
      for (const [j, id] of [zone.id, dest.id].entries()) {
        const calls = reports[j].choices.filter((k) => k === id).length
        const correct = targets[j].filter((k) => k === id).length
        assert.equal(await trails.nth(j).locator('button').count(), calls + correct)
      }
    }
    await rows.nth(1).click()
    await b('By position').click()
    await expect(page.locator('.product-steps')).toHaveCount(0)
    assert.equal('product_moves' in JSON.parse(await download('Export comparison')), false)
    await b('By product').click()
    for (const width of [
      320, 360, 390, 480, 481, 610, 690, 691, 720, 799, 800, 801, 900, 961, 1024, 1366,
    ]) {
      await page.setViewportSize({ width, height: 860 })
      assert.equal(
        await page.evaluate(() => document.documentElement.scrollWidth),
        width,
        'Overflow ' + width,
      )
      if (width === 390) await capture(local ? 'mobile' : 'mobile-astra')
    }
  }
  await link('Open two-row result').click()
  await expect(page).toHaveURL(/sample\?photo=6$/)
  await expect(page.locator('.replay-totals')).toContainText('5 correct')
  await link('Follow a moved product').click()
  await link('Watch the shelf swap').click()
  await link('Compare the photos').click()
  await b('My surveys').click()
  await expect(b('Find saved surveys')).toHaveCount(0)
  await b('Moved products').click()
  await expect(proof).toBeVisible()
  assert.deepEqual(errors, [])
  console.log(
    'Reconciled 16 synthetic pictures, 32 choices, 4 exact exports and 12 product changes. No network.',
  )
} finally {
  await browser.close()
}

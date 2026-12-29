/** Test the shipped application with the real local estimator and disposable SQLite library. */
import { chromium, expect } from '@playwright/test'
import { existsSync, readFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import assert from 'node:assert/strict'

const [action, port] = process.argv.slice(2)
assert.ok(['save', 'reopen'].includes(action) && /^\d+$/.test(port))
const base = 'http://127.0.0.1:' + port
const out = resolve('.local/library-proof')
assert.match(process.env.SIGHTLINE_HOME ?? '', /[\\/]library-proof[\\/]shelf [^/\\]+$/)
assert.ok(!process.env.OPENAI_API_KEY)
const channel =
  process.env.PLAYWRIGHT_CHANNEL ??
  (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined)
const browser = await chromium.launch({ channel })
const ctx = await browser.newContext({
  viewport: { width: 1280, height: 920 },
  deviceScaleFactor: 1.5,
  reducedMotion: 'reduce',
  acceptDownloads: true,
})
const page = await ctx.newPage()
const path = resolve(out, 'report.json')
const records = resolve(out, 'shots.json')
const shots = action === 'save' ? {} : JSON.parse(readFileSync(records, 'utf8'))
const title = 'Chilled drinks · 8 synthetic photos'
const issues = []
const captured = []
await page.route('**/*', async (r) => {
  const req = r.request()
  if (new URL(req.url()).origin !== base) {
    issues.push('Unexpected network request')
    return r.abort()
  }
  if (req.method() === 'POST' && req.url().endsWith('/api/photos/predict')) {
    const payload = req.postDataJSON()
    if (payload.method !== 'gaze' || payload.consent !== false) {
      issues.push('Only local inference is allowed')
      return r.abort()
    }
    captured.push(payload.layout)
  }
  return r.continue()
})
page.on('pageerror', (e) => issues.push(e.message))
const button = (name) => page.getByRole('button', { name, exact: true })
const photos = '/api/photos/reports'
const list = async () => (await ctx.request.get(base + photos)).json()
const snap = async (name, regions = {}) => {
  await page.mouse.move(2, 2)
  await page.evaluate(async () => {
    await document.fonts.ready
    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => r(true))))
  })
  const bounds = {}
  for (const [key, item] of Object.entries(regions)) {
    const rect = await item.boundingBox()
    assert.ok(rect)
    bounds[key] = Object.fromEntries(Object.entries(rect).map(([k, v]) => [k, Math.round(v)]))
  }
  const filename = name + '.png'
  const image = await page.screenshot({ path: resolve(out, filename), animations: 'disabled' })
  shots[name] = {
    filename,
    regions: bounds,
    width: image.readUInt32BE(16) / 1.5,
    height: image.readUInt32BE(20) / 1.5,
  }
  console.log(name, JSON.stringify(bounds))
}
const exportCounts = async () => {
  const next = page.waitForEvent('download')
  await button('Counts JSON').click()
  const stream = await (await next).createReadStream()
  return JSON.parse(Buffer.concat(await stream.toArray()).toString('utf8'))
}
async function save() {
  const { layout } = JSON.parse(readFileSync('demo/scene.json'))
  const { cases } = JSON.parse(readFileSync('demo/stills/demo.json'))
  assert.equal(cases.length, 8)
  const files = cases.map((x) => resolve('demo/stills/demo-' + String(x.ms).padStart(5, '0') + '.jpg'))
  const catalog = await (await ctx.request.get(base + '/api/catalog')).json()
  assert.ok(catalog.gaze && !catalog.astra, 'Install the local estimator first. API access must be off.')
  assert.deepEqual(await list(), [])
  await page.goto(base + '/#/photos')
  await button('New photo survey').click()
  await page.getByLabel('Choose photos').setInputFiles(files)
  await page.getByRole('checkbox', { name: /permission to use/ }).check()
  await snap('chosen', { action: button('Set up survey'), panel: page.locator('dialog') })
  await button('Set up survey').click()
  await button('Use QR cards').click()
  const modal = page.getByRole('dialog', { name: 'Place the grid with QR cards' })
  await modal.getByLabel('Choose setup photo').setInputFiles(resolve('demo/registration/setup.png'))
  await expect(button('Apply four corners')).toBeEnabled({ timeout: 18000 })
  await expect(modal).toContainText('4 / 4 read')
  await snap('checked', { panel: modal, action: button('Apply four corners') })
  await button('Apply four corners').click()
  for (const [id, label] of Object.entries(layout.names))
    await page.getByPlaceholder('Zone ' + id).fill(label)
  await button('Mark shopper').click()
  await expect(page.getByRole('combobox', { name: 'Estimator', exact: true })).toHaveValue('gaze')
  const calls = []
  for (let i = 0; i < cases.length; i++) {
    if (i) await button('Next unanalysed').click()
    const current = page.getByLabel('Current photo', { exact: true })
    await expect(current).toHaveValue(String(i))
    const editor = page.locator('.editor-frame.head')
    if (i === 0 && catalog.detector) {
      const field = page.getByRole('checkbox', { name: /checked this shelf/ })
      const topLeft = button('Head box top left')
      const original = await topLeft.getAttribute('style')
      await field.check()
      await button('Suggest head locally').click()
      await expect(page.getByAltText('Inside the suggested head box')).toBeVisible({ timeout: 30000 })
      await expect(field).not.toBeChecked()
      await expect(button('Run locally')).toBeDisabled()
      await expect(topLeft).not.toHaveAttribute('style', original)
      await snap('suggested', { panel: page.locator('dialog'), photo: editor })
      await button('Undo suggestion').click()
      await expect(topLeft).toHaveAttribute('style', original)
      await expect(page.getByAltText('Inside the default head box')).toBeVisible()
      console.log('Detector suggestion and exact undo verified before manual placement.')
    }
    await editor.scrollIntoViewIfNeeded()
    const box = await editor.boundingBox()
    const reference = cases[i].head
    for (const [edge, offset] of [
      ['top left', 0],
      ['bottom right', 2],
    ]) {
      const corner = button('Head box ' + edge)
      const handle = await corner.boundingBox()
      await page.mouse.move(handle.x + handle.width / 2, handle.y + handle.height / 2)
      await page.mouse.down()
      await page.mouse.move(
        box.x + box.width * reference[offset],
        box.y + box.height * reference[offset + 1],
        { steps: 4 },
      )
      await page.mouse.up()
    }
    await page.getByRole('checkbox', { name: /checked this shelf/ }).check()
    if (i === 1)
      await snap('marked', {
        panel: page.locator('dialog'),
        photo: editor,
        action: button('Run locally'),
      })
    const pending = page.waitForResponse((r) => r.url() === base + '/api/photos/predict', {
      timeout: 60000,
    })
    await button('Run locally').click()
    const raw = await pending
    assert.equal(raw.status(), 200)
    const { zone, elapsed_ms, model } = await raw.json()
    assert.equal(model, 'Gaze-LLE')
    assert.equal(captured.length, i + 1)
    const { corners, head } = captured[i]
    assert.ok(corners.flat().every((x, j) => Math.abs(x - layout.corners.flat()[j]) < 0.005))
    assert.ok(
      head.every((x, j) => Math.abs(x - reference[j]) < 0.005),
      'Check head handles',
    )
    await expect(page.locator('.photo-outcome')).toBeVisible()
    calls.push({ photo: i + 1, zone, elapsed_ms })
    if (i === 1)
      await snap('inference', {
        result: page.locator('.photo-outcome'),
        action: button('Next unanalysed'),
      })
    console.log('Photo', i + 1, zone, elapsed_ms + 'ms')
  }
  await page.setViewportSize({ width: 1280, height: 1100 })
  await button('Review counts').click()
  await page.getByLabel('Survey name').fill(title)
  await snap('save', { panel: page.locator('dialog'), action: button('Save survey') })
  await button('Save survey').click()
  await expect(page.getByText(/^Saved to Library\./)).toBeVisible()
  const saved = await list()
  assert.equal(saved.length, 1)
  const report = await exportCounts()
  assert.deepEqual(report, saved[0].report)
  assert.equal(report.photos, calls.length)
  assert.equal(report.off, calls.filter((x) => x.zone === 'off').length)
  assert.equal(report.unknown, calls.filter((x) => x.zone === 'unknown').length)
  assert.equal(report.on_shelf, calls.length - report.off - report.unknown)
  for (const z of report.zones) assert.equal(z.count, calls.filter((x) => x.zone === z.id).length)
  assert.doesNotMatch(
    JSON.stringify(report),
    /token|filename|\.jpg|digest|image|head|corners|trajectory|gaze_point/i,
  )
  writeFileSync(path, JSON.stringify({ title, report }, null, 2) + '\n')
  writeFileSync(resolve(out, 'synthetic-calls.json'), JSON.stringify(calls, null, 2) + '\n')
  await snap('confirmed', { panel: page.locator('dialog') })
}
async function reopen() {
  const saved = JSON.parse(readFileSync(path, 'utf8'))
  assert.equal(saved.title, title)
  const reports = await list()
  assert.equal(reports.length, 1)
  assert.equal(reports[0].title, title)
  assert.deepEqual(reports[0].report, saved.report)
  await page.goto(base + '/#/library')
  const link = page.getByText(title, { exact: true })
  await expect(link).toBeVisible()
  await page.evaluate(() => Promise.all(Array.from(document.images).map((x) => x.decode())))
  await snap('library', { action: link, gallery: page.locator('.study-list') })
  await link.click()
  await expect(page.getByRole('dialog', { name: title })).toBeVisible()
  assert.deepEqual(await exportCounts(), saved.report)
  await snap('reopened', { panel: page.locator('dialog'), action: button('Counts JSON') })
  assert.deepEqual(captured, [])
  console.log('Reopened an identical saved report in a fresh server and browser. No new calls.')
}
page.setDefaultTimeout(12000)
try {
  await (action === 'save' ? save() : reopen())
  assert.deepEqual(issues, [])
  writeFileSync(records, JSON.stringify(shots, null, 2) + '\n')
} catch (e) {
  await page.screenshot({ path: resolve(out, 'error.png') }).catch(() => {})
  throw e
} finally {
  await ctx.close()
  await browser.close()
}

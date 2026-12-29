/** Run only through python -m scripts.batch_story against the disposable local app. */
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { existsSync, readFileSync, statSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { chromium, expect } from '@playwright/test'
import { unzipSync } from 'fflate'

const [action, port, out, scratch, source] = process.argv.slice(2)
assert.ok(['prepare', 'replay', 'reopen'].includes(action) && /^\d+$/.test(port))
assert.equal(process.env.SIGHTLINE_HOME, resolve(scratch, 'home'))
assert.match(scratch, /[\\/]batch-proof[\\/]work-[^/\\]+$/)
assert.ok(!process.env.OPENAI_API_KEY)
const base = 'http://127.0.0.1:' + port
const grouped = process.env.SIGHTLINE_REVIEW_MODE === 'group'
const queuedCall = (i) => (grouped ? 8 + i : 2 * i + 1)
const photos = '/api/photos/'
const sha = (bytes) => createHash('sha256').update(bytes).digest('hex')
const read = (name) => JSON.parse(readFileSync(name, 'utf8'))
const save = (name, obj) => writeFileSync(resolve(out, name), JSON.stringify(obj, null, 2) + '\n')
const channel =
  process.env.PLAYWRIGHT_CHANNEL ??
  (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined)
const browser = await chromium.launch({ channel })
const scale = 1.5
const ctx = await browser.newContext({
  viewport: { width: 1280, height: 1120 },
  deviceScaleFactor: scale,
  reducedMotion: 'reduce',
  acceptDownloads: true,
  serviceWorkers: 'block',
})
const page = await ctx.newPage()
const button = (name) => page.getByRole('button', { name, exact: true })
const issues = []
const calls = []
const records = { action, browser: browser.version(), photos: [], posts: [], shots: {}, issues }
const names = { A1: 'Upper row', B1: 'Lower row' }
const title = 'Chilled drinks · Eight imported photos'
const model = 'Manual import (unverified)'
const snap = async (name, target = page) => {
  await page.mouse.move(1, 1)
  await target.screenshot({
    path: resolve(out, name + '.png'),
    scale: 'css',
    animations: 'disabled',
  })
}
// The film uses the actual verified session. Measure each dialog and its
// action here so that a layout change cannot silently move the pointer.
async function film(name, action) {
  await page.mouse.move(1, 1)
  await page.evaluate(async () => {
    await document.fonts.ready
    await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
  })
  const regions = {}
  for (const [key, item] of Object.entries({ panel: page.getByRole('dialog'), action })) {
    const rect = await item.boundingBox()
    assert.ok(rect)
    regions[key] = Object.fromEntries(Object.entries(rect).map(([k, v]) => [k, Math.round(v)]))
  }
  const filename = name + '.png'
  const image = await page.screenshot({ path: resolve(out, filename), animations: 'disabled' })
  records.shots[name] = {
    filename,
    regions,
    width: image.readUInt32BE(16) / scale,
    height: image.readUInt32BE(20) / scale,
  }
}
const download = async (name) => {
  const wait = page.waitForEvent('download')
  await button(name).click()
  const file = await wait
  return Buffer.concat(await (await file.createReadStream()).toArray())
}
const get = async (path) => {
  const response = await ctx.request.get(base + path, { maxRedirects: 0 })
  assert.equal(response.status(), 200)
  return response.json()
}
const list = () => get(photos + 'reports')
page.setDefaultTimeout(18000)
page.on('pageerror', (e) => issues.push(e.message))
await ctx.routeWebSocket('**/*', async (socket) => {
  issues.push('Unexpected WebSocket request')
  await socket.close()
})
await ctx.route('**/*', async (route) => {
  const req = route.request()
  const url = new URL(req.url())
  const path = url.pathname
  if (url.origin !== base || !['GET', 'POST'].includes(req.method())) {
    issues.push('Unexpected network request')
    return route.abort()
  }
  if (req.method() === 'POST') {
    const endpoint = path.slice(photos.length)
    const allowed = action === 'reopen' ? [] : ['suggest-head', 'guide']
    if (action === 'replay') allowed.push('predict', 'reports')
    const body = req.postDataJSON()
    if (
      !path.startsWith(photos) ||
      !allowed.includes(endpoint) ||
      (endpoint === 'predict' && (body.method !== 'manual' || body.consent !== false))
    ) {
      issues.push('Disallowed write or inference')
      return route.abort()
    }
    records.posts.push(endpoint)
    calls.push({ endpoint, body, req })
  }
  return route.continue()
})
async function result(n, endpoint) {
  const call = calls[n]
  assert.equal(call.endpoint, endpoint)
  const response = await call.req.response()
  assert.equal(response.status(), endpoint === 'reports' ? 201 : 200)
  return { body: call.body, data: await response.json() }
}
function iou([x, y, r, b], [u, v, s, t]) {
  const a = Math.max(0, Math.min(r, s) - Math.max(x, u)) * Math.max(0, Math.min(b, t) - Math.max(y, v))
  return a / ((r - x) * (b - y) + (s - u) * (t - v) - a)
}
// Re-encode the original fixture independently in this browser, at its native 1280 by 720 size.
async function normal(raw) {
  return page.evaluate(async (encoded) => {
    const image = await createImageBitmap(
      new Blob([Uint8Array.from(atob(encoded), (c) => c.charCodeAt(0))], { type: 'image/jpeg' }),
    )
    const canvas = document.createElement('canvas')
    canvas.width = image.width
    canvas.height = image.height
    const context = canvas.getContext('2d', { alpha: false })
    context.drawImage(image, 0, 0)
    image.close()
    return canvas.toDataURL('image/jpeg', 0.94).split(',')[1]
  }, raw.toString('base64'))
}
async function overview() {
  const preview = await ctx.newPage()
  await preview.setViewportSize({ width: 1376, height: 1340 })
  const panels = records.photos.map(({ id, ms, overlap }) => {
    const img = (type) => {
      const data = readFileSync(resolve(out, id + '-' + type + '.png')).toString('base64')
      return `<img src="data:image/png;base64,${data}">`
    }
    return `<article>${img('photo')}<aside>
      <b>${id}</b><span>${(ms / 1000).toFixed(2)} s</span>
      ${img('crop')}<span>Head IoU</span><strong>${overlap.toFixed(3)}</strong>
    </aside></article>`
  })
  await preview.setContent(`<!doctype html><style>
    body{margin:0;padding:24px;background:#f3f6fc;color:#0b2246;font:14px Arial}
    header{display:flex;justify-content:space-between;align-items:baseline;margin:0 0 18px}
    h1{font-size:21px;margin:0}
    main{display:grid;grid-template-columns:1fr 1fr;gap:16px}
    article{display:flex;align-items:center;overflow:hidden;border-radius:8px;background:white}
    aside{flex:1;text-align:center}
    aside img{margin:18px auto}
    img,b,strong,span{display:block}
    b{font:700 18px monospace}
    strong{font-size:21px}
    span{margin:4px 0;color:#465b77}
  </style><header><h1>Local head suggestions · Eight synthetic photos</h1>
    <span>Unchanged boxes · Intersection over union with projected head mesh</span>
  </header><main>${panels.join('')}</main>`)
  await preview.evaluate(() => Promise.all([...document.images].map((img) => img.decode())))
  await preview.screenshot({ path: resolve(out, 'overview.png'), fullPage: true, scale: 'css' })
  await preview.close()
}

async function confirmGroup() {
  await button('Review heads locally · 8').click()
  const review = page.getByRole('dialog', { name: 'Review heads locally' })
  await expect(review).toContainText('8 of 8 scanned', { timeout: 90000 })
  await expect(button('Queue 0 guides')).toBeDisabled()
  const cards = review.locator('.head-approve')
  await expect(cards).toHaveCount(8)
  await expect(review.locator('[aria-pressed="true"]')).toHaveCount(0)
  await review.evaluate(async (d) => Promise.all([...d.querySelectorAll('img')].map((i) => i.decode())))
  for (let i = 1; i <= 8; i++) {
    const card = button('Confirm shelf and head in photo ' + i)
    await expect(card).toHaveAttribute('aria-pressed', 'false')
    await card.click()
    await expect(card).toHaveAttribute('aria-pressed', 'true')
    if (i === 3) await snap('heads')
  }
  assert.equal(calls.length, 8)
  const approve = button('Queue 8 guides')
  await expect(approve).toBeEnabled()
  await film('marked', approve)
  await approve.click()
  await expect(page.getByText('8 photos ready for review')).toBeVisible({ timeout: 60000 })
}

async function queue() {
  const { cases } = read('demo/stills/demo.json')
  const reference = read('demo/scene.json').layout.corners.flat()
  assert.equal(cases.length, 8)
  const files = cases.map(({ ms }) =>
    resolve('demo/stills/demo-' + String(ms).padStart(5, '0') + '.jpg'),
  )
  const { detector, device, astra } = await get('/api/catalog')
  assert.deepEqual({ detector, device, astra }, { detector: true, device: 'intel-gpu', astra: false })
  records.catalog = { detector, device, astra }
  assert.deepEqual(await list(), [])
  await page.goto(base + '/#/photos')
  await button('New photo survey').click()
  await page.getByLabel('Choose photos').setInputFiles(files)
  await page.getByRole('checkbox', { name: /permission to use/ }).check()
  await button('Set up survey').click()
  await button('Use QR cards').click()
  const modal = page.getByRole('dialog', { name: 'Place the grid with QR cards' })
  await modal.getByLabel('Choose setup photo').setInputFiles(resolve('demo/registration/setup.png'))
  await expect(button('Apply four corners')).toBeEnabled()
  await expect(modal).toContainText('4 / 4 read')
  await snap('qr')
  await button('Apply four corners').click()
  for (const [name, n] of [
    ['Rows', '2'],
    ['Columns', '1'],
  ])
    await page.getByRole('combobox', { name, exact: true }).selectOption(n)
  for (const [zone, name] of Object.entries(names))
    await page.getByPlaceholder('Zone ' + zone).fill(name)
  await snap('grid')
  await button('Mark shopper').click()
  const method = page.getByRole('combobox', { name: 'Estimator', exact: true })
  await method.selectOption('manual')
  await page.evaluate(() => {
    window.sightlineClicks = 0
    document.addEventListener(
      'click',
      (e) => {
        if (e.isTrusted && e.target.closest('button,input[type=checkbox]')) window.sightlineClicks++
      },
      true,
    )
  })
  if (grouped) await confirmGroup()
  const checked = page.getByRole('checkbox', { name: /checked this shelf/ })
  const add = button('Add to batch')
  for (const [i, fixture] of cases.entries()) {
    const id = 'p' + String(i + 1).padStart(3, '0')
    const raw = readFileSync(files[i])
    assert.equal(sha(raw), fixture.jpeg_sha256)
    assert.ok(!i || cases[i - 1].ms < fixture.ms)
    if (!grouped) {
      await expect(page.getByLabel('Current photo', { exact: true })).toHaveValue(String(i))
      await expect(method).toHaveValue('manual')
      const wait = page.waitForResponse(base + photos + 'suggest-head', { timeout: 60000 })
      await button('Suggest head locally').click()
      await wait
    }
    const normalized = await normal(raw)
    const { body, data } = await result(grouped ? i : 2 * i, 'suggest-head')
    assert.equal(data.status, 'suggested')
    assert.ok(normalized === body.image && body.permission)
    const { corners } = body.layout
    const layout = { corners, head: data.head, rows: 2, cols: 1, names }
    assert.deepEqual({ ...body.layout, head: data.head }, layout)
    assert.ok(corners.flat().every((x, j) => Math.abs(x - reference[j]) < 0.005))
    if (i) assert.deepEqual(corners, records.photos[0].layout.corners)
    const overlap = iou(data.head, fixture.head)
    assert.ok(overlap > 0.5, id + ' detector missed the synthetic head')
    if (!grouped) {
      await expect(page.getByAltText('Inside the suggested head box')).toBeVisible()
      await expect(checked).not.toBeChecked()
      await expect(add).toBeDisabled()
      await checked.check()
      await snap(id + '-photo', page.locator('.editor-frame.head'))
      await snap(id + '-crop', page.locator('.photo-box-check > div'))
      if (!i) await film('marked', add)
      const pending = page.waitForResponse(base + photos + 'guide')
      await add.click()
      await pending
    }
    const queued = await result(queuedCall(i), 'guide')
    assert.ok(queued.body.image === normalized && queued.body.permission)
    assert.deepEqual(queued.body.layout, layout)
    const { guide, prompt } = queued.data
    const check = prompt.match(/Set "check" to "([a-f0-9]{16})"/)?.[1]
    assert.ok(check && check !== fixture.check && !records.photos.some((row) => row.check === check))
    const jpeg = Buffer.from(normalized, 'base64')
    writeFileSync(resolve(scratch, id + '.jpg'), jpeg)
    records.photos.push({
      id,
      ms: fixture.ms,
      layout,
      overlap,
      check,
      jpeg_sha256: sha(raw),
      normalized_sha256: sha(jpeg),
      guide_sha256: sha(Buffer.from(guide, 'base64')),
      prompt_sha256: sha(prompt),
    })
    console.log(id, 'IoU', overlap.toFixed(4), check)
  }
  if (!grouped) await button('Open batch · 8').click()
  records.reviewClicks = await page.evaluate(() => window.sightlineClicks)
  assert.equal(records.reviewClicks, grouped ? 10 : 25)
  console.log('Review actions', records.reviewClicks)
  await expect(page.getByText('8 photos ready for review')).toBeVisible()
  await expect(page.getByLabel('Download group')).toHaveCount(0)
  const bytes = await download('Download guides ZIP')
  writeFileSync(resolve(out, 'guides.zip'), bytes)
  const entries = unzipSync(bytes)
  assert.deepEqual(
    Object.keys(entries).sort(),
    ['README.txt', ...records.photos.flatMap(({ id }) => [id + '/guide.png', id + '/task.txt'])].sort(),
  )
  assert.equal(calls.length, 24)
  for (const [i, row] of records.photos.entries()) {
    const queued = await result(queuedCall(i), 'guide')
    const exported = await result(16 + i, 'guide')
    assert.ok(queued.body.image === exported.body.image && exported.body.permission)
    assert.deepEqual(exported.body.layout, row.layout)
    assert.ok(queued.data.guide === exported.data.guide && queued.data.prompt === exported.data.prompt)
    assert.equal(sha(entries[row.id + '/guide.png']), row.guide_sha256)
    assert.equal(sha(entries[row.id + '/task.txt']), row.prompt_sha256)
  }
  await snap('downloaded')
  assert.deepEqual(await list(), [])
  assert.deepEqual(issues, [])
  records.zip_sha256 = sha(bytes)
  return entries
}

// A frozen review stores the original UTF-8 text verbatim. Never re-serialize
// JSON before giving it to the UI, which must be able to reject duplicate keys.
function replies(entries) {
  const frozen = statSync(source).isFile()
  const prepared = read(frozen ? source : resolve(source, 'manifest.json'))
  const rows = frozen ? prepared.cases : prepared.browser.photos
  assert.equal(rows.length, 8)
  if (!frozen) {
    assert.equal(prepared.browser.action, 'prepare')
    assert.equal(sha(readFileSync(resolve(source, 'guides.zip'))), prepared.zip_sha256)
    assert.equal(records.zip_sha256, prepared.zip_sha256)
    assert.deepEqual(rows, records.photos)
  }
  const hashes = {}
  for (const [i, { id }] of records.photos.entries()) {
    const row = rows[i]
    assert.equal(row.id, id)
    for (const [key, expected] of [
      ['guide.png', row.guide_sha256],
      ['task.txt', row.prompt_sha256],
    ]) {
      const path = id + '/' + key
      hashes[path] = sha(entries[path])
      assert.equal(hashes[path], expected)
      if (!frozen) assert.equal(sha(readFileSync(resolve(source, path))), expected)
    }
  }
  // This fixed list is already sorted by relative path, the same order Python checks.
  assert.equal(sha(JSON.stringify(hashes)), prepared.inputs_sha256)
  records.inputs_sha256 = prepared.inputs_sha256
  const decoder = new TextDecoder('utf-8', { fatal: true })
  return records.photos
    .map(({ id, check, layout }, i) => {
      const buffer = frozen
        ? Buffer.from(rows[i].answer_raw, 'utf8')
        : readFileSync(resolve(source, id, 'answer.json'))
      const text = decoder.decode(buffer)
      const reply = JSON.parse(text)
      assert.deepEqual(Object.keys(reply).sort(), ['check', 'choice'])
      assert.equal(reply.check, check)
      assert.match(reply.choice, /^(?:[AB]1\.(?:eyes|head)|off|unknown\.(?:lost|blocked|unclear))$/)
      return { id, i, layout, buffer, text, choice: reply.choice, zone: reply.choice.split('.')[0] }
    })
    .reverse()
}

async function verifyTotals(expected) {
  const panel = page.getByRole('dialog')
  await expect(panel).toContainText(model)
  await expect(panel).toContainText('Imported answers have no verified provider.')
  await expect(panel.locator('img')).toHaveCount(0)
  const stats = panel.locator('.totals-breakout strong')
  await expect(stats).toHaveText([expected.on_shelf, expected.off, expected.unknown].map(String))
  const bytes = await download('Counts JSON')
  assert.deepEqual(JSON.parse(bytes.toString('utf8')), expected)
  return bytes
}

async function replay(entries) {
  const order = replies(entries)
  records.title = title
  records.submitted = order.map(({ id, buffer }) => ({ id, answer_sha256: sha(buffer) }))
  // Same file name for every reply, in reverse order. Neither file name nor
  // position can identify the photo. The application must use each check.
  await page.getByLabel('Open replies').setInputFiles(
    order.map(({ buffer }) => ({
      name: 'answer.json',
      mimeType: 'application/json',
      buffer,
    })),
  )
  await expect(page.getByText('8 of 8 matched')).toBeVisible()
  await expect(page.getByText('Unverified source', { exact: true })).toBeVisible()
  const matches = page.getByRole('list', { name: 'Matched replies' }).locator('li')
  await expect(matches.locator('span')).toHaveText(order.map((x) => x.id))
  await expect(matches.locator('code')).toHaveText(order.map((x) => x.choice))
  assert.equal(calls.length, 24)
  await film('matched', button('Import 8 answers'))
  await button('Import 8 answers').click()
  await expect(page.getByLabel('Survey name')).toBeVisible()
  assert.equal(calls.length, 32)
  const tokens = []
  for (const [n, { i, layout, text, zone }] of order.entries()) {
    const { body, data } = await result(24 + n, 'predict')
    assert.ok(body.permission && body.image === calls[queuedCall(i)].body.image)
    assert.deepEqual(body.layout, layout)
    // File import removes a final line ending and flattens JSON indentation for the textarea.
    assert.ok(body.answer === text.replace(/\r?\n$/, '').replace(/\r\n?|\n/g, ' '))
    assert.equal(data.method, 'manual')
    assert.equal(data.model, model)
    assert.equal(data.version, 'photo-grid-v1')
    assert.equal(data.zone, zone)
    assert.deepEqual([data.cost_usd, data.score, data.point], [null, null, null])
    tokens[i] = data.token
  }
  assert.equal(new Set(tokens).size, 8)
  assert.deepEqual(await list(), [])
  const count = (key) => order.filter((x) => x.zone === key).length
  const selection = { selected: 8, pending: 0, duplicate: 0, different_size: 0, unreadable: 0 }
  const expected = {
    method: 'manual',
    model,
    version: 'photo-grid-v1',
    rows: 2,
    cols: 1,
    photos: 8,
    on_shelf: count('A1') + count('B1'),
    off: count('off'),
    unknown: count('unknown'),
    zones: Object.entries(names).map(([id, name]) => ({ id, name, count: count(id) })),
    selection,
  }
  await verifyTotals(expected)
  await page.getByLabel('Survey name').fill(title)
  await film('review', button('Save survey'))
  await button('Save survey').click()
  await expect(page.getByText(/^Saved to Library\./)).toBeVisible()
  assert.equal(calls.length, 33)
  const { body, data } = await result(32, 'reports')
  assert.deepEqual(body.tokens, tokens)
  assert.deepEqual(body.selection, selection)
  assert.equal(data.title, title)
  assert.deepEqual(data.report, expected)
  assert.deepEqual(await list(), [data])
  const bytes = await verifyTotals(expected)
  writeFileSync(resolve(out, 'counts.json'), bytes)
  records.counts_sha256 = sha(bytes)
  await snap('saved')
}

async function reopen() {
  const saved = await list()
  assert.equal(saved.length, 1)
  assert.equal(saved[0].title, title)
  const raw = readFileSync(resolve(out, 'counts.json'))
  assert.deepEqual(saved[0].report, JSON.parse(raw.toString('utf8')))
  await page.goto(base + '/#/library')
  await page.getByText(title, { exact: true }).click()
  await expect(page.getByRole('dialog', { name: title })).toBeVisible()
  const bytes = await verifyTotals(saved[0].report)
  assert.ok(raw.equals(bytes))
  records.counts_sha256 = sha(bytes)
  await film('reopened', button('Counts JSON'))
  assert.deepEqual(calls, [])
}

try {
  if (action === 'reopen') await reopen()
  else {
    const entries = await queue()
    if (!grouped) await overview()
    if (action === 'replay') await replay(entries)
  }
  assert.deepEqual(issues, [])
  save(action + '.json', records)
} catch (e) {
  await snap('error').catch(() => {})
  throw e
} finally {
  await ctx.close()
  await browser.close()
}

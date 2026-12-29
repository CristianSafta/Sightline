/** Exercise a pair of dated surveys in a disposable local library. */
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { existsSync, readFileSync, writeFileSync, realpathSync } from 'node:fs'
import { basename, dirname, resolve } from 'node:path'
import { chromium, expect } from '@playwright/test'
import { unzipSync, strFromU8 } from 'fflate'

const [action, port, root] = process.argv.slice(2)
assert.ok(['prepare', 'run', 'reopen'].includes(action))
assert.ok(process.env.SIGHTLINE_HOME && !process.env.OPENAI_API_KEY)
assert.match(port, /^[1-9]\d{0,4}$/)
assert.equal(dirname(realpathSync(root)), realpathSync('.local/visits'))
assert.match(basename(root), /^trial-[\w-]+$/)
const origin = 'http://127.0.0.1:' + port
const prefix = '/api/photos/'
const path = (name) => resolve(root, name)
const read = (name) => JSON.parse(readFileSync(path(name)))
const save = (name, data) => writeFileSync(path(name), JSON.stringify(data, null, 2) + '\n')
const digest = (data) => createHash('sha256').update(data).digest('hex')
const visits = read('plan.json')
const channel =
  process.env.PLAYWRIGHT_CHANNEL ??
  (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined)
const browser = await chromium.launch({ channel })
const ctx = await browser.newContext({ viewport: { width: 1392, height: 990 }, reducedMotion: 'reduce' })
const page = await ctx.newPage()
const b = (name) => page.getByRole('button', { name, exact: true })
const input = (name) => page.getByLabel(name)
const duration = 120000
const calls = [],
  errors = [],
  reports = []
page.setDefaultTimeout(30000)
page.on('pageerror', (e) => errors.push(e.message))
await ctx.route('**/*', (route) => {
  const req = route.request(),
    url = new URL(req.url()),
    endpoint = url.pathname.slice(prefix.length)
  const allowed = {
    prepare: ['guide', 'suggest-head'],
    run: ['suggest-head', 'guide', 'predict', 'reports'],
    reopen: ['history'],
  }[action]
  if (url.origin === origin && req.method() === 'GET') return route.continue()
  if (
    url.origin === origin &&
    req.method() === 'POST' &&
    url.pathname.startsWith(prefix) &&
    allowed.includes(endpoint)
  ) {
    const body = req.postDataJSON()
    if (endpoint !== 'predict' || (body.consent === false && ['manual', 'gaze'].includes(body.method))) {
      calls.push({ req, body, endpoint })
      return route.continue()
    }
  }
  errors.push('Unexpected request to ' + url.pathname)
  return route.abort()
})
async function checked(call, endpoint) {
  assert.equal(call.endpoint, endpoint)
  const response = await call.req.response()
  assert.equal(response.status(), endpoint === 'reports' ? 201 : 200)
  return response.json()
}
async function download(name) {
  const waiting = page.waitForEvent('download', { timeout: duration })
  await b(name).click()
  return Buffer.concat(await (await (await waiting).createReadStream()).toArray())
}
async function setup(visit, method, from) {
  await page.goto(origin + '/#/photos')
  await b('New photo survey').click()
  assert.equal(visit.files.length, 8)
  const photos = visit.files.map((f) => {
    assert.match(f, /^(original|rotated)-\d{5}\.jpg$/)
    return path(f)
  })
  await input('Choose photos').setInputFiles(photos)
  await page.getByRole('checkbox', { name: /permission to use/ }).check()
  await b('Set up survey').click()
  if (from) {
    await page.getByText('Reuse a survey grid').click()
    await input('Grid saved survey').selectOption(from)
    await expect(page.getByText('Loaded Demo drinks · Original')).toBeVisible()
    await input('Layout name').fill(visit.display)
  } else {
    await b('Use QR cards').click()
    await input('Choose setup photo').setInputFiles(resolve('demo/registration/setup.png'))
    await expect(b('Apply four corners')).toBeEnabled()
    await b('Apply four corners').click()
  }
  for (const [id, name] of Object.entries(visit.names))
    await page.getByPlaceholder('Zone ' + id).fill(name)
  await b('Mark shopper').click()
  const estimator = page.getByRole('combobox', { name: 'Estimator', exact: true })
  if (!from) await estimator.selectOption(method)
  await expect(estimator).toHaveValue(method)
  await b('Review heads locally · 8').click()
  await expect(page.getByText('Scan complete')).toBeVisible({ timeout: duration })
  const cards = page.locator('.head-approve')
  await expect(cards).toHaveCount(8)
  await expect(page.locator('.head-approve[aria-pressed="true"]')).toHaveCount(0)
  await page.getByRole('dialog').screenshot({ path: path(visit.id + '-' + method + '-heads.png') })
  for (let i = 1; i <= 8; i++) await b('Confirm shelf and head in photo ' + i).click()
  await b(method === 'manual' ? 'Queue 8 guides' : 'Run 8 photos locally').click()
}
async function guides(visit, group, prepared) {
  await expect(page.getByText('8 photos ready for review')).toBeVisible({ timeout: duration })
  const zip = await download('Download guides ZIP')
  writeFileSync(path(visit.id + '.zip'), zip)
  const files = unzipSync(zip)
  assert.equal(Object.keys(files).length, 17)
  const checks = []
  for (let i = 0; i < 8; i++) {
    const name = 'p00' + (i + 1) + '/'
    const prompt = strFromU8(files[name + 'task.txt'])
    const check = prompt.match(/"check" to "([a-f0-9]{16})"/)[1]
    const call = group[8 + i]
    const stored = await checked(call, 'guide')
    const regenerated = await checked(group[16 + i], 'guide')
    assert.deepEqual(group[16 + i].body, call.body)
    assert.deepEqual(stored, regenerated)
    assert.equal(stored.prompt, prompt)
    assert.equal(stored.guide, Buffer.from(files[name + 'guide.png']).toString('base64'))
    checks.push(check)
  }
  assert.equal(new Set(checks).size, 8)
  if (!prepared) {
    await b('Back to photos').click()
    await b('Close dialog').click()
    await b('Discard survey').click()
    return
  }
  const answers = read('answers.json')
  const reversed = checks.slice().reverse()
  const list = reversed.map((check) => ({
    name: 'answer.json',
    mimeType: 'application/json',
    buffer: Buffer.from(answers[check]),
  }))
  assert.equal(digest(zip), prepared[visit.id])
  await input('Open replies').setInputFiles(list)
  await expect(page.getByText('8 of 8 matched')).toBeVisible()
  const items = page.getByRole('list', { name: 'Matched replies' }).locator('li')
  await expect(items.locator('span')).toHaveText(reversed.map((_, n) => 'p00' + (8 - n)))
  await b('Import 8 answers').click()
}
async function processVisit(visit, method, from) {
  calls.length = 0
  const manual = method === 'manual'
  const preparing = action === 'prepare'
  await setup(visit, method, from)
  if (manual) await guides(visit, calls, preparing ? null : read('archives.json'))
  if (!preparing) await expect(input('Survey name')).toBeVisible({ timeout: duration })
  assert.equal(calls.length, preparing ? 24 : manual ? 32 : 16)
  const observations = []
  for (let i = 0; i < 8; i++) {
    const head = await checked(calls[i], 'suggest-head')
    const request = calls[8 + i]
    assert.equal(head.status, 'suggested')
    assert.deepEqual(request.body.layout.head, head.head)
    assert.deepEqual(request.body.layout.names, visit.names)
    assert.equal(request.body.image, calls[i].body.image)
    const raw = Buffer.from(request.body.image, 'base64')
    const entry = { layout: request.body.layout, normalized: digest(raw) }
    if (manual) writeFileSync(path('decoded-' + visit.files[i]), raw)
    if (!preparing) {
      const call = manual ? calls[31 - i] : request
      const result = await checked(call, 'predict')
      assert.equal(call.body.image, request.body.image)
      assert.deepEqual(call.body.layout, entry.layout)
      assert.equal(result.method, method)
      if (manual) assert.equal(result.zone, JSON.parse(call.body.answer).choice.split('.')[0])
      entry.zone = result.zone
    }
    observations.push(entry)
  }
  const record = { visit: visit.id, method, observations }
  if (!preparing) {
    const details = page.getByRole('checkbox', { name: /Include shelf setup/ })
    if (!from) await details.check()
    await expect(details).toBeChecked()
    if (!from) await input('Shelf and camera').fill('Demo drinks')
    await expect(input('Shelf and camera')).toHaveValue('Demo drinks')
    await input('Layout name').fill(visit.display)
    await input('Start time').fill(visit.start)
    await input('End time').fill(visit.end)
    const title = visit.display + ' · ' + method
    await input('Survey name').fill(title)
    const raw = await download('Counts JSON')
    await b('Save survey').click()
    await expect(page.getByText(/^Saved to Library/)).toBeVisible()
    const receipt = await checked(calls.at(-1), 'reports')
    assert.equal(receipt.title, title)
    assert.deepEqual(receipt.report, JSON.parse(raw))
    const saved = await download('Counts JSON')
    assert.deepEqual(raw, saved)
    await b('Done').click()
    record.saved = receipt
    record.file_hash = digest(raw)
  }
  reports.push(record)
  console.log(action, method, visit.id, observations.length, 'decisions checked')
  return record.saved?.id
}
async function reopen() {
  const previous = read('run.json').reports
  await page.goto(origin + '/#/library')
  for (const item of previous) {
    await page.getByText(item.saved.title, { exact: true }).click()
    assert.equal(digest(await download('Counts JSON')), item.file_hash)
    await b('Close dialog').click()
  }
  assert.equal(calls.length, 0)
  const queries = []
  async function search(filter, expected) {
    const r = await ctx.request.post(origin + prefix + 'history', {
      headers: { 'X-Sightline': '1' },
      data: filter,
    })
    assert.equal(r.status(), 200)
    const body = await r.json()
    assert.equal(body.matched, expected.length)
    assert.deepEqual(
      body.items,
      expected.map((i) => previous[i].saved),
    )
    queries.push({ filter, matches: body.items.map((i) => i.title) })
  }
  for (const [i, method] of ['manual', 'gaze'].entries()) {
    const first = i * 2
    const query = {
      view: 'Demo drinks',
      method,
      model: previous[first].saved.report.model,
      version: previous[first].saved.report.version,
    }
    await search(query, [first + 1, first])
    await search({ ...query, start: visits[1].start, end: visits[1].end }, [first + 1])
    await search({ ...query, start: visits[0].end, end: visits[1].start }, [])
  }
  await search({ view: 'Different shelf' }, [])
  save('retrieval.json', queries)
  // Exercise the operator search on the same persisted totals. Stop at the
  // independence checkbox because both surveys intentionally repeat events.
  for (const [i, method] of ['manual', 'gaze'].entries()) {
    const [earlier, later] = previous.slice(i * 2, i * 2 + 2).map((item) => item.saved)
    await page.goto(origin + '/#/photos/compare?from=' + earlier.id)
    await expect(page.locator('.periods')).toContainText('Demo drinks · Original')
    await b('Find saved surveys').click()
    const modal = page.getByRole('dialog', { name: 'Find saved surveys' })
    const results = modal.getByRole('group', { name: 'Matching surveys' }).getByRole('button')
    await expect(results).toHaveCount(4)
    await modal.getByLabel('Shelf and camera').selectOption('Demo drinks')
    const estimator = modal.getByLabel('Estimator')
    const option = estimator.locator('option').filter({ hasText: earlier.report.model })
    await estimator.selectOption(await option.getAttribute('value'))
    await modal.getByLabel('Start time').fill(visits[0].start)
    await modal.getByLabel('End time').fill(visits[1].end)
    await b('Search').click()
    await expect(results).toHaveCount(2)
    await expect(results.first()).toContainText(later.title)
    await expect(results.last()).toHaveAttribute('aria-pressed', 'true')
    await results.first().click()
    await modal.screenshot({ path: path('search-' + method + '.png') })
    await b('Use 2 surveys').click()
    await expect(page.locator('.periods')).toContainText('Demo drinks · Rotated')
    await expect(page.getByRole('checkbox', { name: /I checked the framing/ })).not.toBeChecked()
    await expect(page.locator('.delta-panel')).toHaveCount(0)
    assert.equal(calls.length, 2 * i + 2)
    assert.deepEqual(calls.at(-1).body, {
      ...queries[i * 3].filter,
      start: visits[0].start,
      end: visits[1].end,
      offset: 0,
      limit: 6,
    })
  }
  console.log('Selected both pairs through history. Left independent-event confirmation unchecked.')
}
try {
  const cat = await (await ctx.request.get(origin + '/api/catalog')).json()
  assert.equal(cat.astra, false)
  assert.equal(cat.detector, true)
  assert.equal(cat.device, 'intel-gpu')
  if (action === 'reopen') await reopen()
  else {
    assert.deepEqual(await (await ctx.request.get(origin + prefix + 'reports')).json(), [])
    for (const method of action === 'prepare' ? ['manual'] : ['manual', 'gaze']) {
      const first = await processVisit(visits[0], method)
      await processVisit(visits[1], method, first)
    }
  }
  assert.deepEqual(errors, [])
  save(action + '.json', { browser: browser.version(), reports })
} catch (error) {
  console.error(error.message.slice(0, 480))
  await page.screenshot({ path: path('failure.png') })
  throw error
} finally {
  await browser.close()
}

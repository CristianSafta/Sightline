/** Private field check. Run against the disposable production server from the field driver. */
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, realpathSync, writeFileSync } from 'node:fs'
import { basename, dirname, isAbsolute, resolve } from 'node:path'
import { chromium, expect } from '@playwright/test'
import { unzipSync } from 'fflate'

const [action, port, directory, comparison] = process.argv.slice(2)
const output = comparison ?? directory
const base = 'http://127.0.0.1:' + port
const api = base + '/api/photos/'
const followup = basename(directory).startsWith('check-')
const paired = action === 'paired'
const grouped = !!comparison || followup
const local = action === 'local'
const method = local ? 'gaze' : 'manual'
const model = local ? 'Gaze-LLE' : 'Manual import (unverified)'
const cols = followup ? 3 : 1
const targets = followup ? ['A1', 'A2', 'A3', 'B1', 'B2', 'B3', 'off'] : ['A1', 'B1', 'off']
const perZip = 20
const timeout = 120_000
const groupTimeout = 300_000
const digest = (bytes) => createHash('sha256').update(bytes).digest('hex')
const json = (buffer) => ({ name: 'answer.json', mimeType: 'application/json', buffer })
const reader = (id) => resolve(directory, 'readers', id)
const checks = new Set()
let promptTemplate
let stage = 'checking the private environment and plan'

function plan() {
  if (comparison !== undefined) {
    assert.equal(process.argv.length, 6)
    assert.ok(followup ? paired : ['replay', 'local'].includes(action))
    assert.ok(isAbsolute(comparison) && basename(comparison).startsWith('group-'))
    assert.equal(
      realpathSync(comparison),
      resolve(realpathSync(resolve(import.meta.dirname, '../.local/field')), basename(comparison)),
    )
    assert.notEqual(realpathSync(comparison), realpathSync(directory))
  } else {
    assert.equal(process.argv.length, 5)
    assert.ok(followup ? action === 'prepare' : ['prepare', 'replay', 'local'].includes(action))
  }
  assert.ok(/^[1-9]\d{0,4}$/.test(port) && Number(port) <= 65535)
  assert.ok(process.env.SIGHTLINE_HOME?.trim() && process.env.OPENAI_API_KEY === undefined)
  assert.ok(isAbsolute(directory))
  const root = resolve(import.meta.dirname, '../.local/field')
  assert.equal(dirname(realpathSync(directory)), realpathSync(root))
  const { groups } = JSON.parse(readFileSync(resolve(directory, 'plan.json'), 'utf8'))
  assert.equal(groups.length, 2)
  const ids = new Set()
  for (const { grid, photos } of groups) {
    const { corners, ...config } = grid
    assert.deepEqual(config, { schema: 'sightline-grid-v1', width: 1280, height: 720, rows: 2, cols })
    assert.equal(corners.length, 4)
    assert.ok(
      corners.every((p) => p.length === 2 && p.every((x) => Number.isFinite(x) && x >= 0 && x <= 1)),
    )
    assert.ok(photos.length >= 2 && photos.length <= 100)
    for (const { id, target, path } of photos) {
      assert.match(id, /^p\d{3}$/)
      assert.ok(!ids.has(id) && targets.includes(target))
      ids.add(id)
      assert.equal(path, id + '.jpg')
      assert.equal(
        realpathSync(resolve(directory, 'photos', path)),
        resolve(realpathSync(directory), 'photos', path),
      )
    }
  }
  return groups
}

function save(name, contents) {
  writeFileSync(resolve(output, name), contents, grouped ? { flag: 'wx' } : undefined)
}

async function download(page, name) {
  const [file] = await Promise.all([
    page.waitForEvent('download', { timeout }),
    page.getByRole('button', { name, exact: true }).click(),
  ])
  try {
    return Buffer.concat(await (await file.createReadStream()).toArray())
  } finally {
    await file.delete()
  }
}

function record(row, endpoint, data, second) {
  const { photo } = row
  if (endpoint === 'suggest-head') {
    const { status, head } = data
    if (status === 'suggested') {
      assert.ok(Array.isArray(head) && head.length === 4)
      assert.ok(head.every((x) => Number.isFinite(x) && x >= 0 && x <= 1))
      assert.ok(head[0] < head[2] && head[1] < head[3])
    } else {
      assert.ok(['missing', 'multiple', 'invalid'].includes(status))
      assert.equal(head, null)
    }
    Object.assign(photo, { status, head })
  } else if (endpoint === 'guide') {
    const { guide, prompt } = data
    const check = prompt.match(/^Set "check" to "([0-9a-f]{16})"\./m)?.[1]
    assert.ok(check)
    // The binding is the only instruction that may differ between these photos.
    const template = prompt.replace(check, '')
    promptTemplate ??= template
    assert.equal(template, promptTemplate)
    const files = { 'guide.png': digest(Buffer.from(guide, 'base64')), 'task.txt': digest(prompt) }
    if (row.files) assert.deepEqual(files, row.files)
    else {
      assert.ok(!checks.has(check))
      checks.add(check)
      Object.assign(row, { check, files })
    }
  } else {
    assert.equal(data.method, second ? 'gaze' : method)
    assert.equal(data.model, second ? 'Gaze-LLE' : model)
    assert.equal(data.cost_usd, null)
    assert.ok([...targets, 'unknown'].includes(data.zone))
    if (local || second) assert.match(data.version, /Intel GPU/)
    else assert.equal(data.zone, row.choice.split('.')[0])
    if (second) photo.local = data.zone
    else photo.zone = data.zone
  }
}

// Only the next explicitly scheduled camera action may write. Forward the actual
// server response unchanged and refuse redirects before they can leave loopback.
async function guard(ctx, grid, posts, stop) {
  const pending = []
  await ctx.routeWebSocket('**/*', async (socket) => {
    stop(new Error('WebSocket'))
    await socket.close()
  })
  await ctx.route('**/*', async (route) => {
    let response
    try {
      const request = route.request()
      const url = new URL(request.url())
      assert.equal(url.origin, base)
      let call
      if (request.method() !== 'GET') {
        assert.equal(request.method(), 'POST')
        call = pending.shift()
        const { endpoint, row, second } = call
        assert.equal(request.url(), api + endpoint)
        const { image, ...payload } = request.postDataJSON()
        assert.equal(digest(image), row.image)
        const head = endpoint === 'suggest-head' ? [0.1, 0.19, 0.25, 0.43] : row.photo.head
        assert.ok(head)
        const expected = {
          permission: true,
          layout: { rows: 2, cols, corners: grid.corners, names: {}, head },
        }
        if (endpoint === 'predict') {
          assert.ok(local || action === 'replay' || paired)
          if (second) assert.ok(paired && row.photo.zone)
          Object.assign(expected, {
            method: second ? 'gaze' : method,
            consent: false,
            answer: local || second ? '' : row.answer,
          })
        } else assert.ok(endpoint === 'suggest-head' || (endpoint === 'guide' && !local))
        assert.deepEqual(payload, expected)
        posts[endpoint]++
      }
      response = await route.fetch({ maxRedirects: 0, timeout })
      assert.ok(response.status() < 300 || response.status() >= 400)
      if (call) {
        assert.equal(response.status(), 200)
        record(call.row, call.endpoint, await response.json(), call.second)
      }
      await route.fulfill({ response })
    } catch (error) {
      stop(error)
      await route.abort().catch(() => {})
    } finally {
      await response?.dispose()
    }
  })
  return pending
}

async function setup(page, grid, photos) {
  const button = (name) => page.getByRole('button', { name, exact: true })
  const combo = (name) => page.getByRole('combobox', { name, exact: true })
  const [catalog] = await Promise.all([
    page.waitForResponse(base + '/api/catalog'),
    page.goto(base + '/#/photos'),
  ])
  const { device, detector, gaze, astra } = await catalog.json()
  assert.deepEqual(
    { device, detector, gaze, astra },
    { device: 'intel-gpu', detector: true, gaze: true, astra: false },
  )
  await button('New photo survey').click()
  await page
    .getByLabel('Choose photos')
    .setInputFiles(photos.map(({ path }) => resolve(directory, 'photos', path)))
  await page.getByRole('checkbox', { name: 'Check this camera', exact: true }).check()
  await page.getByRole('checkbox', { name: /permission to use/ }).check()
  await button('Set up check').click()
  stage = 'applying the shelf grid'
  await page.getByLabel('Shelf grid file').setInputFiles({
    name: 'grid.json',
    mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify(grid)),
  })
  await button('Apply grid').click()
  await expect(combo('Rows')).toHaveValue('2')
  await expect(combo('Columns')).toHaveValue(String(cols))
  stage = 'locking the ordered targets'
  await button('Enter targets').click()
  const dialog = page.getByRole('dialog', { name: 'Known targets' })
  await dialog.getByText('Paste target codes in photo order').click()
  await dialog.getByRole('textbox').fill(photos.map((p) => p.target).join('\n'))
  await button('Apply codes').click()
  await combo('Estimator').selectOption(method)
  await expect(dialog.locator('.camera-key-list span')).toHaveText(photos.map((p) => p.path))
  const values = await dialog
    .locator('.camera-key-list select')
    .evaluateAll((items) => items.map((x) => x.value))
  assert.deepEqual(
    values,
    photos.map((p) => p.target),
  )
  await button('Lock targets').click()
  await expect(button('Shelf corners')).toBeDisabled()
  await expect(combo('Estimator')).toHaveValue(method)
  await expect(combo('Estimator')).toBeDisabled()
}

async function mark(page, rows, pending) {
  const current = page.getByLabel('Current photo', { exact: true })
  const approve = page.getByRole('checkbox', { name: /checked this shelf/ })
  const seen = new Set()
  for (const [i, row] of rows.entries()) {
    const { photo } = row
    stage = photo.id + ' checking photo order and dimensions'
    await expect(current).toHaveValue(String(i))
    await expect(current).toBeEnabled()
    await expect(page.locator('.photo-nav span')).toHaveText(photo.id + '.jpg')
    const option = current.locator('option').nth(i)
    const title = 'Photo ' + (i + 1) + ' of ' + rows.length
    await expect(option).toHaveText(title)
    const image = page.getByAltText('Survey photo', { exact: true })
    await expect(image).toBeVisible()
    const size = await image.evaluate(async (img) => {
      await img.decode()
      return [img.naturalWidth, img.naturalHeight]
    })
    assert.deepEqual(size, [1280, 720])
    row.image = digest((await image.getAttribute('src')).split(',')[1])
    assert.ok(!seen.has(row.image))
    seen.add(row.image)
    async function press(name, endpoint) {
      stage = photo.id + ' ' + name
      pending.push({ endpoint, row })
      await Promise.all([
        page.waitForResponse(api + endpoint, { timeout }),
        page.getByRole('button', { name, exact: true }).click(),
      ])
      assert.equal(pending.length, 0)
    }
    await press('Suggest head locally', 'suggest-head')
    if (photo.status === 'suggested') {
      await expect(page.getByAltText('Inside the suggested head box')).toBeVisible()
      await expect(approve).not.toBeChecked()
      await approve.check()
      if (local) await press('Run locally', 'predict')
      else await press('Add to batch', 'guide')
      await expect(option).toHaveText(title + ' · ' + (local ? photo.zone : 'queued'))
    } else {
      await expect(page.getByText(/Box unchanged\./)).toBeVisible()
      await expect(approve).not.toBeChecked()
    }
    // Queuing advances automatically. A local prediction or a skipped photo stays put.
    if ((local || !photo.head) && i + 1 < rows.length) await current.selectOption(String(i + 1))
  }
}

// The contact sheet only shows reduced previews. Re-encode the fixed-size inputs
// independently to verify the full normalized image in each scheduled request.
async function inputHash(page, id) {
  const bytes = readFileSync(resolve(directory, 'photos', id + '.jpg'))
  return page.evaluate(async (base64) => {
    const file = new Blob([Uint8Array.from(atob(base64), (c) => c.charCodeAt(0))], {
      type: 'image/jpeg',
    })
    const img = await createImageBitmap(file, { imageOrientation: 'from-image' })
    try {
      if (img.width !== 1920 || img.height !== 1080) throw Error('Unexpected field photo dimensions.')
      const canvas = document.createElement('canvas')
      canvas.width = 1280
      canvas.height = 720
      const context = canvas.getContext('2d', { alpha: false })
      context.imageSmoothingQuality = 'high'
      context.drawImage(img, 0, 0, 1280, 720)
      const encoded = new TextEncoder().encode(canvas.toDataURL('image/jpeg', 0.94).split(',')[1])
      const hash = await crypto.subtle.digest('SHA-256', encoded)
      return Array.from(new Uint8Array(hash), (v) => v.toString(16).padStart(2, '0')).join('')
    } finally {
      img.close()
    }
  }, bytes.toString('base64'))
}

async function markGroup(page, rows, pending, index) {
  const button = (name) => page.getByRole('button', { name, exact: true })
  stage = 'preparing independent image checks'
  const prior =
    action === 'prepare'
      ? undefined
      : JSON.parse(readFileSync(resolve(directory, 'prepare.json'), 'utf8')).groups[index].photos
  if (prior) assert.equal(prior.length, rows.length)
  for (const row of rows) row.image = await inputHash(page, row.photo.id)
  assert.equal(new Set(rows.map((r) => r.image)).size, rows.length)
  await page.evaluate(() => {
    window.reviewClicks = 0
    document.addEventListener(
      'click',
      (e) => {
        if (e.isTrusted && e.target.closest('button')) window.reviewClicks++
      },
      true,
    )
  })
  stage = 'scanning a camera group'
  pending.push(...rows.map((row) => ({ endpoint: 'suggest-head', row })))
  await button('Review heads locally · ' + rows.length).click()
  const panel = page.getByRole('dialog', { name: 'Review heads locally' })
  await expect(panel).toContainText('Scan complete', { timeout: groupTimeout })
  assert.equal(pending.length, 0)
  // Match every head and omission before approving any card. The original
  // preparation pass contains no decisions made by the two readers.
  stage = 'comparing all head boxes and omissions'
  if (prior)
    assert.deepEqual(
      rows.map((r) => r.photo),
      prior,
    )
  const cards = panel.locator('.head-card')
  await expect(cards).toHaveCount(rows.length)
  await expect(panel.locator('.head-approve[aria-pressed="true"]')).toHaveCount(0)
  const eligible = rows.filter((r) => r.photo.head)
  await expect(panel.locator('.head-approve')).toHaveCount(eligible.length)
  stage = 'confirming only the matching single heads'
  for (const [i, row] of rows.entries()) {
    const card = cards.nth(i)
    await expect(card.locator('b')).toHaveText('Photo ' + (i + 1))
    if (!row.photo.head) {
      const message = {
        multiple: 'Several heads',
        missing: 'No head found',
        invalid: 'Box too small or out of bounds',
      }[row.photo.status]
      assert.ok(message)
      await expect(card).toContainText(message)
      await expect(card.locator('.head-approve')).toHaveCount(0)
      continue
    }
    const approve = card.getByRole('button', {
      name: 'Confirm shelf and head in photo ' + (i + 1),
      exact: true,
    })
    await expect(approve).toHaveAttribute('aria-pressed', 'false')
    await approve.scrollIntoViewIfNeeded()
    await approve.locator('img').evaluate((image) => image.decode())
    await approve.click()
    await expect(approve).toHaveAttribute('aria-pressed', 'true')
  }
  assert.equal(pending.length, 0)
  const n = eligible.length
  await expect(panel.locator('.head-approve[aria-pressed="true"]')).toHaveCount(n)
  stage = local ? 'running local estimates for confirmed heads' : 'queuing confirmed guides'
  pending.push(...eligible.map((row) => ({ endpoint: local ? 'predict' : 'guide', row })))
  await button(local ? 'Run ' + n + ' photos locally' : 'Queue ' + n + ' guides').click()
  const name = local ? 'Camera check results' : 'Photo batch'
  await expect(page.getByRole('dialog', { name })).toBeVisible({ timeout: groupTimeout })
  assert.equal(pending.length, 0)
  const clicks = await page.evaluate(() => window.reviewClicks)
  assert.equal(clicks, n + 2)
  return clicks
}

async function guides(page, eligible, pending) {
  const button = (name) => page.getByRole('button', { name, exact: true })
  stage = 'opening the guide batch'
  if (!grouped) await button('Open batch · ' + eligible.length).click()
  const group = page.getByLabel('Download group')
  for (let first = 0; first < eligible.length; first += perZip) {
    stage = 'downloading guide ZIP ' + (1 + first / perZip)
    if (eligible.length > perZip) await group.selectOption(String(first / perZip))
    const part = eligible.slice(first, first + perZip)
    pending.push(...part.map((row) => ({ endpoint: 'guide', row })))
    const files = unzipSync(await download(page, 'Download guides ZIP'))
    assert.equal(pending.length, 0)
    const names = ['README.txt']
    for (const { photo, tag, files: hashes } of part) {
      stage = photo.id + ' verifying the guide and prompt'
      const folder = reader(photo.id)
      if (action === 'prepare') mkdirSync(folder, { recursive: true })
      assert.equal(realpathSync(folder), resolve(realpathSync(directory), 'readers', photo.id))
      for (const [name, hash] of Object.entries(hashes)) {
        const key = tag + '/' + name
        names.push(key)
        const output = resolve(folder, name)
        assert.equal(digest(files[key]), hash)
        if (action === 'prepare') writeFileSync(output, files[key], { flag: 'wx' })
        assert.ok(readFileSync(output).equals(files[key]))
      }
    }
    assert.deepEqual(Object.keys(files).sort(), names.sort())
  }
  if (action === 'prepare') return

  // Preserve original file bytes, including duplicate keys. Only the UI may
  // flatten line breaks before it submits each answer to the local server.
  const order = [...eligible].reverse()
  const uploads = order.map((row) => {
    stage = row.photo.id + ' reading the original reply'
    const buffer = readFileSync(resolve(reader(row.photo.id), 'answer.json'))
    const text = new TextDecoder('utf-8', { fatal: true }).decode(buffer)
    const { check, choice } = JSON.parse(text)
    assert.equal(check, row.check)
    row.choice = choice
    row.answer = text.replace(/\r?\n$/, '').replace(/\r\n?|\n/g, ' ')
    return json(buffer)
  })
  stage = 'matching reversed replies'
  await page.getByLabel('Open replies').setInputFiles(uploads)
  const matches = page.getByRole('list', { name: 'Matched replies' })
  await expect(matches.locator('li span')).toHaveText(order.map((row) => row.tag))
  await expect(matches.locator('li code')).toHaveText(order.map((row) => row.choice))
  pending.push(...order.map((row) => ({ endpoint: 'predict', row })))
  stage = 'importing the matched replies'
  await button('Import ' + order.length + (order.length === 1 ? ' answer' : ' answers')).click()
}

async function exportCheck(page, rows, groupIndex) {
  await expect(page.getByRole('dialog', { name: 'Camera check results' })).toBeVisible({ timeout })
  stage = 'verifying the camera check export'
  const bytes = await download(page, 'Check JSON')
  const report = JSON.parse(bytes.toString('utf8'))
  assert.equal(report.schema, 'sightline-camera-check-v1')
  assert.equal(report.source, 'operator')
  assert.deepEqual([report.rows, report.cols, report.method, report.model], [2, cols, method, model])
  const pending = rows.filter((r) => !r.photo.head).length
  assert.deepEqual(report.selection, {
    selected: rows.length,
    pending,
    duplicate: 0,
    different_size: 0,
    unreadable: 0,
  })
  const labels = [...targets, 'unknown']
  const matrix = Object.fromEntries(
    targets.map((t) => [t, Object.fromEntries(labels.map((l) => [l, 0]))]),
  )
  for (const { photo, target } of rows) {
    assert.equal(photo.zone === null, photo.head === null)
    if (photo.zone) matrix[target][photo.zone]++
  }
  assert.deepEqual(report.score.matrix, matrix)
  assert.equal(report.score.pending, pending)
  assert.equal(report.score.scorable, rows.length - pending)
  save(action + '-' + groupIndex + '.json', bytes)
}

async function camera(ctx, { grid, photos }, index, stop) {
  const posts = { 'suggest-head': 0, guide: 0, predict: 0 }
  const pending = await guard(ctx, grid, posts, stop)
  const page = await ctx.newPage()
  page.setDefaultTimeout(20_000)
  page.on('pageerror', stop)
  stage = 'opening camera ' + (index + 1)
  await setup(page, grid, photos)
  const rows = photos.map(({ id, target }, i) => ({
    photo: { id, status: null, head: null, zone: null },
    target,
    // ZIP numbering is per camera and preserves gaps for skipped photos.
    tag: 'p' + String(i + 1).padStart(3, '0'),
  }))
  const reviewClicks = grouped
    ? await markGroup(page, rows, pending, index)
    : await mark(page, rows, pending)
  const eligible = rows.filter((r) => r.photo.head)
  assert.ok(eligible.length > 0)
  if (!local) await guides(page, eligible, pending)
  else if (!comparison) await page.getByRole('button', { name: 'Review check', exact: true }).click()
  if (action !== 'prepare') await exportCheck(page, rows, index)
  if (paired) {
    stage = 'checking the local estimator on the imported pictures'
    pending.push(...eligible.map((row) => ({ endpoint: 'predict', row, second: true })))
    const button = (name) => page.getByRole('button', { name, exact: true })
    await button('Run Gaze-LLE on ' + eligible.length + ' imported photos').click()
    await expect(button('Paired JSON')).toBeEnabled({ timeout: groupTimeout })
    assert.equal(pending.length, 0)
    const bytes = await download(page, 'Paired JSON')
    const report = JSON.parse(bytes.toString('utf8'))
    assert.equal(report.schema, 'sightline-camera-paired-v1')
    assert.equal(report.selected, rows.length)
    assert.equal(report.completed, eligible.length)
    save('joint-' + index + '.json', bytes)
    assert.ok(
      (await download(page, 'Check JSON')).equals(
        readFileSync(resolve(output, 'paired-' + index + '.json')),
      ),
    )
  }
  assert.equal(pending.length, 0)
  assert.deepEqual(posts, {
    'suggest-head': rows.length,
    guide: local ? 0 : 2 * eligible.length,
    predict: action === 'prepare' ? 0 : eligible.length * (paired ? 2 : 1),
  })
  console.log(action, 'camera', index + 1, '·', eligible.length, 'of', photos.length, 'single heads')
  return {
    photos: rows.map((row) => row.photo),
    posts,
    reviewClicks,
    ...(followup && { fingerprints: rows.map(({ image, files }) => ({ image, files })) }),
  }
}

async function main() {
  const groups = plan()
  stage = 'launching the browser'
  for (const name of ['TEMP', 'TMP', 'TMPDIR']) process.env[name] = output
  const channel =
    process.env.PLAYWRIGHT_CHANNEL ??
    (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined)
  const browser = await chromium.launch({
    channel,
    downloadsPath: output,
    args: ['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'],
  })
  try {
    const summary = { browser: browser.version(), groups: [] }
    for (const [i, group] of groups.entries()) {
      const ctx = await browser.newContext({
        viewport: { width: 1320, height: 1000 },
        acceptDownloads: true,
        reducedMotion: 'reduce',
        serviceWorkers: 'block',
      })
      try {
        const { promise, reject } = Promise.withResolvers()
        summary.groups.push(await Promise.race([camera(ctx, group, i, reject), promise]))
      } finally {
        await ctx.close()
      }
    }
    stage = 'writing the private summary'
    save(action + '.json', JSON.stringify(summary, null, 2) + '\n')
  } finally {
    await browser.close()
  }
}

// Playwright errors and assertion diffs can contain paths, answers or base64 data.
main().catch((error) => {
  const reason = error.name === 'TimeoutError' ? 'timeout' : 'check failed'
  console.error('Field browser ' + reason + ' while ' + stage + '.')
  process.exitCode = 1
})

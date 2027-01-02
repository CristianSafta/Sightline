/** Exercise the actual static ZIP under a nested path, without extracting or publishing it. */
import { chromium, expect } from '@playwright/test'
import { unzipSync } from 'fflate'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { once } from 'node:events'
import { existsSync, readFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { extname } from 'node:path'

const archive = process.argv[2] ?? 'release/Sightline-site.zip'
const files = unzipSync(readFileSync(archive))
const types = {
  '.html': 'text/html; charset=utf-8',
  '.jpeg': 'image/jpeg',
  '.jpg': 'image/jpeg',
  '.webp': 'image/webp',
  '.mp4': 'video/mp4',
  '.wasm': 'application/wasm',
  '.pdf': 'application/pdf',
  '.png': 'image/png',
  '.txt': 'text/plain',
}
assert.ok(files['index.html'], 'Site ZIP is missing index.html')
const html = new TextDecoder().decode(files['index.html'])
const embedded = html.match(/<script[^>]*id="sightline-demo"[^>]*>([\s\S]*?)<\/script>/)
assert.ok(embedded, 'Missing embedded Sightline data')
const bundle = JSON.parse(embedded[1])
assert.ok(bundle.files, 'Expected a static site with a media manifest')
const declared = new Set(['index.html'])
for (const { file, bytes, preview } of Object.values(bundle.files)) {
  assert.ok(bytes > 0 && files[file]?.length === bytes, 'Missing or truncated site file ' + file)
  declared.add(file)
  if (preview) {
    assert.ok(files[preview]?.length, 'Missing preview ' + preview)
    declared.add(preview)
  }
}
for (const [name, data] of Object.entries(files)) {
  if (name === 'index.html') continue
  assert.ok(declared.has(name), 'Unlisted ZIP entry ' + name)
  const match = /^media\/([a-f0-9]{64})\.(?:jpe?g|webp|mp4|wasm|pdf|png|txt)$/.exec(name)
  assert.ok(match, 'Unexpected media path ' + name)
  assert.equal(createHash('sha256').update(data).digest('hex'), match[1], 'Damaged media ' + name)
}

const mount = '/portfolio/sightline/'
const requests = []
const errors = []
function lookup(method, path) {
  if (!['GET', 'HEAD'].includes(method) || !path.startsWith(mount)) return
  const name = path.slice(mount.length) || 'index.html'
  if (Object.hasOwn(files, name)) return name
}
const server = createServer((req, res) => {
  const name = lookup(req.method, req.url)
  if (!name) {
    errors.push('Unexpected request ' + req.method + ' ' + req.url.slice(0, 140))
    return res.writeHead(404).end()
  }
  const data = files[name]
  let start = 0
  let end = data.length - 1
  const range = req.headers.range
  if (range) {
    const parts = /^bytes=(\d*)-(\d*)$/.exec(range)
    if (parts?.[1]) {
      start = Number(parts[1])
      if (parts[2]) end = Math.min(end, Number(parts[2]))
    } else if (parts?.[2]) start = Math.max(0, data.length - Number(parts[2]))
    else start = data.length
    if (start > end) return res.writeHead(416, { 'Content-Range': 'bytes */' + data.length }).end()
    res.setHeader('Content-Range', `bytes ${start}-${end}/${data.length}`)
  }
  const length = end - start + 1
  const head = req.method === 'HEAD'
  requests.push({ name, bytes: head ? 0 : length, range })
  res.writeHead(range ? 206 : 200, {
    'Content-Type': types[extname(name)],
    'Content-Length': length,
    'Accept-Ranges': 'bytes',
  })
  res.end(head ? undefined : data.subarray(start, end + 1))
})

const browser = await chromium.launch({
  channel:
    process.env.PLAYWRIGHT_CHANNEL ??
    (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined),
  args: ['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'],
})
try {
  server.listen(0, '127.0.0.1')
  await once(server, 'listening')
  const origin = 'http://127.0.0.1:' + server.address().port
  const url = origin + mount
  const context = await browser.newContext({
    acceptDownloads: true,
    serviceWorkers: 'block',
    viewport: { width: 1440, height: 940 },
  })
  // Reject API calls, query strings, uploads and other origins before any bytes leave Chrome.
  await context.route('**/*', (route) => {
    const r = route.request()
    const target = r.url()
    if (target.startsWith(url) && lookup(r.method(), target.slice(origin.length)) && !r.postDataBuffer())
      return route.continue()
    errors.push('Blocked ' + r.method() + ' ' + target.slice(0, 140))
    return route.abort('blockedbyclient')
  })
  await context.routeWebSocket('**/*', (socket) => {
    errors.push('Blocked WebSocket ' + socket.url().slice(0, 140))
    return socket.close()
  })
  const page = await context.newPage()
  page.setDefaultTimeout(15000)
  page.on('pageerror', (e) => errors.push(e.message.slice(0, 200)))
  page.on('console', (m) => {
    if (m.type() === 'error') errors.push(m.text().slice(0, 200))
  })
  const button = (name) => page.getByRole('button', { name, exact: true })
  const link = (name) => page.getByRole('link', { name, exact: true })
  const dialog = page.getByRole('dialog')
  const download = async (control, name) => {
    const [file] = await Promise.all([page.waitForEvent('download'), control.click()])
    assert.equal(file.suggestedFilename(), name)
    assert.equal(await file.failure(), null)
    return Buffer.concat(await (await file.createReadStream()).toArray())
  }
  const counts = () =>
    download(dialog.getByRole('button', { name: 'Counts JSON', exact: true }), 'sightline-photos.json')
  const videos = () => requests.filter((r) => r.name.endsWith('.mp4'))
  const photos = bundle.json['/api/photo-study'].photos.map((p) => {
    const photo = bundle.files[p.asset]
    assert.ok(photo?.preview?.endsWith('.webp'), 'Missing photo or WebP preview for ' + p.asset)
    return photo
  })
  assert.equal(photos.length, 12, 'Expected twelve synthetic stills')
  const selected = page.locator('.example-frame img')
  const strip = page.locator('.example-strip img')
  await page.goto(url)
  const encounter = bundle.json['/api/encounters/example/A/video']
  const poster = bundle.files['/api/encounters/example/frame.webp'].file
  const movie = bundle.files['/api/encounters/example/video.mp4'].file
  // Browsers may split one movie into several range requests. Keep the
  // one-request budget for each of the non-video assets and thumbnails.
  const nonMovieRequests = () =>
    requests
      .map((r) => r.name)
      .filter((name) => name !== movie)
      .sort()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(encounter.title)
  await page.waitForFunction(() => document.querySelector('.sl-player video')?.readyState >= 2)
  await expect(page.locator('.sl-player video')).toHaveAttribute('src', url + movie)
  await expect(button('Astra')).toHaveAttribute('aria-pressed', 'true')
  const events = encounter.lanes.astra.result.events
  const entries = page.locator('.sl-event-main')
  assert.ok(events.length > 0, 'The recorded example must include its product observations')
  await expect(entries).toHaveCount(events.length)
  await entries.last().click()
  await page.waitForFunction((ms) => {
    const v = document.querySelector('.sl-player video')
    return v && !v.seeking && Math.abs(v.currentTime * 1000 - ms) < 42
  }, events.at(-1).ms)
  await button('Report options').click()
  const exportedVisit = JSON.parse(
    await download(button('Export results as JSON'), 'sightline-A-video.json'),
  )
  const recorded = JSON.parse(
    readFileSync(new URL('../docs/encounter-page.json', import.meta.url), 'utf8'),
  )
  const pageReading = recorded.films.A.predictions
  assert.equal(pageReading.model, 'PaGE')
  assert.equal(pageReading.gaze.length, 12)
  assert.deepEqual(exportedVisit, {
    schema: 'sightline-encounter/1',
    ...encounter,
    additional_readings: { page: pageReading },
  })
  await button('PaGE').click()
  await expect(button('PaGE')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.sl-ticks button')).toHaveCount(pageReading.gaze.length)
  await expect(page.locator('.sl-event-main')).toHaveCount(0)
  await button('Gaze-LLE').click()
  await expect(page.locator('.sl-ticks button')).toHaveCount(12)
  await expect(page.locator('.sl-event-main')).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'History' })).toHaveCount(0)
  assert.ok(videos().some((r) => r.name === movie))
  assert.deepEqual(
    nonMovieRequests(),
    ['index.html', poster].sort(),
    'The report must fetch only the page, its own poster and movie',
  )
  const coldBytes = requests.reduce((n, r) => n + r.bytes, 0)
  await link('Experiments').click()
  // Scrolling to the pairs link can load nearby experiment stills. Visit each
  // explicitly so the request budget does not depend on Chrome's lazy-load margin.
  const experiments = [
    'shopbench-rest.webp',
    'repeat-c-grasp.webp',
    'repeat-d-grasp.webp',
    'scene-carry.webp',
    'scene-release.webp',
  ].map((name) => bundle.files['/api/encounters/example/' + name].file)
  const stills = page.locator('.sl-arm-stage img, .sl-film-pair img, .sl-pair-images img')
  await expect(stills).toHaveCount(experiments.length)
  for (const image of await stills.all()) {
    await image.scrollIntoViewIfNeeded()
    await image.evaluate((img) => img.decode())
  }
  const experimentFiles = ['index.html', poster, ...experiments]
  assert.deepEqual(nonMovieRequests(), [...experimentFiles].sort(), 'Expected five experiment stills')
  await link('Compare the animations').click()
  await expect(page.locator('.sh-verdict strong')).toHaveText('0 / 2')
  await page.locator('.sh-stage img').evaluate((img) => img.decode())
  const opening = bundle.files['/api/interactions/moment-02.webp'].file
  assert.deepEqual(
    nonMovieRequests(),
    [...experimentFiles, opening].sort(),
    'The pairs experiment adds exactly one verified picture',
  )
  await link('Explore the eight-photo heatmap').click()
  await expect(page.locator('.replay-totals')).toContainText('5 correct')
  await expect(strip).toHaveCount(8)
  await expect(selected).toHaveAttribute('src', url + photos[0].file)
  const width = await selected.evaluate(async (img) => {
    await img.decode()
    return img.naturalWidth
  })
  const previews = await strip.evaluateAll(async (images) => {
    await Promise.all(images.map((img) => img.decode()))
    return images.map((img) => ({ src: img.currentSrc, width: img.naturalWidth }))
  })
  assert.deepEqual(
    previews.map((p) => p.src),
    photos.slice(0, 8).map((p) => url + p.preview),
  )
  assert.ok(
    previews.every((p) => p.width > 0 && p.width < width),
    'Expected smaller previews',
  )
  assert.deepEqual(
    nonMovieRequests(),
    [...experimentFiles, opening, photos[0].file, ...photos.slice(0, 8).map((p) => p.preview)].sort(),
    'Opening the photo study adds only one original and eight thumbnails',
  )
  await button('Open photo 2').click()
  await expect(selected).toHaveAttribute('src', url + photos[1].file)
  await selected.evaluate((img) => img.decode())

  await button('Auki calibration').click()
  await expect(dialog).toContainText('16.73 cm')
  await button('Original').click()
  await expect(dialog).toContainText('0.26 cm')
  await button('Scan four QR cards').click()
  const scanner = page.getByRole('dialog', { name: 'Place the grid with QR cards' })
  await expect(scanner).toContainText('4 / 4 read', { timeout: 15000 })
  await expect(scanner.locator('.ink-reading b')).toHaveText(['125.7 mm', '125.7 mm'])
  await button('Preview +5%').click()
  await expect(scanner.locator('.ink-reading b')).toHaveText(['131.9 mm', '132.0 mm'])
  const cards = await download(link('Print four cards'), 'Sightline-cards.pdf')
  assert.equal(cards.toString('ascii', 0, 5), '%PDF-')
  await button('Use in 3D view').click()
  await expect(dialog).toContainText('Auki QR Lab located')
  await button('Close dialog').click()

  await button('Replay Astra QR batch').click()
  await button('Load saved replies').waitFor()
  const guides = unzipSync(
    await download(button('Download guides ZIP'), 'sightline-guides-p001-p008.zip'),
  )
  assert.equal(Object.keys(guides).filter((name) => name.endsWith('/guide.png')).length, 8)
  await button('Load saved replies').click()
  await expect(dialog).toContainText('8 of 8 matched')
  await button('Import 8 answers').click()
  await expect(dialog).toHaveAccessibleName('Sample batch counts', { timeout: 15000 })
  const batch = JSON.parse(await counts())
  assert.deepEqual(
    [batch.photos, ...batch.zones.map((z) => z.count), batch.off, batch.unknown],
    [8, 4, 0, 1, 3],
  )
  await button('Done').click()

  await button('Check 78 retail photos').click()
  await link('Check shelf calls on 156 photos').click()
  await expect(button('B2 · 2 right, 4 wrong')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.pair-impact b')).toHaveText(['34', '15', '4'])
  const pairedCheck = JSON.parse(
    await download(button('All 156 · Study JSON'), 'sightline-confirmation.json'),
  )
  assert.equal(pairedCheck.parsed, 147)
  await button('Whole bay').click()
  await expect(page.locator('.pair-impact b')).toHaveText(['17', '26', '3'])
  await link('Back to the 78-photo check').click()

  // Wait for the built-in practice option before isolating the private-file path.
  await button('New photo survey').click()
  await button('Try a sample photo').waitFor()
  const before = requests.length
  const image = await page.evaluate(() => {
    const canvas = document.createElement('canvas')
    canvas.width = 640
    canvas.height = 360
    const ctx = canvas.getContext('2d')
    ctx.fillStyle = '#6892ae'
    ctx.fillRect(0, 0, 640, 360)
    ctx.fillStyle = '#152945'
    ctx.fillRect(70, 70, 90, 80)
    return canvas.toDataURL().split(',')[1]
  })
  await page.getByLabel('Choose photos').setInputFiles({
    name: 'private-fixture.png',
    mimeType: 'image/png',
    buffer: Buffer.from(image, 'base64'),
  })
  await page.getByRole('checkbox', { name: /permission to use/ }).check()
  await button('Set up survey').click()
  await button('Mark shopper').click()
  await page.getByRole('checkbox', { name: /checked this shelf/ }).check()
  await button('Prepare guide').click()
  const guide = await download(link('Download marked photo'), 'survey-1.png')
  assert.equal(guide.readUInt32BE(0), 0x89504e47)
  const prompt = await page.getByLabel('Photo prompt').inputValue()
  const check = prompt.match(/"check" to "([0-9a-f]{16})"/)?.[1]
  assert.ok(check, 'Missing guide check')
  await page.getByLabel('Photo answer').fill(JSON.stringify({ check, choice: 'A1.head' }))
  await button('Import answer').click()
  await button('Review counts').click()
  await expect(button('Save survey')).toHaveCount(0)
  await expect(page.getByLabel('Survey name')).toHaveCount(0)
  const report = (await counts()).toString()
  assert.doesNotMatch(report, /private-fixture|filename|token|digest|check|head|data:image/i)
  const manual = JSON.parse(report)
  assert.deepEqual([manual.method, manual.photos, manual.zones[0].count], ['manual', 1, 1])
  await button('Close dialog').click()
  await button('Discard survey').click()
  await expect(dialog).toHaveCount(0)
  assert.equal(requests.length, before, 'Unexpected network activity during private photo processing')
  assert.deepEqual(await context.cookies(), [])
  assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0)
  assert.deepEqual(await page.evaluate(() => indexedDB.databases()), [])

  assert.deepEqual(
    new Set(videos().map((r) => r.name)),
    new Set([movie]),
    'Unexpected movie in a photo experiment',
  )
  async function watch(label, seconds, title) {
    await link(label).click()
    await expect(page.locator('.study-heading h1')).toContainText(title)
    await page.waitForFunction((at) => {
      const v = document.querySelector('video')
      return v?.readyState >= 2 && !v.seeking && Math.abs(v.currentTime - at) < 0.01
    }, seconds)
    return page.locator('video').evaluate((v) => v.currentSrc)
  }
  const first = await watch('Watch at 00:02.75', 2.75, 'Chilled drinks')
  await button('Play').click()
  await page.waitForFunction(() => document.querySelector('video').currentTime > 2.75)
  await button('Pause').click()
  await button('Research tools').click()
  await link('Photos').click()
  await link('Inspect 12 synthetic examples').click()
  await button('Steady head').click()
  await button('Open photo 11').click()
  const second = await watch('Watch at 00:05.25', 5.25, 'Steady head')
  assert.notEqual(first, second)
  assert.deepEqual(new Set(videos().map((r) => url + r.name)), new Set([url + movie, first, second]))
  await page.goto(url + '#/photos/compare?example=move')
  const visits = bundle.json['/api/visit-study'].record
  await expect(page.locator('.visit-proof')).toContainText('Photo 6 of 8')
  for (const i of [5, 6]) {
    if (i === 6) await button('See the missed target · 7').click()
    for (const [side, id] of ['original', 'rotated'].entries()) {
      const img = page.locator('.visit-side img').nth(side)
      const source = visits.inputs.images[id][i]
      const expected = url + 'media/' + source.image_sha256 + '.jpg'
      await expect(img).toHaveAttribute('src', expected)
      assert.equal(
        await img.evaluate(async (element) => {
          await element.decode()
          return element.naturalWidth
        }),
        1280,
      )
    }
  }
  await button('Astra · Codex').click()
  await expect(page.locator('.delta-intro')).toContainText('4 row assignments')
  await page.locator('.visit-methods summary').click()
  const later = await download(button('Later counts JSON'), 'demo-manual-rotated.json')
  assert.equal(createHash('sha256').update(later).digest('hex'), visits.reports[1].counts_sha256)
  await button('My surveys').click()
  await expect(button('Find saved surveys')).toHaveCount(0)
  const transferFiles = Object.entries(bundle.files)
    .filter(([path]) => path.startsWith('/api/interactions/route-'))
    .map(([, v]) => v.file)
  assert.equal(transferFiles.length, 5)
  assert.ok(bundle.files['/api/interactions/route-cycle.mp4'])
  const exampleFile = bundle.files['/api/interactions/route-AB.mp4'].file
  const getTransfers = () =>
    new Set(
      videos()
        .filter((r) => transferFiles.includes(r.name))
        .map((r) => r.name),
    )
  await page.goto(url + '#/actions?study=location')
  await button('Choose V06').click()
  await expect(page.locator('.fixture-answer')).toContainText('the stronger candidate')
  await link('Map a product').click()
  await expect(page.locator('.domain-photo img')).toHaveJSProperty('naturalWidth', 1280)
  await expect(page.locator('.domain-verdict h2')).toHaveText('Zone A1')
  await button('Lower pack').click()
  await expect(page.locator('.domain-verdict h2')).toHaveText('Zone B1')
  await button('Reverse depth').click()
  await expect(page.locator('.domain-overlay')).toContainText('155 px')
  await expect(page.locator('.domain-verdict h2')).toHaveText('Check required')
  const sampleLocation = await download(button('Example input'), 'sightline-location-input.json')
  const beforeLocation = requests.length
  await page.getByLabel('Location JSON file').setInputFiles({
    name: 'private-layout.json',
    mimeType: 'application/json',
    buffer: Buffer.from(sampleLocation),
  })
  await expect(page.locator('.domain-sketch')).toBeVisible()
  assert.equal(
    JSON.parse(await download(button('Save result JSON'), 'sightline-location-result.json')).decision,
    'witness',
  )
  assert.equal(requests.length, beforeLocation)
  const robotFiles = new Set(
    Object.entries(bundle.files)
      .filter(([p]) => p.startsWith('/api/interactions/L515-'))
      .map(([, f]) => f.file),
  )
  const robotGets = () => new Set(requests.map((r) => r.name).filter((name) => robotFiles.has(name)))
  assert.equal(robotFiles.size, 2)
  assert.equal(robotGets().size, 0)
  await page.goto(url + '#/actions?study=domain&lab=1')
  await link('Try real robot photos').click()
  await expect(page.locator('.robot-angle b')).toHaveText(['10.0°', '78.8°'])
  assert.deepEqual(robotGets(), robotFiles)
  await button('Four tags').click()
  await expect(page.locator('.robot-angle b')).toHaveText(['10.0°', '10.4°'])
  await expect(page.locator('.robot-pair polygon')).toHaveCount(8)
  await page.goto(url + '#/actions?study=domain&survey=1')
  const locationPlan = page.getByLabel('Survey and plan')
  await locationPlan.selectOption('stale')
  await expect(page.locator('.store-stop li')).toHaveCount(3)
  await button('Use the June 2 plan').click()
  await expect(page.locator('.store-reading strong')).toHaveText('1 / 8')
  await button('Astra · Codex').click()
  await locationPlan.selectOption('first')
  await link('Trace the photo counts').click()
  await expect(page.locator('.visit-origin')).toContainText('June 1 · A2 · Blood orange · 0 / 8')
  await page.goBack()
  await expect(locationPlan).toHaveValue('first')
  await expect(button('Astra · Codex')).toHaveAttribute('aria-pressed', 'true')
  assert.deepEqual(getTransfers(), new Set())
  await link('Shelf changes').click()
  await expect(button('Play from start')).toBeEnabled()
  await expect(page.locator('.change-video video')).toHaveJSProperty('videoWidth', 1280)
  assert.deepEqual(getTransfers(), new Set([exampleFile]))
  const pathFiles = new Set(
    Object.entries(bundle.files)
      .filter(([p]) => /^\/api\/interactions\/\d{3}\.webp$/.test(p))
      .map(([, v]) => v.file),
  )
  assert.equal(pathFiles.size, 114)
  const pathRequests = () => new Set(requests.map((r) => r.name).filter((name) => pathFiles.has(name)))
  assert.equal(pathRequests().size, 0)
  await link('Follow the can').click()
  await expect(page.locator('.path-display img')).toHaveJSProperty('naturalWidth', 480)
  await button('Swap in a grip').click()
  await expect(page.locator('.path-challenge strong')).toHaveText('Unknown')
  await button('Fully out · F316').click()
  await expect(page.locator('.path-state')).toHaveText('Fully out')
  assert.ok(pathRequests().size > 0 && pathRequests().size < 10)
  await button('Resume recording').click()
  await expect
    .poll(async () => Number(await page.getByRole('slider', { name: 'Recording frame' }).inputValue()))
    .toBeGreaterThan(317)
  await button('Pause recording').click()
  assert.ok(pathRequests().size >= 53 && pathRequests().size <= 57)
  const soupFiles = new Set(
    Object.entries(bundle.files)
      .filter(([p]) => p.startsWith('/api/interactions/soup-') && p.endsWith('.webp'))
      .map(([, v]) => v.file),
  )
  const soupRequests = () => new Set(requests.map((r) => r.name).filter((n) => soupFiles.has(n)))
  assert.equal(soupFiles.size, 113)
  assert.equal(soupRequests().size, 0)
  await link('Find a real can').click()
  await expect(page.locator('.recover-ref img')).toHaveJSProperty('naturalWidth', 640)
  await expect(page.locator('.recover-window img')).toHaveJSProperty('naturalWidth', 640)
  await button('DINOv2').click()
  await expect(page.locator('.recover-stage figcaption b')).toContainText('(368, 295)')
  assert.equal(soupRequests().size, 2)
  await button('Label turned away').click()
  await expect.poll(() => soupRequests().size).toBe(3)
  await button('Mask').click()
  await expect(page.locator('.recover-window path')).toHaveCount(1)
  assert.equal(
    JSON.parse(await download(button('Results JSON'), 'Sightline-can-location.json')).held.cases.length,
    96,
  )
  assert.equal(soupRequests().size, 3)
  const shelfFiles = new Set(
    Object.entries(bundle.files)
      .filter(([p]) => /^\/api\/interactions\/aisle-\d{2}\.webp$/.test(p))
      .map(([, f]) => f.file),
  )
  const shelfRequests = () => new Set(requests.map((r) => r.name).filter((n) => shelfFiles.has(n)))
  assert.equal(shelfFiles.size, 72)
  assert.equal(shelfRequests().size, 0)
  await link('Compare products').click()
  await expect(page.locator('.product-frame img')).toHaveJSProperty('naturalWidth', 89)
  await expect.poll(() => shelfRequests().size).toBe(5)
  await button('Centred').click()
  await expect(page.locator('.product-truth')).toContainText('Strawberry')
  assert.equal(shelfRequests().size, 5)
  await button('The answer flips').click()
  await expect(page.locator('.product-reading').first()).toContainText('Unclear')
  await expect.poll(() => shelfRequests().size).toBe(10)
  await button('Shifted').click()
  await expect(page.locator('.product-reading').first()).toContainText('False match')
  await button('Phone · 96').click()
  await expect(page.locator('.product-truth')).toContainText('Organic milk')
  assert.equal(shelfRequests().size, 10)
  const cameraFiles = new Set(
    Object.entries(bundle.files)
      .filter(([p]) => p.startsWith('/api/interactions/angle-'))
      .map(([, v]) => v.file),
  )
  const cameraFetches = () => new Set(requests.map((r) => r.name).filter((v) => cameraFiles.has(v)))
  assert.equal(cameraFiles.size, 28)
  assert.equal(cameraFetches().size, 0)
  await page.goto(url + '#/actions?study=inspection')
  await button('Get shelf photo').click()
  await button('Slot B').click()
  await button('Simulate a reported move').click()
  await button('Check the result').click()
  await button('Slot A').click()
  await expect(page.locator('.inspection-decision')).toHaveAttribute('data-status', 'verified')
  await link('Compare two cameras').click()
  const figures = page.locator('.angle-frame image')
  await expect(figures).toHaveCount(2)
  assert.equal(cameraFetches().size, 2)
  await button('Start 0.5 seconds earlier').click()
  await expect(figures).toHaveCount(2)
  await expect(page.locator('.angle-compare b')).toHaveText('0.2%')
  assert.equal(cameraFetches().size, 3)
  await button('Camera 1').click()
  await expect(figures).toHaveCount(2)
  assert.equal(cameraFetches().size, 5)
  await button('Full shelf crop').click()
  assert.equal(cameraFetches().size, 5)
  await page.goto(url + '#/actions?study=clip')
  await button('Use transfer example').click()
  await expect(button('Capture five frames')).toBeEnabled()
  await button('Capture five frames').click()
  await expect(button('Confirm order and position')).toBeEnabled()
  await button('Clear files').click()
  const beforeClip = requests.length
  await page.getByLabel('Select local video').setInputFiles({
    name: 'private-control.mp4',
    mimeType: 'video/mp4',
    buffer: Buffer.from(files[exampleFile]),
  })
  await expect(button('Capture five frames')).toBeEnabled()
  await button('Capture five frames').click()
  await page.getByLabel('Shelf position in the image').selectOption('right')
  await button('Confirm order and position').click()
  await button('2 endpoints').click()
  await expect(button('Download review ZIP')).toBeDisabled()
  await page.getByRole('checkbox', { name: /permission to export/ }).check()
  const receipt = await page.locator('.lab-packet summary .mono').innerText()
  const clipPacket = unzipSync(
    await download(button('Download review ZIP'), 'Sightline-ends-' + receipt + '.zip'),
  )
  assert.deepEqual(Object.keys(clipPacket).sort(), ['1.png', '2.png', 'read.txt'])
  const cue = new TextDecoder().decode(clipPacket['read.txt'])
  assert.ok(cue.includes(receipt) && !cue.includes('private-control'))
  await button('Clear files').click()
  assert.equal(requests.length, beforeClip, 'Network activity during private video processing')
  await link('Follow a product').click()
  await expect(page.locator('.track-examples img')).toHaveJSProperty('naturalWidth', 480)
  const beforeTracking = requests.length
  await page.getByLabel('Select product video').setInputFiles({
    name: 'private-tracker.mp4',
    mimeType: 'video/mp4',
    buffer: Buffer.from(files[exampleFile]),
  })
  await expect(button('Track this detail')).toBeEnabled()
  for (const [field, value] of Object.entries({ Width: 12, Height: 11, Left: 190, Top: 54 })) {
    const editor = page.getByRole('spinbutton', { name: field, exact: true })
    await editor.fill(String(value))
    await editor.press('Tab')
  }
  await button('Track this detail').click()
  await expect(page.locator('.track-outcome h2')).toHaveText('64 of 67 matched', { timeout: 45000 })
  await button('Inspect crops').click()
  await expect(button('Download picture ZIP')).toBeDisabled()
  await page.locator('.track-share input').check()
  const productCheck = await page.locator('.track-clean .mono').innerText()
  const productZip = unzipSync(
    await download(button('Download picture ZIP'), 'Sightline-pictures-' + productCheck + '.zip'),
  )
  assert.equal(Object.keys(productZip).length, 6)
  assert.ok(!new TextDecoder().decode(productZip['read.txt']).includes('private-tracker'))
  await button('Clear video').click()
  await expect(button('Open local video')).toBeEnabled()
  assert.equal(requests.length, beforeTracking, 'Network activity during product selection or export')
  assert.deepEqual(getTransfers(), new Set([exampleFile]))
  const packBinary = bundle.files['/api/reader.wasm'].file
  const reads = () => requests.filter((r) => r.name === packBinary).length
  await page.goto(url + '#/actions?study=packs')
  await expect(page.locator('.pack-photo img')).toBeVisible()
  assert.equal(reads(), 0)
  const damaged = Buffer.from(files[packBinary])
  damaged[damaged.length - 1] ^= 1
  await page.route(
    url + packBinary,
    (route) => route.fulfill({ contentType: 'application/wasm', body: damaged }),
    { times: 1 },
  )
  await button('Read sample label').click()
  await expect(page.getByText(/Could not load the local scanner/)).toBeVisible()
  await expect(button('Confirm digits')).toHaveCount(0)
  await page.locator('.pack-entry input').fill('9520000000011')
  await button('Check').click()
  await expect(page.locator('.pack-confirm b')).toHaveText('9520000000011')
  await button('Go back').click()
  assert.equal(reads(), 0)
  for (const code of ['9520000000011', '9520000000028']) {
    await button('Read sample label').click()
    await expect(page.locator('.pack-confirm b')).toHaveText(code)
    assert.equal(reads(), 1)
    await button('Confirm digits').click()
    if (code.endsWith('11')) await button('Check again').click()
  }
  await expect(page.locator('.pack-receipt')).toHaveAttribute('data-state', 'conflict')
  // A static deployment gets only counts for the annotated retailer studies.
  // The separate CC BY workbench crop is fetched only on demand.
  const atMotion = requests.length
  await page.goto(url + '#/shopper?view=evidence&study=motion&test=filter')
  await expect(page.locator('.mr-study .mr-grid tbody tr')).toHaveCount(4)
  const publicCounts = JSON.parse(await download(button('Study counts'), 'Sightline-triage.json'))
  assert.equal(publicCounts.schema, 'sightline-triage/1')
  assert.equal(publicCounts.budget.parts, 131)
  assert.equal(publicCounts.methods.gate.offers, publicCounts.methods.matched.offers)
  await page.goto(url + '#/shopper?view=counts')
  await expect(page.locator('.vp-totals tfoot td')).toHaveText(['14', '14'])
  await expect(page.getByRole('slider')).toHaveCount(0)
  await button('Visit details').click()
  const totals = JSON.parse(await download(button('Counts JSON'), 'Sightline-visit-counts.json'))
  assert.equal(totals.total, 14)
  assert.equal(requests.length, atMotion, 'Unexpected request for grouped data')
  const table = bundle.files['/api/interactions/table.mp4'].file
  assert.equal(requests.filter((r) => r.name === table).length, 0)
  await page.goto(url + '#/shopper?view=evidence&study=workcell')
  await expect(page.locator('.wc-picture')).toHaveAttribute('data-ready', 'ready')
  await expect(page.locator('.wc-current b')).toHaveText(['Plate', 'Tray side'])
  assert.deepEqual(
    requests.slice(atMotion).map((r) => r.name),
    [table],
  )
  const atShelf = requests.length
  await page.goto(url + '#/shopper?view=evidence&study=shelf')
  await expect(page.locator('.sr-code b')).toHaveText('NY')
  await button('Show the middle pictures').click()
  await expect(page.locator('.sr-code b')).toHaveText('OY')
  await expect(page.locator('.sr-load strong')).toHaveText('−111.1 g')
  await button('Earlier interval').click()
  await expect(page.locator('.sr-code b')).toHaveText('NY')
  await expect(page.locator('.sr-load strong')).toHaveText('−0.2 g')
  const shelfStudy = JSON.parse(await download(button('Study data'), 'Sightline-shelf-scale.json'))
  const shelfPictures = Object.values(shelfStudy.cases).flatMap(({ pictures }) =>
    pictures.map(({ file }) => bundle.files['/api/interactions/' + file].file),
  )
  assert.equal(shelfPictures.length, 10)
  assert.deepEqual(
    requests
      .slice(atShelf)
      .map((r) => r.name)
      .sort(),
    shelfPictures.sort(),
  )
  assert.deepEqual(await context.cookies(), [])
  assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0)
  assert.deepEqual(await page.evaluate(() => indexedDB.databases()), [])
  await context.close()
  assert.deepEqual(errors, [])
  console.log(
    `PASS: ${coldBytes} cold bytes, example report, model switch, 8 previews, QR calibration, 8 replies, 156-photo comparison, private guide, downloads, two video seeks, moved products, location markers, transfer, can, product comparisons, two cameras, visit replay, private action and product ZIPs, on-demand barcode reader, matched clip budgets, two counts, workbench crop, shelf sequence and sensor, no API or external requests.`,
  )
} catch (error) {
  if (errors.length) console.error(errors.slice(0, 5))
  throw error
} finally {
  server.close()
  await browser.close()
}

/** Verify the file:// survey in an offline browser. All inputs are synthetic. */
import { chromium, expect } from '@playwright/test'
import { existsSync, mkdirSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import { resolve } from 'node:path'
import assert from 'node:assert/strict'

const file = resolve(process.argv[2] ?? 'release/Sightline.html')
const out = resolve(process.argv[3] ?? '.local/check-portable-photos')
mkdirSync(out, { recursive: true })
const channel =
  process.env.PLAYWRIGHT_CHANNEL ??
  (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined)
const browser = await chromium.launch({ channel })
try {
  const context = await browser.newContext({
    offline: true,
    viewport: { width: 1440, height: 940 },
    acceptDownloads: true,
  })
  const page = await context.newPage()
  // Exercise both copy paths without touching the user's clipboard.
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'clipboard', {
      value: {
        writeText: async (value) => {
          if (window.testDenied) throw new Error('Unavailable')
          window.testPrompt = value
        },
      },
    })
  })
  page.setDefaultTimeout(12000)
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (m) => {
    if (m.type() === 'error') errors.push(m.text().slice(0, 300))
  })
  page.on('request', (r) => {
    if (/^https?:/.test(r.url())) errors.push('Unexpected network request')
  })
  const btn = (name) => page.getByRole('button', { name, exact: true })
  const input = page.getByLabel('Choose photos')
  const reply = page.getByLabel('Photo answer')
  const link = page.getByRole('link', { name: 'Download marked photo' })
  const photo = page.locator('dialog')
  const capture = async (name) => {
    await page.evaluate(() => document.fonts.ready)
    await page.screenshot({ path: resolve(out, name + '.png') })
  }
  const size = async (width, height = 760) => {
    await page.setViewportSize({ width, height })
    const overflow = await photo.evaluate((d) =>
      Math.max(
        document.documentElement.scrollWidth - innerWidth,
        d.scrollWidth - d.clientWidth,
        ...Array.from(
          d.querySelectorAll('.dialog-body,.dialog-footer,.setup-grid,.setup-side'),
          (el) => el.scrollWidth - el.clientWidth,
        ),
      ),
    )
    assert.ok(overflow <= 1, 'Dialog content overflows by ' + overflow + ' at width ' + width)
  }
  async function prepare() {
    await page.getByRole('checkbox', { name: /checked this shelf/ }).check()
    await btn('Prepare guide').click()
    await expect(link).toBeVisible()
    const prompt = await page.getByLabel('Photo prompt').inputValue()
    assert.doesNotMatch(prompt, /CHECK_HERE|Staged product|private|Blood orange/i)
    const check = prompt.match(/"check" to "([0-9a-f]{16})"/)?.[1]
    assert.ok(check)
    return check
  }
  async function report() {
    await btn('Review counts').click()
    await expect(btn('Save survey')).toHaveCount(0)
    await expect(page.getByLabel('Survey name')).toHaveCount(0)
    const event = page.waitForEvent('download')
    await photo.getByRole('button', { name: 'Counts JSON', exact: true }).click()
    const receipt = await event
    assert.equal(receipt.suggestedFilename(), 'sightline-photos.json')
    const data = Buffer.concat(await (await receipt.createReadStream()).toArray()).toString('utf8')
    assert.doesNotMatch(
      data,
      /token|filename|image|private|digest|coordinates|corners|check|choice|head|duration/i,
    )
    const r = JSON.parse(data)
    assert.equal(r.method, 'manual')
    assert.equal(r.photos, r.on_shelf + r.off + r.unknown)
    return r
  }
  async function discard() {
    await btn('Close dialog').click()
    await btn('Discard survey').click()
    await expect(photo).toHaveCount(0)
  }
  await page.goto(pathToFileURL(file).href + '#/photos')
  const create = btn('New photo survey')
  await create.press('Enter')
  await expect(photo).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(create).toBeFocused()
  await btn('New photo survey').click()
  await expect(btn('Video clip')).toHaveCount(0)
  await capture('setup')
  await btn('Try a sample photo').click()
  await expect(page.getByPlaceholder('Zone A2')).toHaveValue('Blood orange')
  await capture('sample-grid')
  await btn('Mark shopper').click()
  await expect(photo.getByLabel('Estimator', { exact: true })).toHaveCount(0)
  const original = await prepare()
  await expect(btn('Fill example answer')).toBeVisible()
  await capture('sample-guide')
  await btn('Copy prompt').click()
  await expect(btn('Copied')).toBeVisible()
  assert.equal(
    await page.evaluate(() => window.testPrompt),
    await page.getByLabel('Photo prompt').inputValue(),
  )
  await page.getByRole('button', { name: 'Head box top left' }).press('ArrowDown')
  await expect(link).toHaveCount(0)
  assert.notEqual(await prepare(), original)
  await expect(btn('Fill example answer')).toHaveCount(0)
  await btn('Shelf corners').click()
  await btn('Restore sample marks').click()
  await btn('Mark shopper').click()
  assert.equal(await prepare(), original)
  await btn('Fill example answer').click()
  const sample = JSON.parse(await reply.inputValue())
  assert.equal(sample.check, original)
  const imageEvent = page.waitForEvent('download')
  await link.click()
  const download = await imageEvent
  assert.equal(download.suggestedFilename(), 'survey-1.png')
  const png = Buffer.concat(await (await download.createReadStream()).toArray())
  assert.equal(png.readUInt32BE(0), 0x89504e47)
  assert.equal(png.readUInt32BE(16), 1280)
  assert.equal(png.readUInt32BE(20), 720)
  await download.saveAs(resolve(out, 'sample-marked.png'))
  await btn('Import answer').click()
  await expect(page.locator('.photo-outcome')).toContainText('unverified')
  const sampleCounts = await report()
  assert.match(sampleCounts.model, /Practice/)
  assert.equal(sampleCounts.photos, 1)
  const zone = sample.choice.split('.')[0]
  assert.equal(sampleCounts.zones.find((z) => z.id === zone)?.count ?? sampleCounts[zone], 1)
  await discard()

  await create.click()
  await btn('Try a sample photo').click()
  await btn('Two rows').click()
  await expect(page.getByPlaceholder('Zone A1')).toHaveValue('Upper row')
  await expect(page.getByPlaceholder('Zone B1')).toHaveValue('Lower row')
  await btn('Mark shopper').click()
  const rowCheck = await prepare()
  assert.notEqual(rowCheck, original)
  await btn('Fill example answer').click()
  assert.deepEqual(JSON.parse(await reply.inputValue()), { check: rowCheck, choice: 'A1.head' })
  await btn('Import answer').click()
  await expect(page.locator('.photo-outcome')).toContainText('A1 · Upper row')
  await capture('sample-row-result')
  const rowCounts = await report()
  assert.equal(rowCounts.photos, 1)
  assert.equal(rowCounts.on_shelf, 1)
  assert.equal(rowCounts.zones.length, 2)
  assert.equal(rowCounts.zones.find((z) => z.id === 'A1').count, 1)
  await capture('sample-row-counts')
  await discard()

  // Fresh synthetic shapes exercise the user-supplied file path without any private data.
  async function example(n, width = 640) {
    const data = await page.evaluate(
      ([index, w]) => {
        const canvas = document.createElement('canvas')
        canvas.width = w
        canvas.height = 360
        const c = canvas.getContext('2d')
        c.fillStyle = '#6892ae'
        c.fillRect(0, 0, w, 360)
        c.fillStyle = '#152945'
        c.fillRect(65 + index * 5, 70, 90, 80)
        return canvas.toDataURL('image/png').split(',')[1]
      },
      [n, width],
    )
    return { name: 'private-' + n + '.png', mimeType: 'image/png', buffer: Buffer.from(data, 'base64') }
  }
  await page.setViewportSize({ width: 390, height: 744 })
  await btn('New photo survey').click()
  await capture('mobile-setup')
  const first = await example(1)
  await input.setInputFiles([{ ...first, name: 'wrong.jpg', mimeType: 'image/jpeg' }])
  await page.getByRole('checkbox', { name: /permission to use/ }).check()
  await btn('Set up survey').click()
  await expect(photo.getByRole('alert')).toContainText('content does not match')
  await btn('Choose files').click()
  await input.setInputFiles(Array(101).fill(first))
  await expect(photo.getByRole('alert')).toContainText('up to 100')
  await input.setInputFiles([first, await example(2), first, await example(3, 680), await example(4)])
  await expect(btn('Set up survey')).toBeDisabled()
  await page.getByRole('checkbox', { name: /permission to use/ }).check()
  await btn('Set up survey').click()
  await page.getByPlaceholder('Zone A1').fill('Staged product')
  await btn('Mark shopper').click()
  await expect(btn('Suggest head locally')).toHaveCount(0)
  const firstCheck = await prepare()
  await expect(btn('Fill example answer')).toHaveCount(0)
  // Unlike the rendered picture, this shape-only fixture contains neither marker colour.
  const marks = await link.evaluate(async (anchor) => {
    const image = new Image()
    image.src = anchor.href
    await image.decode()
    const canvas = document.createElement('canvas')
    canvas.width = image.width
    canvas.height = image.height
    const c = canvas.getContext('2d')
    c.drawImage(image, 0, 0)
    const rgba = c.getImageData(0, 0, image.width, image.height).data
    let orange = 0,
      cyan = 0
    for (let i = 0; i < rgba.length; i += 4) {
      const r = rgba[i],
        g = rgba[i + 1],
        b = rgba[i + 2]
      if (r > 230 && g > 160 && g < 190 && b < 35) orange++
      if (r < 35 && g > 180 && b > 180) cyan++
    }
    return { orange, cyan }
  })
  assert.ok(
    marks.orange > 200 && marks.cyan > 200,
    'Missing head or grid marks ' + JSON.stringify(marks),
  )
  await capture('mobile-guide')
  await page.evaluate(() => {
    window.testDenied = true
  })
  await btn('Copy prompt').click()
  await expect(btn('Select Copy on your device')).toBeVisible()
  assert.ok(
    await page
      .getByLabel('Photo prompt')
      .evaluate((t) => t.selectionStart === 0 && t.selectionEnd === t.value.length),
  )
  for (const w of [320, 360, 390, 480, 630, 710, 820, 980, 1160]) await size(w)
  await size(390, 744)
  const firstAnswer = JSON.stringify({ check: firstCheck, choice: 'A1.head' })
  for (const bad of [
    firstAnswer.slice(0, -1) + ',"choice":"off"}',
    firstAnswer.replace('A1.head', 'D4.eyes'),
    firstAnswer.replace(firstCheck, 'mismatch'),
  ]) {
    await reply.fill(bad)
    await btn('Import answer').click()
    await expect(photo.getByRole('alert')).toBeVisible()
  }
  await reply.fill(firstAnswer)
  await btn('Import answer').click()
  await expect(page.locator('.photo-outcome')).toContainText('Staged product')
  await btn('Next unanalysed').click()
  await expect(btn('Shelf corners')).toBeDisabled()
  const secondCheck = await prepare()
  assert.notEqual(firstCheck, secondCheck)
  await reply.fill(firstAnswer)
  await btn('Import answer').click()
  await expect(photo.getByRole('alert')).toContainText('does not match')
  await reply.fill(JSON.stringify({ check: secondCheck, choice: 'unknown.unclear' }))
  await btn('Import answer').click()
  await btn('Next unanalysed').click()
  await expect(photo).toContainText('only count once')
  await btn('Next unanalysed').click()
  await expect(photo).toContainText('Use a new survey')
  await btn('Next unanalysed').click()
  const thirdCheck = await prepare()
  await reply.fill(JSON.stringify({ check: thirdCheck, choice: 'off' }))
  await btn('Import answer').click()
  const counts = await report()
  assert.match(counts.model, /unverified/)
  assert.deepEqual([counts.photos, counts.on_shelf, counts.off, counts.unknown], [3, 1, 1, 1])
  assert.deepEqual(counts.zones[0], { id: 'A1', name: 'Staged product', count: 1 })
  assert.deepEqual(counts.selection, {
    selected: 5,
    duplicate: 1,
    different_size: 1,
    unreadable: 0,
    pending: 0,
  })
  await expect(photo).toContainText('Only 3 of 5')
  await capture('mobile-totals')
  await photo.getByRole('checkbox', { name: /Include shelf setup/ }).check()
  const downloadCounts = photo.getByRole('button', { name: 'Counts JSON', exact: true })
  await expect(downloadCounts).toBeDisabled()
  await page.getByLabel('Shelf and camera').fill('Left wall')
  await page.getByLabel('Layout name').fill('Fruit')
  await page.getByLabel('Start time').fill('2026-10-31T09:00')
  await page.getByLabel('End time').fill('2026-10-31T10:00')
  for (const width of [320, 360, 390, 640, 1280]) await size(width)
  await size(390, 744)
  const again = page.waitForEvent('download')
  await downloadCounts.click()
  const repeat = Buffer.concat(await (await (await again).createReadStream()).toArray())
  const { period, ...basic } = JSON.parse(repeat.toString())
  assert.deepEqual(basic, counts)
  assert.deepEqual(Object.keys(period).sort(), [
    'corners',
    'display',
    'end',
    'height',
    'start',
    'view',
    'width',
  ])
  assert.deepEqual([period.width, period.height, period.corners.length], [640, 360, 4])
  await discard()
  await create.click()
  await input.setInputFiles([await example(5)])
  await page.getByRole('checkbox', { name: /permission to use/ }).check()
  await btn('Set up survey').click()
  await page.getByText('Reuse a survey grid').click()
  const reuse = async (buffer) =>
    page
      .getByLabel('Grid file', { exact: true })
      .setInputFiles({ name: 'counts.json', mimeType: 'application/json', buffer })
  await reuse(Buffer.from(JSON.stringify({ ...basic, period: { ...period, width: 642 } })))
  await expect(photo.getByRole('alert')).toContainText('642 × 360')
  await expect(page.getByPlaceholder('Zone A1')).toHaveValue('')
  await reuse(repeat)
  await expect(photo).toContainText('Loaded Left wall')
  await expect(page.getByPlaceholder('Zone A1')).toHaveValue('Staged product')
  await btn('Mark shopper').press('Enter')
  await expect(btn('Shopper')).toBeFocused()
  const importedCheck = await prepare()
  await reply.fill(JSON.stringify({ check: importedCheck, choice: 'A1.head' }))
  await btn('Import answer').click()
  await btn('Review counts').click()
  await expect(page.getByLabel('Layout name')).toHaveValue('Fruit')
  await expect(page.getByLabel('Start time')).toHaveValue('')
  await expect(page.getByLabel('End time')).toHaveValue('')
  await expect(downloadCounts).toBeDisabled()
  await discard()
  await btn('New photo survey').click()
  await expect(btn('Try a sample photo')).toBeVisible()
  await expect(btn('Set up survey')).toHaveCount(0)
  assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0)
  assert.deepEqual(await context.cookies(), [])
  assert.deepEqual(errors, [])
  console.log(
    'PASS: standalone practice, calibration, marked image, JSON checks, file exclusions, aggregate download, mobile and offline operation.',
  )
} finally {
  await browser.close()
}

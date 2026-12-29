// node scripts/check-tracker.mjs [Sightline.html] [output directory]
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { chromium, expect as baseExpect } from '@playwright/test'
import { strFromU8, unzipSync } from 'fflate'

const root = process.argv[3] ?? '.local/tracker-qa'
mkdirSync(root, { recursive: true })
const url = pathToFileURL(resolve(process.argv[2] ?? 'release/Sightline.html')).href
const browser = await chromium.launch({
  channel:
    process.env.PLAYWRIGHT_CHANNEL ??
    (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined),
})
const desktop = { width: 1366, height: 900 }
const tiny = { width: 320, height: 568 }
const context = await browser.newContext({ offline: true, serviceWorkers: 'block', viewport: desktop })
const page = await context.newPage()
const timeout = 90_000
const expect = baseExpect.configure({ timeout })
page.setDefaultTimeout(timeout)
const issues = []
const downloads = []
context.on('request', (r) => {
  if (/^https?:/i.test(r.url())) issues.push('external request')
})
page.on('websocket', () => issues.push('websocket'))
page.on('pageerror', (e) => issues.push(e.message))
page.on('console', (msg) => {
  if (msg.type() === 'error') issues.push(msg.text().slice(0, 200))
})
page.on('download', (file) => downloads.push(file.suggestedFilename()))

const button = (name) => page.getByRole('button', { name, exact: true })
const field = (name) => page.getByRole('spinbutton', { name, exact: true })
const methods = { motion: 'Track the label', even: 'Even spacing' }
const choose = (group, method) =>
  page.getByRole('group', { name: group }).getByRole('button', { name: methods[method] })
const error = page.getByRole('alert')
const dialog = page.getByRole('dialog')
const selector = page.getByRole('group', { name: 'Product selection' })
const file = page.getByLabel('Select product video')
const track = button('Track this detail')
const position = page.getByRole('slider', { name: 'Clip sample' })
const picture = page.locator('.track-review .track-image img')
const mark = page.locator('.track-review .track-box')
const permission = page.getByRole('checkbox', { name: /permission to export/ })
const zip = button('Download picture ZIP')
const reply = page.getByLabel('Product reader reply')
const digest = (bytes) => createHash('sha256').update(bytes).digest('hex')
const clipRows = JSON.parse(readFileSync('docs/clip-results.json', 'utf8')).rows
const replay = page.getByRole('region', { name: 'Recorded Astra reply' })
async function checkRecording(scene, method) {
  const recorded = clipRows.find((r) => r.scene === scene && r.method === method)
  const check = await page.locator('.track-clean .mono').innerText()
  if (check === recorded.check) {
    await expect(replay.locator('code')).toHaveText(recorded.reply)
    await expect(page.locator('.track-clean .track-thumbs b')).toHaveCount(
      recorded.choice === 'unknown' ? 0 : 1,
    )
    console.log('Matching archived crops and reply', scene, method)
  } else {
    await expect(replay).toHaveCount(0)
    await expect(page.locator('.track-clean')).toContainText('No exact match')
    assert.ok(
      !process.env.SIGHTLINE_REQUIRE_RECORDINGS,
      'Browser selection or encoding differs from the archival machine',
    )
  }
  await expect(page.locator('.lab-record h2')).toHaveText('0 of 2 manual replies')
}
const visible = (locator) => expect(locator).toBeInViewport({ ratio: 0.95 })
const checkLayout = async (name) => {
  const [width, full] = await page.evaluate(() => [innerWidth, document.documentElement.scrollWidth])
  assert.equal(full, width, 'Horizontal overflow in ' + name)
  await page.screenshot({ path: resolve(root, name + '.png'), fullPage: true })
}
const download = async (control) => {
  const [result] = await Promise.all([page.waitForEvent('download'), control.click()])
  assert.equal(await result.failure(), null)
  return result
}
const box = async (values) => {
  for (const [i, name] of ['Left', 'Top', 'Width', 'Height'].entries()) {
    await expect(field(name)).toHaveValue(String(values[i]))
  }
}
const change = async (name, value) => {
  await field(name).fill(String(value))
  await field(name).press('Enter')
}
const cleared = async () => {
  await expect(button('Open local video')).toBeEnabled()
  await expect(file).toHaveValue('')
  await expect(
    page.locator('.track-root video, .track-image, .track-clean, .track-root textarea'),
  ).toHaveCount(0)
  await expect(error).toHaveCount(0)
  await page.waitForFunction(() => window.liveMedia.size === 0)
  assert.ok(
    await page.evaluate(() => window.decoders.every((v) => v.paused && !v.src && !v.isConnected)),
  )
}

async function localControls() {
  await page.setViewportSize(tiny)
  await checkLayout('start-small')
  const [chooser] = await Promise.all([
    page.waitForEvent('filechooser'),
    button('Open local video').click(),
  ])
  const name = 'private-operator.mp4'
  await chooser.setFiles({
    name,
    mimeType: 'video/mp4',
    buffer: Buffer.from('#EXTM3U\nhttps://example.invalid/clip'),
  })
  await expect(error).toContainText('decodable')
  await expect(file).toHaveValue('')
  await file.setInputFiles({
    name,
    mimeType: 'video/mp4',
    buffer: readFileSync('demo/transfer/route-AB.mp4'),
  })
  await expect(selector.locator('img')).toHaveJSProperty('naturalWidth', 1280)
  await visible(selector)
  await expect(page.locator('.track-root')).not.toContainText(name)
  await selector.press('ArrowLeft')
  await selector.press('Shift+ArrowDown')
  await box([148, 79, 23, 24])
  await change('Width', 1)
  await expect(field('Width')).toHaveValue('8')
  await button('Reset box').click()
  await box([149, 79, 23, 23])
  await selector.scrollIntoViewIfNeeded()
  const rect = await selector.boundingBox()
  const move = (x, y) => page.mouse.move(rect.x + x * rect.width, rect.y + y * rect.height)
  await move(0.25, 0.25)
  await page.mouse.down()
  await move(0.5, 0.5)
  await page.mouse.up()
  await box([80, 45, 80, 45])
  await selector.click({ position: { x: rect.width / 2, y: rect.height / 2 } })
  await expect(field('Left')).toHaveValue('120')
  for (const [k, v] of Object.entries({ Width: 12, Height: 11, Left: 190, Top: 54 })) await change(k, v)
  await box([190, 54, 12, 11])
  await checkLayout('detail-small')
  await track.click()
  await visible(button('Cancel analysis'))
  await expect(track).toBeDisabled()
  await button('Cancel analysis').click()
  await expect(track).toBeEnabled()
  await expect(error).toHaveCount(0)
  await box([190, 54, 12, 11])
  await page.waitForFunction(
    () => ![...window.liveMedia.values()].some((b) => b.type.startsWith('video/')),
  )
  await track.click()
  await expect(position).toHaveAttribute('max', '67')
  await visible(button('Marker'))
  await button('Change detail').click()
  await box([190, 54, 12, 11])
  await button('Clear video').click()
  await cleared()
}

// Re-crop the high resolution pictures from the comparison strip without using
// any application helpers. Store the sample index and the digest of each PNG.
async function selected(method, area) {
  await choose('Picture selection', method).click()
  const thumbs = page.locator('.track-five .track-thumbs img')
  await expect(thumbs).toHaveCount(5)
  const list = await thumbs.evaluateAll(
    async (images, [x, y, w, h]) =>
      Promise.all(
        images.map(async (img) => {
          await img.decode()
          if (img.naturalWidth !== 1280 || img.naturalHeight !== 720)
            throw Error('Low resolution selection')
          const time = parseFloat(img.nextElementSibling.lastChild.textContent)
          const index = Math.round(time * 12)
          if (Math.abs(time - index / 12) > 0.00051) throw Error('Unexpected sample time')
          const canvas = document.createElement('canvas')
          canvas.width = w
          canvas.height = h
          canvas.getContext('2d', { alpha: false }).drawImage(img, x, y, w, h, 0, 0, w, h)
          const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/png'))
          return [index, await window.pngDigest(blob)]
        }),
      ),
    area,
  )
  const indices = list.map(([i]) => i)
  assert.equal(indices[0], 0)
  assert.equal(indices.at(-1), 66)
  assert.deepEqual(
    indices,
    [...new Set(indices)].sort((a, b) => a - b),
  )
  if (method === 'even') assert.deepEqual(indices, [0, 17, 33, 50, 66])
  return list
}

async function reviewTrack(route) {
  await button(route === 'AA' ? 'Out and back' : 'Move A → B').click()
  await box([190, 54, 12, 11])
  await track.click()
  await expect(position).toHaveAttribute('max', '67')
  await visible(button('Marker'))
  await expect(button('Marker')).toHaveAttribute('aria-pressed', 'false')
  await expect(mark).toHaveCount(0)
  await expect(picture).toHaveJSProperty('naturalWidth', 1280)
  await expect(button('Largest shift')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.track-five .track-thumbs [aria-pressed=true]')).toHaveCount(1)
  await checkLayout(route + '-track')
  await button('Marker').click()
  await expect(mark).toBeVisible()
  await button('Start').click()
  await expect(position).toHaveValue('1')
  await expect(button('Previous sample')).toBeDisabled()
  await button('Next sample').click()
  await expect(position).toHaveValue('2')
  await position.press('End')
  await expect(button('Next sample')).toBeDisabled()
  await expect(page.locator('.track-displacement')).toContainText(
    route === 'AA' ? 'At start position' : '41 px down',
  )
  if (route === 'AB') {
    await button('First gap').click()
    await visible(picture)
    await expect(mark).toHaveCount(0)
    await expect(page.locator('.track-displacement')).toHaveAttribute('data-gap', 'true')
  } else {
    await expect(button('First gap')).toHaveCount(0)
    await expect(page.locator('.track-outcome')).toContainText('All samples matched')
  }
  await button('Last sample').click()
  await visible(picture)
  await expect(mark).toBeVisible()
  await button('Marker').click()
  await button('Show picture 2').click()
  await visible(picture)
  await expect(button('Show picture 2')).toHaveAttribute('aria-pressed', 'true')
  const padding = page.getByRole('slider', { name: 'Crop padding' })
  await expect(padding).toHaveValue('29')
  const area = await page
    .locator('.track-area .track-box')
    .evaluate((el) =>
      ['left', 'top', 'width', 'height'].map((key, i) =>
        Math.round((parseFloat(el.style[key]) * (i % 2 ? 720 : 1280)) / 100),
      ),
    )
  const motion = await selected('motion', area)
  const even = await selected('even', area)
  assert.notDeepEqual(motion, even)
  await choose('Picture selection', 'motion').click()
  await button('Inspect crops').click()
  await expect(permission).toBeEnabled()
  await visible(button('Back to track'))
  await checkLayout(route + '-crops')
  return { area, motion, even }
}

// Hold one read until the operator revokes permission. The next, authorised
// export must be the only download from this set.
async function revokeWhileSaving() {
  await page.evaluate(() => {
    const read = Blob.prototype.arrayBuffer
    Blob.prototype.arrayBuffer = async function () {
      if (this.type === 'image/png') {
        Blob.prototype.arrayBuffer = read
        await new Promise((resume) => {
          window.resumeRead = resume
        })
      }
      return read.call(this)
    }
  })
  await permission.check()
  await zip.click()
  await page.waitForFunction(() => !!window.resumeRead)
  await permission.uncheck()
  await page.evaluate(() => window.resumeRead())
  await expect(zip).toBeDisabled()
}

async function exportPictures(route, method, data) {
  await choose('Review pictures', method).click()
  await expect(permission).toBeEnabled()
  await expect(permission).not.toBeChecked()
  await expect(zip).toBeDisabled()
  const check = await page.locator('.track-clean .mono').innerText()
  assert.match(check, /^[a-f0-9]{16}$/)
  await checkRecording(route, method)
  await button('Enlarge crop 1').click()
  await visible(page.locator('.track-enlarge img'))
  await button('Close enlargement').click()
  await expect(button('Enlarge crop 1')).toBeFocused()
  await visible(button('Enlarge crop 1'))
  if (route === 'AA' && method === 'motion') await revokeWhileSaving()
  const shown = await page
    .locator('.track-clean .track-thumbs img')
    .evaluateAll((images) =>
      Promise.all(images.map((img) => window.pngDigest(window.liveMedia.get(img.src)))),
    )
  await permission.check()
  const result = await download(zip)
  assert.equal(result.suggestedFilename(), 'Sightline-pictures-' + check + '.zip')
  const bytes = readFileSync(await result.path())
  const files = unzipSync(bytes)
  assert.deepEqual(Object.keys(files).sort(), ['1.png', '2.png', '3.png', '4.png', '5.png', 'read.txt'])
  const prompt = strFromU8(files['read.txt'])
  assert.equal(prompt, await page.locator('.track-clean pre').textContent())
  assert.ok(prompt.includes(check) && prompt.includes('same fixed crop'))
  assert.doesNotMatch(
    prompt,
    /private-operator|\.mp4|\.webm|motion|even spacing|timestamp|route-|blob:/i,
  )
  const [x, y, w, h] = data.area
  assert.ok(
    prompt.includes('x = ' + (760 - x) + ' to ' + (807 - x) + ', y = ' + (216 - y) + ' to ' + (259 - y)),
  )
  assert.ok(prompt.includes(w + ' by ' + h + ' pixels'))
  for (const [i, [index, hash]] of data[method].entries()) {
    const png = Buffer.from(files[i + 1 + '.png'])
    assert.equal(png.readUInt32BE(0), 0x89504e47)
    assert.equal(png.readUInt32BE(16), w)
    assert.equal(png.readUInt32BE(20), h)
    assert.equal(digest(png), shown[i], 'Export differs from preview ' + (i + 1))
    assert.equal(shown[i], hash, 'Preview differs from source sample ' + index)
    for (let p = 8; p < png.length; p += png.readUInt32BE(p) + 12) {
      assert.ok(!['eXIf', 'tEXt', 'iTXt', 'zTXt'].includes(png.toString('ascii', p + 4, p + 8)))
    }
  }
  const text = prompt.split('\n\nReturn only one JSON')[0]
  const binding = ['sightline-print-shift/1', text, method, data.area, [760, 216, 48, 44], data[method]]
  assert.equal(check, digest(JSON.stringify(binding)).slice(0, 16))
  const path = resolve(root, route + '-' + method + '.zip')
  await result.saveAs(path)
  assert.equal(digest(readFileSync(path)), digest(bytes))
  console.log(
    route,
    method,
    check,
    w + '×' + h,
    data[method].map(([i]) => i),
  )
  return check
}

async function replies(route, checks, data) {
  const accept = async (check, choice) => {
    await reply.fill(JSON.stringify({ check, choice }))
    await button('Check and import reply').click()
  }
  await reply.fill('{"choice":')
  await page.getByRole('link', { name: 'Hand movement', exact: true }).click()
  await expect(dialog).toContainText('Discard unsaved')
  await button('Cancel').click()
  await expect(reply).toHaveValue('{"choice":')
  await button('Check and import reply').click()
  await expect(error).toContainText('one JSON object')
  await accept(checks.motion, 'unknown')
  await expect(error).toContainText('different selection')
  await expect(page.locator('.lab-record h2')).toHaveText('0 of 2 manual replies')
  await accept(checks.even, 'unknown')
  await expect(page.locator('.lab-result')).toContainText('Unverified reply')
  await button('Remove reply').click()
  await button('Discard').click()
  await expect(reply).toHaveValue('')
  await accept(checks.even, 'unknown')
  await choose('Review pictures', 'motion').click()
  const choice = route === 'AA' ? 'back3' : 'elsewhere5'
  await accept(checks.motion, choice)
  await expect(page.locator('.lab-record h2')).toHaveText('2 of 2 manual replies')
  await button('Back to track').click()
  await expect(dialog).toContainText('Discard unsaved')
  await button('Cancel').click()
  const result = await download(button('Save counts JSON'))
  assert.equal(result.suggestedFilename(), 'Sightline-print-counts.json')
  const counts = JSON.parse(readFileSync(await result.path(), 'utf8'))
  const { observed, missing, ambiguous } = counts.matches
  assert.ok(observed >= 57 && observed + missing + ambiguous === 67)
  assert.equal(observed === 67, route === 'AA')
  assert.deepEqual(counts, {
    schema: 'sightline-print-shift/1',
    source: 'local image matching',
    samples: 67,
    matches: { observed, missing, ambiguous, untextured: 0 },
    review: 'unverified manual import',
    answers: [
      { method: 'motion', choice },
      { method: 'even', choice: 'unknown' },
    ],
    shared_samples: data.motion.filter(([i]) => data.even.some(([j]) => i === j)).length,
  })
  await button('Clear video').click()
  await expect(dialog).toContainText('Check that the counts file was saved')
  await button('Discard').click()
  await cleared()
}

try {
  await page.goto(url + '#/actions?study=track')
  await button('Open local video').waitFor()
  await page.evaluate(() => {
    // Observe local images and detached decoders without fetching any blob URLs.
    const create = URL.createObjectURL.bind(URL)
    const revoke = URL.revokeObjectURL.bind(URL)
    window.liveMedia = new Map()
    window.decoders = []
    URL.createObjectURL = (blob) => {
      const url = create(blob)
      if (blob.type === 'image/png' || blob.type.startsWith('video/')) window.liveMedia.set(url, blob)
      return url
    }
    URL.revokeObjectURL = (url) => {
      window.liveMedia.delete(url)
      revoke(url)
    }
    const make = document.createElement.bind(document)
    document.createElement = (tag, ...args) => {
      const node = make(tag, ...args)
      if (tag === 'video') window.decoders.push(node)
      return node
    }
    window.pngDigest = async (blob) =>
      Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', await blob.arrayBuffer())), (b) =>
        b.toString(16).padStart(2, '0'),
      ).join('')
  })
  await localControls()
  await page.setViewportSize(desktop)
  await button('Three reaches').click()
  await box([190, 54, 12, 11])
  await track.click()
  await expect(position).toHaveAttribute('max', '199')
  await expect(button('Largest shift')).toContainText('13.250')
  await checkLayout('cycle-track')
  await button('Inspect crops').click()
  for (const method of ['motion', 'even']) {
    await choose('Review pictures', method).click()
    await checkRecording('third', method)
    await expect(permission).not.toBeChecked()
    await checkLayout('cycle-' + method)
  }
  await button('Back to track').click()
  await page.getByRole('slider', { name: 'Crop padding' }).press('ArrowRight')
  await button('Inspect crops').click()
  await expect(page.locator('.track-clean')).toContainText('No exact match')
  await expect(replay).toHaveCount(0)
  await button('Clear video').click()
  await cleared()
  const checks = []
  for (const route of ['AA', 'AB']) {
    await page.setViewportSize(route === 'AA' ? tiny : desktop)
    const data = await reviewTrack(route)
    const motion = await exportPictures(route, 'motion', data)
    const even = await exportPictures(route, 'even', data)
    checks.push(motion, even)
    await replies(route, { motion, even }, data)
  }
  assert.equal(new Set(checks).size, 4)
  assert.deepEqual(
    downloads,
    checks.flatMap((check, i) => [
      'Sightline-pictures-' + check + '.zip',
      ...(i % 2 ? ['Sightline-print-counts.json'] : []),
    ]),
  )
  assert.deepEqual(issues, [])
  console.log(
    'Offline track lab · local selection, cancellation, three routes, recorded reply checks, four ZIPs, 20 exact crops, permissions, unverified replies, counts and cleanup verified',
  )
} finally {
  await browser.close()
}

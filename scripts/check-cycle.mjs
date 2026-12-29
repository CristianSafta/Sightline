// node scripts/check-cycle.mjs [encode folder] [private output subfolder] [Sightline.html]
import { chromium, expect as base } from '@playwright/test'
import { resolve, relative, isAbsolute } from 'node:path'
import { pathToFileURL } from 'node:url'
import { mkdirSync, readFileSync, writeFileSync, existsSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { unzipSync, strFromU8 } from 'fflate'
import assert from 'node:assert/strict'

const root = resolve('.local/cycle')
const clips = resolve(root, process.argv[2] ?? '1280-crf32-gop67')
const capture = process.argv[3] !== '--check'
const out = resolve(clips, process.argv[3] ?? 'operator')
for (const dir of [clips, out])
  assert.ok(!relative(root, dir).startsWith('..') && !isAbsolute(relative(root, dir)))
if (capture) mkdirSync(out, { recursive: true })
const sha = (b) => createHash('sha256').update(b).digest('hex')
const save = (name, data) =>
  capture && writeFileSync(resolve(out, name), JSON.stringify(data, null, 2) + '\n', { flag: 'wx' })
const browser = await chromium.launch({
  channel:
    process.env.PLAYWRIGHT_CHANNEL ??
    (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined),
})
const page = await browser.newPage({
  offline: true,
  serviceWorkers: 'block',
  viewport: { width: 1366, height: 900 },
})
const timeout = 90000
const expect = base.configure({ timeout })
page.setDefaultTimeout(timeout)
const issues = []
page.on('pageerror', (e) => issues.push(e.message))
page.on('request', (r) => {
  if (/^https?:/i.test(r.url())) issues.push('external request')
})
const button = (name) => page.getByRole('button', { name, exact: true })
const choice = async (group, id) =>
  page
    .getByRole('group', { name: group })
    .getByRole('button', { name: id === 'motion' ? 'Track the label' : 'Even spacing' })
    .click()
const chooseFile = page.getByLabel('Select product video')
const permission = page.getByRole('checkbox', { name: /permission to export/ })
const sample = page.getByRole('slider', { name: 'Clip sample' })
const elapsed = (start) => Math.round(performance.now() - start)
const methods = ['motion', 'even']
const download = async (name) => {
  const [file] = await Promise.all([page.waitForEvent('download'), button(name).click()])
  assert.equal(await file.failure(), null)
  return file
}
async function observe() {
  await page.evaluate(() => {
    const draw = CanvasRenderingContext2D.prototype.drawImage
    window.hash = async (bytes) =>
      Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)), (b) =>
        b.toString(16).padStart(2, '0'),
      ).join('')
    window.snapshot = async (ctx, frame) => {
      const { width, height } = ctx.canvas
      const us = frame.timestamp
      const pixels = ctx.getImageData(0, 0, width, height).data
      return { us, width, height, rgba: await window.hash(pixels) }
    }
    // Observe only the frames which actually reach the application's analysis and review canvases.
    window.measured = []
    CanvasRenderingContext2D.prototype.drawImage = function (src, ...args) {
      const result = draw.call(this, src, ...args)
      if (src instanceof VideoFrame) window.measured.push(window.snapshot(this, src))
      return result
    }
    window.drawReference = draw
    document.addEventListener(
      'change',
      (e) => {
        if (e.target.type === 'file' && e.target.files.length) window.fixture = e.target.files[0]
      },
      true,
    )
  })
}
async function reference(meta, frames) {
  return page.evaluate(
    async ({ meta, frames }) => {
      const data = new Uint8Array(await window.fixture.arrayBuffer())
      if ((await window.hash(data)) !== meta.sha256) throw Error('The operator file changed')
      const pending = [],
        errors = [],
        timestamps = [],
        canvases = new Map()
      const decoder = new VideoDecoder({
        error: (e) => errors.push(e.message),
        output: (frame) => {
          try {
            const n = Math.round((frame.timestamp * meta.fps) / 1e6)
            timestamps.push(n)
            for (const [w, h] of [
              [320, 180],
              [meta.reviewWidth, meta.reviewHeight],
            ]) {
              if (n % 2 || (w > 320 && !frames.includes(n))) continue
              if (!canvases.has(w)) {
                const canvas = document.createElement('canvas')
                canvas.width = w
                canvas.height = h
                const ctx = canvas.getContext('2d', { alpha: false, willReadFrequently: true })
                ctx.imageSmoothingQuality = 'high'
                canvases.set(w, ctx)
              }
              const ctx = canvases.get(w)
              window.drawReference.call(ctx, frame, 0, 0, w, h)
              pending.push(window.snapshot(ctx, frame))
            }
          } finally {
            frame.close()
          }
        },
      })
      decoder.configure({
        codec: meta.codec,
        codedWidth: meta.width,
        codedHeight: meta.height,
        hardwareAcceleration: 'prefer-software',
        description: Uint8Array.from(atob(meta.description), (c) => c.charCodeAt(0)),
      })
      for (const [n, pos, length, key] of meta.chunks) {
        decoder.decode(
          new EncodedVideoChunk({
            type: key ? 'key' : 'delta',
            timestamp: Math.round((n * 1e6) / meta.fps),
            duration: Math.round(1e6 / meta.fps),
            data: data.subarray(pos, pos + length),
          }),
        )
      }
      await decoder.flush()
      decoder.close()
      if (errors.length) throw Error(errors.join(', '))
      if (timestamps.length !== meta.frames || timestamps.some((n, i) => n !== i))
        throw Error('Non-sequential reference')
      return Promise.all(pending)
    },
    { meta, frames },
  )
}
async function expectedPictures(method, area, meta) {
  await choice('Picture selection', method)
  const thumbnails = page.locator('.track-five .track-thumbs img')
  await expect(thumbnails).toHaveCount(5)
  const expected = await thumbnails.evaluateAll(
    async (images, { area, meta }) =>
      Promise.all(
        images.map(async (img, i) => {
          await img.decode()
          const seconds = Number.parseFloat(img.nextElementSibling.lastChild.textContent)
          const frame = Math.round(seconds * meta.fps)
          if (frame % 2 || Math.abs(frame / meta.fps - seconds) > 0.00051)
            throw Error('Unexpected thumbnail time')
          if (img.naturalWidth !== meta.width || img.naturalHeight !== meta.height)
            throw Error('Unexpected review resolution')
          const [x, y, w, h] = area
          const canvas = document.createElement('canvas')
          canvas.width = w
          canvas.height = h
          const ctx = canvas.getContext('2d', { alpha: false })
          ctx.drawImage(img, x, y, w, h, 0, 0, w, h)
          const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/png'))
          return {
            picture: i + 1,
            sample: frame / 2,
            frame,
            seconds: frame / meta.fps,
            original: meta.sequence[frame],
            sha256: await window.hash(await blob.arrayBuffer()),
          }
        }),
      ),
    { area, meta },
  )
  assert.deepEqual(
    expected.map((p) => p.frame),
    [...new Set(expected.map((p) => p.frame))].sort((a, b) => a - b),
  )
  if (method === 'even')
    assert.deepEqual(
      expected.map((p) => p.frame),
      [0, 100, 198, 298, 396],
    )
  return expected
}
async function archive(name, method, pictures, area, meta) {
  await choice('Review pictures', method)
  await expect(permission).toBeEnabled()
  await expect(permission).not.toBeChecked()
  const check = await page.locator('.track-clean .mono').innerText()
  const prompt = await page.locator('.track-clean pre').textContent()
  await permission.check()
  const result = await download('Download picture ZIP')
  assert.equal(result.suggestedFilename(), 'Sightline-pictures-' + check + '.zip')
  const bytes = readFileSync(await result.path())
  const contents = unzipSync(bytes)
  assert.deepEqual(Object.keys(contents).sort(), [
    '1.png',
    '2.png',
    '3.png',
    '4.png',
    '5.png',
    'read.txt',
  ])
  assert.equal(strFromU8(contents['read.txt']), prompt)
  const f = meta.width / 320
  const detail = [190 * f, 54 * f, 12 * f, 11 * f]
  const [x, y, w, h] = area
  const target = [detail[0] - x, detail[1] - y, detail[2], detail[3]]
  assert.ok(
    prompt.includes(
      'x = ' +
        target[0] +
        ' to ' +
        (target[0] + target[2] - 1) +
        ', y = ' +
        target[1] +
        ' to ' +
        (target[1] + target[3] - 1),
    ),
  )
  for (const p of pictures) {
    const img = Buffer.from(contents[p.picture + '.png'])
    assert.equal(img.readUInt32BE(16), w)
    assert.equal(img.readUInt32BE(20), h)
    assert.equal(sha(img), p.sha256)
  }
  const binding = [
    'sightline-print-shift/1',
    prompt.split('\n\nReturn only one JSON')[0],
    method,
    area,
    detail,
    pictures.map((p) => [p.sample, p.sha256]),
  ]
  assert.equal(check, sha(JSON.stringify(binding)).slice(0, 16))
  if (capture) {
    const path = resolve(out, name + '-' + method + '.zip')
    assert.ok(!existsSync(path))
    await result.saveAs(path)
    assert.equal(sha(readFileSync(path)), sha(bytes))
    await page.locator('.track-clean').screenshot({ path: resolve(out, name + '-' + method + '.png') })
  }
  const choices = Array.from(prompt.split('"choice" to one of ')[1].matchAll(/"([^"]+)"/g), (m) => m[1])
  console.log(
    name,
    method,
    check,
    area,
    pictures.map((p) => p.frame),
    pictures.map((p) => p.original),
    bytes.length,
  )
  return { check, area, target, choices, pictures, bytes: bytes.length, sha256: sha(bytes) }
}
async function run(story) {
  const name = 'A-' + story
  const meta = JSON.parse(readFileSync(resolve(clips, name + '.json'), 'utf8'))
  const start = performance.now()
  await chooseFile.setInputFiles(resolve(clips, name + '.mp4'))
  await expect(page.locator('.track-draw img')).toHaveJSProperty('naturalWidth', meta.width)
  const openMs = elapsed(start)
  for (const [key, value] of Object.entries({ Width: 12, Height: 11, Left: 190, Top: 54 })) {
    const f = page.getByRole('spinbutton', { name: key })
    await f.fill(String(value))
    await f.press('Enter')
    await expect(f).toHaveValue(String(value))
  }
  const preview = await page.evaluate(async () => {
    const preview = await Promise.all(window.measured)
    window.measured = []
    return preview
  })
  const t0 = performance.now()
  await button('Track this detail').click()
  await sample.or(page.getByRole('alert')).first().waitFor()
  if (await page.getByRole('alert').count()) throw Error(await page.getByRole('alert').innerText())
  const analysisMs = elapsed(t0)
  await expect(sample).toHaveAttribute('max', '199')
  await expect(button('Marker')).toHaveAttribute('aria-pressed', 'false')
  await expect(page.getByRole('slider', { name: 'Crop padding' })).toHaveValue('29')
  const measured = await page.evaluate(async () => {
    const measured = await Promise.all(window.measured)
    window.measured = []
    return measured
  })
  const frameNo = (o) => Math.round((o.us * meta.fps) / 1e6)
  for (const it of measured) assert.ok(Math.abs(it.us - (frameNo(it) * 1e6) / meta.fps) < 1.1)
  const baseline = measured.filter((f) => f.width === 320).slice(0, 199)
  assert.deepEqual(baseline.map(frameNo), [0, 396, ...Array.from({ length: 197 }, (_, i) => 2 * i + 2)])
  assert.deepEqual(preview[0], baseline[0])
  const larger = measured.filter((f) => f.width > 320)
  assert.ok(larger.length >= 5)
  const display = { ...meta, width: larger[0].width, height: larger[0].height }
  console.log(story, 'review width', display.width)
  if (display.width === meta.width) assert.deepEqual(preview[1], larger[0])
  const events = await page.locator('.track-events button').allInnerTexts()
  const area = await page
    .locator('.track-area .track-box')
    .evaluate(
      (el, meta) =>
        ['left', 'top', 'width', 'height'].map((key, i) =>
          Math.round((parseFloat(el.style[key]) * (i % 2 ? meta.height : meta.width)) / 100),
        ),
      display,
    )
  const expected = {}
  for (const method of methods) expected[method] = await expectedPictures(method, area, display)
  for (const p of Object.values(expected).flat()) assert.ok(larger.some((o) => frameNo(o) === p.frame))
  const t1 = performance.now()
  await button('Inspect crops').click()
  await expect(permission).toBeEnabled()
  const prepareMs = elapsed(t1)
  const report = {
    story,
    reviewWidth: display.width,
    sha256: meta.sha256,
    bytes: meta.bytes,
    openMs,
    analysisMs,
    prepareMs,
    events,
    area,
    review: {},
  }
  for (const method of methods)
    report.review[method] = await archive(name, method, expected[method], area, display)
  const counts = await download('Save counts JSON')
  report.counts = JSON.parse(readFileSync(await counts.path(), 'utf8'))
  console.log(name, 'analysis', analysisMs, 'ms', events, report.counts.matches)
  const ref = await reference(
    { ...meta, reviewWidth: display.width, reviewHeight: display.height },
    larger.map(frameNo),
  )
  const actual = [...baseline, ...larger].sort((a, b) => a.width - b.width || a.us - b.us)
  const aligned = actual.map((row) => {
    const frame = frameNo(row),
      source = meta.sequence[frame]
    const target = ref.find((candidate) => frameNo(candidate) === frame && candidate.width === row.width)
    return { ...row, frame, source, reference: target?.rgba, identical: row.rgba === target?.rgba }
  })
  report.reference = {
    samples: baseline.length,
    review: larger.length,
    same: aligned.filter((row) => row.identical).length,
    rows: aligned,
  }
  save(name + '-operator.json', report)
  console.log(name, 'sequential reference exact RGBA', report.reference.same, '/', aligned.length)
  await button('Clear video').click()
  await button('Open local video').waitFor()
  await page.evaluate(() => {
    window.fixture = null
    window.measured = []
  })
  return report
}
try {
  await page.goto(
    pathToFileURL(resolve(process.argv[4] ?? 'release/Sightline.html')).href + '#/actions?study=track',
  )
  await button('Open local video').waitFor()
  await observe()
  const runs = []
  for (const story of ['third', 'seated', 'gap3']) runs.push(await run(story))
  assert.deepEqual(issues, [])
  save(
    'measurements.json',
    runs.map(({ reference, ...r }) => ({
      ...r,
      reference: { same: reference.same, samples: reference.samples, review: reference.review },
    })),
  )
  for (const r of runs) assert.equal(r.reference.same, r.reference.rows.length)
} finally {
  await browser.close()
}

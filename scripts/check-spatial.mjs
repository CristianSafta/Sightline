import { chromium, expect } from '@playwright/test'
import { existsSync, mkdirSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import assert from 'node:assert/strict'
const target = resolve(process.argv[2] ?? 'release/Sightline.html')
const dir = resolve(process.argv[3] ?? '.local/check-spatial')
mkdirSync(dir, { recursive: true })
const channel =
  process.env.PLAYWRIGHT_CHANNEL ??
  (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined)
const browser = await chromium.launch({ channel })
try {
  const context = await browser.newContext({
    offline: true,
    acceptDownloads: true,
    viewport: { width: 1440, height: 940 },
  })
  const page = await context.newPage()
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (e) => {
    if (e.type() === 'error') errors.push(e.text().slice(0, 300))
  })
  page.on('request', (r) => {
    if (/^https?:/.test(r.url())) errors.push('Network request: ' + r.url())
  })
  const snap = async (label) => page.screenshot({ path: resolve(dir, label + '.png') })
  const btn = (name) => page.getByRole('button', { name, exact: true })
  const action = (name) => page.getByRole('dialog').getByRole('button', { name, exact: true })
  const download = async (name, filename) => {
    const job = page.waitForEvent('download')
    await action(name).click()
    const out = await job
    assert.equal(out.suggestedFilename(), filename)
    await out.saveAs(resolve(dir, filename))
    return readFileSync(resolve(dir, filename))
  }
  page.setDefaultTimeout(11000)
  await page.goto(pathToFileURL(target).href + '#/study/demo?run=demo-video')
  await btn('3D shelf').waitFor()
  await page.evaluate(() => document.fonts.ready)
  await snap('home')
  await btn('3D shelf').click()
  const modal = page.getByRole('dialog')
  await expect(modal).toContainText('2.485 m')
  await snap('orbit')
  await expect(modal).toContainText('< 0.01 cm')
  const pose = JSON.parse(await download('Camera JSON', 'sightline-camera.json'))
  assert.ok(pose.camera_to_shelf.reprojection_rms_px < 0.001)
  assert.ok(Math.abs(pose.camera_to_shelf.position_m[0] - 2.04) < 0.0001)
  assert(!/study_id|unknown_ms|\.jpg|head|blood orange/i.test(JSON.stringify(pose)))
  const binary = await download('Shelf GLB', 'sightline-shelf.glb')
  assert.equal(binary.toString('ascii', 0, 4), 'glTF')
  assert.equal(binary.readUInt32LE(8), binary.length)
  const gltf = binary.toString('utf8', 20, 20 + binary.readUInt32LE(12))
  assert.equal(JSON.parse(gltf).asset.version, '2.0')
  assert.match(gltf, /Blood orange/)
  assert(!/study_id|\.jpg|\.mp4|head_box|camera_to_shelf|observation|\.webp|blob:/.test(gltf))
  const orbit = modal.locator('.shelf-orbit>svg')
  const region = orbit.locator('[data-zone="A1"]')
  await region.click()
  await expect(region).toHaveAttribute('aria-pressed', 'true')
  const initial = await region.locator('polygon').getAttribute('points')
  await orbit.press('ArrowLeft')
  assert.notEqual(await region.locator('polygon').getAttribute('points'), initial)
  await action('Reset camera diagram').click()
  assert.equal(await region.locator('polygon').getAttribute('points'), initial)
  const box = await orbit.boundingBox()
  await page.mouse.move(box.x + box.width * 0.51, box.y + box.height * 0.7)
  await page.mouse.down()
  await page.mouse.move(box.x + box.width * 0.81, box.y + box.height * 0.43, { steps: 8 })
  await page.mouse.up()
  await snap('drag')
  assert.notEqual(await region.locator('polygon').getAttribute('points'), initial)
  await action('Reset camera diagram').click()
  await action('Size +5%').click()
  await expect(modal).toContainText('16.72 cm')
  await expect(action('Shelf GLB')).toHaveCount(0)
  await snap('scale')
  await action('Camera').click()
  await expect(modal.locator('.sp-texture canvas')).toHaveCount(1)
  await snap('projected')
  await action('Hide map').click()
  await expect(modal.locator('.sp-texture canvas')).toHaveCount(0)
  await action('Corners ±5 px').click()
  await expect(modal).toContainText('2.21 cm')
  await expect(modal.locator('.sp-image svg circle')).toHaveCount(8)
  await snap('lens')
  await action('Lens +5%').click()
  await expect(modal).toContainText('13.32 cm')
  await action('Reset inputs').click()
  await action('Scan four QR cards').click()
  const cards = page.getByRole('dialog', { name: 'Place the grid with QR cards' })
  await expect(cards).toContainText('4 / 4 read')
  await snap('cards')
  const printed = page.waitForEvent('download')
  await cards.getByRole('link', { name: 'Print four cards' }).click()
  const pdf = await printed
  assert.equal(pdf.suggestedFilename(), 'Sightline-cards.pdf')
  await pdf.saveAs(resolve(dir, 'cards.pdf'))
  assert.deepEqual(
    readFileSync(resolve(dir, 'cards.pdf')),
    readFileSync('demo/registration/Sightline-cards.pdf'),
  )
  await cards.getByRole('button', { name: 'Use in 3D view' }).click()
  await expect(modal).toContainText('Auki QR Lab located')
  await expect(modal.locator('.sp-errors')).toContainText(/0\.2[0-9] cm/)
  await snap('card-pose')
  await action('Reset inputs').click()
  await action('Scan four QR cards').click()
  await cards.waitFor()
  await page.keyboard.press('Escape')
  await expect(cards).toHaveCount(0)
  await expect(modal).toBeVisible()
  await action('Shelf').click()
  await snap('shelf')
  await action('Orbit').click()
  await modal.getByText('What if the marks move at random?').click()
  await expect(modal).toContainText('4.7 cm')
  for (const width of [1440, 1120, 930, 815, 791, 790, 710, 600, 511, 470, 390, 350, 320]) {
    await page.setViewportSize({ width, height: 805 })
    assert.ok(
      (await modal.evaluate((e) => e.scrollWidth - e.clientWidth)) <= 1,
      'Dialog overflows ' + width,
    )
    assert.ok(
      (await page.evaluate(() => document.body.scrollWidth - innerWidth)) <= 1,
      'Page overflows ' + width,
    )
    if (width === 390 || width === 815) {
      await modal.evaluate((e) => {
        e.scrollTop = 0
      })
      await snap('spatial-' + width)
    }
  }
  await page.setViewportSize({ width: 1440, height: 940 })
  await action('Close dialog').click()
  await page.getByRole('link', { name: 'Try the steady-head test' }).click()
  await expect(page.locator('.study-heading h1')).toContainText('Steady head')
  await btn('3D shelf').click()
  await expect(modal).toContainText('2.485 m')
  await expect(modal).toContainText('All estimates are unknown')
  await snap('unknown')
  assert.deepEqual(errors, [])
  console.log(
    'PASS: WebAssembly pose, calibration perturbations, geometry-only export, GLB, keyboard, drag, mobile, unknown and zero network.',
  )
} finally {
  await browser.close()
}

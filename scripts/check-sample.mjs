import { chromium, expect } from '@playwright/test'
import { existsSync, mkdirSync, writeFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import { resolve } from 'node:path'
import assert from 'node:assert/strict'
import { unzipSync } from 'fflate'
import validator from 'gltf-validator'
import { createHash } from 'node:crypto'
const root = process.argv[3] ?? '.local/sample-qa'
mkdirSync(root, { recursive: true })
const url = pathToFileURL(resolve(process.argv[2] ?? 'release/Sightline.html')).href
const browser = await chromium.launch({
  channel:
    process.env.PLAYWRIGHT_CHANNEL ??
    (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined),
})
const context = await browser.newContext({ offline: true, viewport: { width: 1440, height: 980 } })
const p = await context.newPage()
const issues = []
p.on('pageerror', (e) => issues.push(e.message))
p.on('request', (r) => {
  if (/^https?:/.test(r.url())) issues.push('network')
})
p.on('console', (m) => {
  if (m.type() === 'error') issues.push(m.text().slice(0, 200))
})
p.setDefaultTimeout(8500)
const b = (name) => p.getByRole('button', { name, exact: true })
const l = (name) => p.getByRole('link', { name, exact: true })
const snap = async (name, w = 1440, h = 980, full = false) => {
  await p.setViewportSize({ width: w, height: h })
  await p.mouse.move(1, 1)
  await p.evaluate(async () => {
    await document.fonts.ready
    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))
  })
  const bad = await p.evaluate(() =>
    [
      document.documentElement,
      ...document.querySelectorAll(
        'dialog[open],dialog .dialog-body,dialog .dialog-footer,.workspace-top,.replay-totals,.replay-switch,.actions,.example-controls,.replay-grid button,.field-study,.field-fallback,.field-impact,.field-tables,.field-lower,.field-study .survey-bar,.field-tools,.agreement-panels,.agree-cells,.pair-scores,.pair-impact,.agree-filters,.agree-detail',
      ),
    ]
      .filter((e) => e.scrollWidth > e.clientWidth + 1)
      .map((e) => [e.className || e.nodeName, e.scrollWidth - e.clientWidth]),
  )
  if (bad.length) issues.push(['overflow', name, bad])
  if (name)
    await p.screenshot({ path: resolve(root, name + '.png'), fullPage: full, animations: 'disabled' })
}
const download = async (loc) => {
  const pending = p.waitForEvent('download')
  await loc.click()
  const file = await pending
  return Buffer.concat(await (await file.createReadStream()).toArray())
}
try {
  await p.goto(url + '#/photos/sample')
  await expect(p.locator('.replay-totals')).toContainText('Attention by photo')
  await expect(p.locator('.workspace-top')).toContainText('Saved Astra reviews in Codex')
  await expect(b('Inspect SQLite run')).toBeVisible()
  await b('Research tools').click()
  await l('Workspace').click()
  await l('Explore 8 photos').waitFor()
  await snap('entry')
  await snap('entry-medium', 1170, 790)
  await snap('entry-phone', 390, 814)
  for (const n of [320, 360, 412, 640, 768, 990, 1040, 1120, 1366]) await snap('', n, 830)
  await p.setViewportSize({ width: 1440, height: 980 })
  await l('Explore 8 photos').click()
  await b('Replay Astra QR batch').waitFor()
  const replay = p.locator('.replay-totals')
  await expect(replay).toContainText('5 correct')
  await expect(replay).toContainText('1 unknown')
  await snap('overview', 1440, 980, true)
  await b('Auki calibration').click()
  const photoShelf = p.getByRole('dialog', { name: '3D shelf' })
  await expect(photoShelf).toContainText('16.73 cm')
  await expect(photoShelf).toContainText('8 photos · QR marks')
  await expect(photoShelf.locator('.sp-map-info')).toContainText('4 of 8 photos · 50.0%')
  await expect(b('Shelf GLB')).toHaveCount(0)
  await snap('qr-map', 1366, 768)
  await expect(p).toHaveURL(/study=scale/)
  const scaleTable = photoShelf.getByRole('table', { name: 'Measured and oversized shelf' })
  await expect(scaleTable.locator('td')).toHaveText(['0.15 px', '0.15 px', '0.26 cm', '16.73 cm'])
  await expect(scaleTable).toHaveAttribute('data-current', 'large')
  await b('Scan four QR cards').click()
  const scanner = p.getByRole('dialog', { name: 'Place the grid with QR cards' })
  await expect(scanner.locator('.ink-reading b')).toHaveText(['131.9 mm', '132.0 mm'])
  await expect(scanner.locator('.ink-reading strong')).toHaveText(['+4.7%', '+4.7%'])
  await expect(scanner.locator('.ink-reading')).toBeInViewport({ ratio: 1 })
  await snap('ink-scale', 1366, 768)
  await b('Measured shelf').click()
  await expect(scanner.locator('.ink-reading b')).toHaveText(['125.7 mm', '125.7 mm'])
  await scanner.locator('.ink-cards summary').click()
  await expect(scanner.locator('.ink-cards tbody tr')).toHaveCount(4)
  for (const w of [320, 360, 390, 470, 790, 899, 900, 927, 1100, 1366]) {
    await snap('', w, 778)
    const overflow = await scanner.evaluate((el) =>
      [...el.querySelectorAll('.reg-scan,.reg-columns,.ink-test,.ink-cards,.ink-reading>div')].some(
        (e) => e.scrollWidth > e.clientWidth + 1,
      ),
    )
    assert.equal(overflow, false, 'Scale dialog overflows at width ' + w)
  }
  await b('Preview +5%').click()
  await p.keyboard.press('Escape')
  await expect(scanner).toHaveCount(0)
  await expect(scaleTable).toHaveAttribute('data-current', 'large')
  await b('Original').click()
  await expect(scaleTable).toHaveAttribute('data-current', 'measured')
  await expect(photoShelf).toContainText('0.26 cm')
  await b('Camera').click()
  await expect(photoShelf.getByAltText('Survey photo and marked shelf')).toBeVisible()
  await expect(photoShelf.locator('.sp-texture canvas')).toHaveCount(1)
  await snap('qr-overlay', 1440, 926)
  await snap('qr-overlay-phone', 320, 780)
  const poseBytes = await download(b('Camera JSON'))
  const pose = JSON.parse(poseBytes)
  assert.equal(pose.synthetic, true)
  assert.equal(pose.schema, 'sightline-camera/1')
  assert.ok(Math.abs(pose.camera_to_shelf.reprojection_rms_px - 0.14979) < 0.0001)
  assert.deepEqual([pose.shelf.width_m, pose.shelf.height_m], [1.44, 0.76])
  assert.deepEqual(Object.keys(pose).sort(), [
    'camera_to_shelf',
    'caveat',
    'frame',
    'schema',
    'shelf',
    'solver',
    'synthetic',
  ])
  const checkPhotoGlb = async (saveExample = false) => {
    const bytes = await download(b('Shelf GLB'))
    assert.equal(bytes.toString('ascii', 0, 4), 'glTF')
    const validation = await validator.validateBytes(new Uint8Array(bytes))
    assert.equal(validation.issues.numErrors + validation.issues.numWarnings, 0)
    const model = JSON.parse(bytes.toString('utf8', 20, 20 + bytes.readUInt32LE(12)))
    const extras = model.scenes[0].extras
    assert.equal(extras.schema, 'sightline-photo-shelf/1')
    assert.deepEqual(
      [extras.unit, extras.photos, extras.on_shelf, extras.off, extras.unknown],
      ['photos', 8, 4, 1, 3],
    )
    assert.equal(extras.width_m, 1.44)
    assert.equal(extras.height_m, 0.76)
    assert.equal(extras.selected, 8)
    assert.equal(extras.skipped, 0)
    assert.deepEqual(extras.axes, pose.shelf.axes)
    assert.equal(extras.origin, pose.shelf.origin)
    assert.equal(extras.synthetic, true)
    assert.deepEqual(
      model.nodes.slice(0, -1).map((n) => n.extras.count),
      [4, 0],
    )
    assert.doesNotMatch(
      JSON.stringify(model),
      /duration_ms|quaternion_xyzw|camera_to_shelf|jpeg|\.jpg|data:|uri":/i,
    )
    assert.equal(model.images.length, 1)
    assert.equal(model.images[0].mimeType, 'image/png')
    if (saveExample) {
      writeFileSync(resolve(root, 'Sightline-photo-shelf.glb'), bytes)
      writeFileSync(resolve(root, 'Sightline-camera.json'), poseBytes)
    }
    return extras
  }
  const sampleGlb = await checkPhotoGlb(true)
  assert.match(sampleGlb.method, /Astra in Codex · QR/)
  await b('Close dialog').click()
  assert(!p.url().includes('study=scale'))
  await p.setViewportSize({ width: 1366, height: 768 })
  const verdict = p.locator('.replay-verdict')
  const lowerReview = b('Lower row, 0 photos. See target in photo 4')
  await lowerReview.click()
  await expect(b('Astra · QR + detector')).toHaveAttribute('aria-pressed', 'true')
  await expect(p.locator('.replay-grid b')).toHaveText(['4', '0'])
  await expect(verdict).toHaveText('Target Lower · Astra withheld')
  const paired = p.getByRole('group', { name: 'Two Astra readings of this photo' })
  await expect(paired.locator('strong')).toHaveText(['Withheld', 'Upper row'])
  await expect(paired.locator('[data-current=true]')).toContainText('Detected marks')
  await expect(verdict).toBeInViewport({ ratio: 1 })
  await snap('verdict', 1366, 768)
  await b('Compare reference marks').click()
  await expect(paired.locator('[data-current=true]')).toContainText('Reference marks')
  await expect(b('Astra · reference rows')).toHaveAttribute('aria-pressed', 'true')
  await expect(p.locator('.replay-grid b')).toHaveText(['5', '0'])
  await expect(verdict).toHaveText('Target Lower · Astra chose Upper')
  await expect(verdict).toBeInViewport({ ratio: 1 })
  await snap('verdict-miss', 1366, 768)
  await b('Auki calibration').click()
  const spatial = p.getByRole('dialog', { name: '3D shelf' })
  await expect(spatial).toContainText('16.72 cm')
  await expect(spatial).toContainText('Shelf dimensions 5% too large')
  await expect(b('Size +5%')).toHaveAttribute('aria-pressed', 'true')
  await snap('direct-calibration', 1366, 768)
  await snap('direct-calibration-small', 360, 800)
  await b('Original').click()
  await expect(b('Shelf GLB')).toBeEnabled()
  await b('Close dialog').click()
  await expect(b('Auki calibration')).toBeFocused()
  await expect(verdict).toHaveText('Target Lower · Astra chose Upper')
  await b('Astra · QR + detector').click()
  await b('Open photo 1').click()
  await p.evaluate(() => window.scrollTo(0, 0))
  await snap('overview-laptop', 1280, 720)
  await snap('overview-tablet', 900, 980, true)
  await snap('overview-mobile', 390, 830, true)
  const camera = p.getByRole('region', { name: 'Retail camera check' })
  await b('Check 78 retail photos').click()
  await expect(camera).toBeFocused()
  await expect(camera.getByRole('heading', { level: 2 })).toBeInViewport()
  await expect(camera).toContainText('11 of 13 matched')
  await expect(camera).toContainText('8 of 13 matched')
  await expect(camera.getByRole('img').first()).toHaveAccessibleName(
    '53 correct, 6 wrong, 15 withheld, 4 skipped',
  )
  const showFallback = () => b('Replay Astra on unknowns').click()
  const hideFallback = () => b('Hide replay').click()
  await showFallback()
  const combined = camera.locator('.field-fallback')
  await expect(combined).toContainText('17 of 74')
  await expect(combined).toContainText('12 matched')
  await expect(camera.getByRole('img').last()).toHaveAccessibleName(
    '56 correct, 14 wrong, 4 withheld, 4 skipped',
  )
  const joint = JSON.parse(await download(b('Both cameras · Paired counts JSON')))
  assert.equal(joint.schema, 'sightline-camera-joint-v1')
  assert.deepEqual(joint.order, ['A1', 'B1', 'off', 'unknown'])
  await camera.screenshot({ path: resolve(root, 'local-fallback.png') })
  await b('Camera 0').click()
  await expect(combined).toContainText('7 of 40')
  await expect(combined).toContainText('3 matched')
  await expect(camera.getByRole('img').last()).toHaveAccessibleName('26 correct, 10 wrong, 4 withheld')
  await b('Camera 1').click()
  await expect(combined).toContainText('10 of 34')
  await expect(combined).toContainText('9 matched')
  await expect(camera.getByRole('img').last()).toHaveAccessibleName(
    '30 correct, 4 wrong, 0 withheld, 4 skipped',
  )
  await b('All 78').click()
  await hideFallback()
  await expect(combined).toHaveCount(0)
  await snap('study-mobile', 390, 844)
  await b('Camera 0').click()
  await expect(camera).toContainText('4 of 4 matched')
  await expect(camera).toContainText('1 of 4 matched')
  await expect(camera.getByRole('img').last()).toHaveAccessibleName('23 correct, 10 wrong, 7 withheld')
  await p.setViewportSize({ width: 1366, height: 856 })
  await p.evaluate(() => window.scrollTo(0, document.body.scrollHeight))
  await snap('study-first', 1366, 856)
  await b('Camera 1').click()
  await expect(camera).toContainText('2 / 18 false shelf calls')
  await expect(camera).toContainText('1 / 18 false shelf calls')
  await camera.locator('summary').click()
  await expect(camera.locator('tbody').first().getByRole('row').last().getByRole('cell')).toHaveText([
    '0',
    '2',
    '14',
    '0',
    '2',
  ])
  await expect(camera).toContainText('33 of those 34')
  const archive = JSON.parse(await download(b('All 78 · Study JSON')))
  assert.equal(archive.schema, 'sightline-field-study-v1')
  assert.deepEqual(archive.paired.interval, [-0.0375, 0.3])
  assert.equal(archive.parsed, 74)
  assert.equal(archive.participants.length, 20)
  assert.deepEqual(
    archive.cameras.map((c) => c.selected),
    [40, 38],
  )
  await b('All 78').click()
  await expect(camera).toContainText('73 of those 74')
  await showFallback()
  await expect(camera.locator('tbody')).toHaveCount(3)
  assert.equal(joint.panel_sha256, archive.panel_sha256)
  for (const width of [320, 360, 390, 400, 520, 768, 860, 1010, 1120, 1280]) {
    await snap('', width, 826)
    if ([320, 390, 1280].includes(width))
      await camera.screenshot({ path: resolve(root, 'study-details-' + width + '.png') })
  }
  await l('Check shelf calls on 156 photos').click()
  const shelf = p.getByRole('region', { name: 'Matching shelf calls' })
  const costs = p.getByRole('table', { name: 'Paired results by rule' })
  const mistakes = p.getByRole('table', { name: 'Paired mistakes by rule' })
  const results = (numbers) => expect(costs.locator('td')).toHaveText(numbers.flat().map(String))
  await expect(shelf).toContainText('17 of 66 shelf calls')
  await expect(b('B2 · 2 right, 4 wrong')).toHaveAttribute('aria-pressed', 'true')
  await expect(shelf.locator('.agree-detail li span')).toHaveText(['Outside', 'B2', 'B3'])
  await expect(shelf.locator('.agree-detail li b')).toHaveText(['3', '2', '1'])
  await expect(shelf.locator('.agree-marks i')).toHaveCount(17)
  await expect(shelf.locator('.agree-marks i.miss')).toHaveCount(4)
  await expect(p.locator('.pair-impact b')).toHaveText(['34', '15', '4'])
  await results([
    [61, 46, 40, 0],
    [72, 54, 21, 40],
    [57, 20, 70, 106],
    [63, 21, 63, 147],
  ])
  const checkArchive = JSON.parse(await download(b('All 156 · Study JSON')))
  assert.equal(checkArchive.schema, 'sightline-confirmation-v1')
  assert.equal(
    checkArchive.protocol_sha256,
    'afafe7d63c12677e9827c5aca60fdef813ab05f9a93265126972d6a9c729caa6',
  )
  assert.equal(
    checkArchive.answers_sha256,
    '655c207af6e90f4ecaf9c21ed5e32f4acff821437d6e423d43443edb45dd27cc',
  )
  assert.equal(checkArchive.parsed, 147)
  assert.equal(checkArchive.reports_saved, 0)
  assert.deepEqual(
    checkArchive.cameras.map((c) => [c.report.selected, c.report.completed]),
    [
      [80, 78],
      [76, 69],
    ],
  )
  assert.doesNotMatch(
    JSON.stringify(checkArchive),
    /guide\.png|answer\.json|\.jpe?g|filename|data:|head_box|participant_id|p\d{3}\//i,
  )
  await p.evaluate(() => window.scrollTo(0, 0))
  await snap('confirmation', 1440, 850, true)
  await snap('confirmation-mobile', 390, 844, true)
  await p.locator('.pair-scores summary').click()
  await expect(mistakes.locator('tbody tr').nth(2).locator('td')).toHaveText([
    '7',
    '8',
    '5 / 66',
    '5 / 69',
  ])
  await p.locator('.agree-method summary').click()
  await expect(p.locator('.agree-method li')).toHaveText([
    'Mistakes withheld · 21.8 (15.4 to 28.4)',
    'Correct answers lost · 9.6 (5.0 to 14.7)',
  ])
  for (const w of [320, 360, 390, 400, 520, 768, 860, 1010, 1120, 1280]) await snap('', w, 826)
  await b('A2 · 7 right, 0 wrong').click()
  await expect(shelf.locator('.agree-detail')).toContainText('7 of 7 matched')
  await b('B3 · 0 right, 0 wrong').click()
  await expect(shelf.locator('.agree-detail')).toContainText('never agreed here')
  await b('Camera 0').click()
  await expect(b('B2 · 0 right, 1 wrong')).toHaveAttribute('aria-pressed', 'true')
  await results([
    [33, 27, 18, 0],
    [40, 30, 8, 18],
    [32, 8, 38, 52],
    [37, 7, 34, 78],
  ])
  await b('Camera 1').click()
  await expect(b('B2 · 2 right, 3 wrong')).toHaveAttribute('aria-pressed', 'true')
  await results([
    [28, 19, 22, 0],
    [32, 24, 13, 22],
    [25, 12, 32, 54],
    [26, 14, 29, 69],
  ])
  await b('Rows').click()
  await expect(p).toHaveURL(/camera=1.*level=row/)
  await p.reload()
  await expect(b('Camera 1')).toHaveAttribute('aria-pressed', 'true')
  await expect(b('Rows')).toHaveAttribute('aria-pressed', 'true')
  await b('All 156').click()
  await expect(shelf.locator('.agree-cells button')).toHaveCount(2)
  await expect(p.locator('.pair-impact b')).toHaveText(['21', '23', '3'])
  await expect(costs.locator('tbody tr').nth(2).locator('td')).toHaveText(['66', '16', '65', '106'])
  await b('Whole bay').click()
  await expect(shelf.locator('.agree-cells button')).toHaveCount(1)
  await expect(p.locator('.pair-impact b')).toHaveText(['17', '26', '3'])
  await expect(costs.locator('tbody tr').nth(2).locator('td')).toHaveText(['70', '13', '64', '106'])
  await l('Back to the 78-photo check').click()
  await expect(camera).toBeFocused()
  await l('Compare grid sizes on 60 photos').click()
  await l('Check 78 photos with detected heads').click()
  await expect(camera).toBeFocused()
  await expect(camera.getByRole('heading', { level: 2 })).toBeInViewport()
  await p.setViewportSize({ width: 390, height: 830 })
  const photo = p.locator('.replay-columns .example-frame')
  for (const [trigger, label] of [
    [p.locator('.replay-breakout button').nth(2), 'Photo 3'],
    [lowerReview, 'Photo 4'],
  ]) {
    await trigger.evaluate((t) => t.scrollIntoView({ block: 'start' }))
    await expect(photo).not.toBeInViewport()
    await trigger.click()
    await expect(photo).toBeInViewport({ ratio: 0.95 })
    await expect(p.locator('.replay-answer')).toContainText(label)
  }
  await snap('revealed', 390, 830)
  await b('Astra · QR + detector').click()
  for (const n of [320, 360, 412, 570, 640, 768, 850, 990, 1040, 1120]) await snap('', n, 830)
  await p.setViewportSize({ width: 1260, height: 890 })
  const outside = p.locator('.replay-breakout button').nth(1)
  await outside.click()
  await expect(p.locator('.replay-answer')).toContainText('Photo 5')
  await expect(b('Next sample photo')).toBeDisabled()
  await snap('outside', 1260, 860)
  await b('Show all 8').click()
  await lowerReview.click()
  await expect(verdict).toHaveText('Target Lower · Astra withheld')
  await b('Compare reference marks').click()
  await expect(p.locator('.replay-answer')).toContainText('Miss')
  await expect(replay).toContainText('1 wrong')
  await snap('miss', 1260, 880)
  await b('Astra · 6 cells').click()
  await expect(replay).toContainText('5 unknown')
  await b('Gaze-LLE · 6 cells').click()
  await p.locator('.replay-grid button').nth(1).click()
  await expect(p.locator('.replay-answer')).toContainText('Blood orange')
  await b('Next sample photo').click()
  await expect(p.locator('.replay-answer')).toContainText('Photo 6')
  await snap('local', 1260, 880)
  await p.reload()
  await expect(p.locator('.replay-answer')).toContainText('Photo 6')
  await b('Astra · QR + detector').click()
  const d = p.getByRole('dialog')
  await b('Inspect SQLite run').click()
  await expect(d).toContainText('Replies in arrival order')
  await snap('run', 1280, 960)
  await snap('run-mobile', 320, 720)
  const record = JSON.parse((await download(b('Run record JSON'))).toString())
  const original = await download(b('Original counts JSON'))
  assert.equal(original.length, 472)
  assert.equal(createHash('sha256').update(original).digest('hex'), record.replay.counts_sha256)
  assert.deepEqual(JSON.parse(original), record.replay.report)
  assert.equal(record.cases.length, 8)
  assert.deepEqual(record.replay.matched, record.cases.map((c) => c.id).reverse())
  await b('Inspect batch photo 4').click()
  await expect(p.locator('.replay-answer')).toContainText('Withheld')
  await p.setViewportSize({ width: 1280, height: 920 })
  await b('Gaze-LLE · 6 cells').click()
  await b('Replay Astra QR batch').click()
  await expect(d).toHaveAccessibleName('Astra QR batch')
  await expect(d).toContainText('two-row Astra study')
  await b('Load saved replies').waitFor()
  await snap('sample-batch', 1280, 900)
  await snap('sample-mobile', 360, 780)
  await snap('', 320, 628)
  await p.setViewportSize({ width: 1280, height: 900 })
  const zip = unzipSync(await download(b('Download guides ZIP')))
  assert.equal(Object.keys(zip).length, 17)
  await b('Load saved replies').click()
  await expect(d).toContainText('8 of 8 matched')
  await expect(d).toContainText('Each check links a reply to a photo')
  await snap('matched', 1280, 900)
  await snap('matched-narrow', 360, 720)
  await b('Import 8 answers').click()
  await expect(d).toContainText('Sample batch counts')
  await expect(d).toContainText('50.0%')
  await snap('counts-narrow', 360, 720)
  await snap('counts', 1280, 920)
  await b('View counts in 3D').click()
  await expect(photoShelf).toContainText('0.26 cm')
  await snap('replayed-3d', 1280, 920)
  await snap('replayed-3d-phone', 360, 800)
  assert.equal((await checkPhotoGlb()).method, 'Manual import (unverified)')
  await photoShelf.getByRole('button', { name: 'Close dialog' }).click()
  await expect(b('View counts in 3D')).toBeFocused()
  await p.setViewportSize({ width: 1280, height: 920 })
  await b('Inspect A1 · Upper row · 4 photos').click()
  await expect(d.getByAltText('Survey photo')).toBeVisible()
  await b('Next matching photo').click()
  await expect(d).toContainText('Photo 2')
  await expect(d.getByAltText('Survey photo')).toBeVisible()
  await snap('trace', 1280, 920)
  await b('Back to counts').click()
  await b('Check against scripted targets').click()
  await expect(d).toHaveAccessibleName('Camera check results')
  await expect(d).toContainText('6 photos with known targets')
  await expect(d.locator('.camera-rates')).toContainText('0 / 1')
  await snap('camera-report', 1280, 996)
  await snap('camera-report-mobile', 390, 844)
  await snap('camera-report-small', 320, 716)
  const summary = JSON.parse(await download(b('Check JSON')))
  assert.equal(summary.source, 'synthetic')
  assert.deepEqual(
    ['correct', 'wrong', 'withheld', 'unscorable', 'pending'].map((k) => summary.score[k]),
    [5, 0, 1, 2, 0],
  )
  assert.equal(summary.score.matrix.B1.unknown, 1)
  const gridFile = JSON.parse(await download(b('Grid JSON')))
  assert.deepEqual(Object.keys(gridFile).sort(), [
    'cols',
    'corners',
    'height',
    'rows',
    'schema',
    'width',
  ])
  assert.deepEqual(gridFile.corners, record.cases[0].layout.corners)
  await b('Unknown · B1 · Lower row · 1').click()
  await expect(d.getByAltText('Survey photo')).toBeVisible()
  await expect(d).toContainText('Photo 4 · Unknown')
  await expect(d).toContainText('Intended target · B1 · Lower row')
  await snap('camera-trace', 980, 900)
  await b('Back to check').click()
  await b('Back to counts').click()
  const raw = await download(d.getByRole('button', { name: 'Counts JSON' }))
  const counts = JSON.parse(raw)
  assert.deepEqual(
    [counts.photos, ...counts.zones.map((z) => z.count), counts.off, counts.unknown],
    [8, 4, 0, 1, 3],
  )
  assert.doesNotMatch(raw.toString(), /filename|\.jpg|token|digest|check|head|prompt|p00/i)
  await b('Done').click()
  await p
    .getByLabel('Counts JSON file')
    .setInputFiles({ name: 'example.json', mimeType: 'application/json', buffer: raw })
  await expect(d).toContainText('no source photos')
  await expect(d.getByRole('button', { name: /Inspect / })).toHaveCount(0)
  await expect(d.locator('img')).toHaveCount(0)
  await snap('reopened', 1280, 920)
  await b('Done').click()
  {
    await p.goto(url + '#/photos/sample?photo=4&study=scale')
    const d = p.getByRole('dialog', { name: '3D shelf' })
    await expect(d.locator('.sp-compare td')).toHaveText(['0.15 px', '0.15 px', '0.26 cm', '16.73 cm'])
    await expect(d.locator('.sp-compare')).toHaveAttribute('data-current', 'large')
    await expect(d.getByRole('button', { name: 'Shelf GLB' })).toHaveCount(0)
    const counts = await d.locator('.sp-map-info').innerText()
    await d.getByRole('button', { name: 'Original' }).click()
    await expect(d.locator('.sp-compare')).toHaveAttribute('data-current', 'measured')
    await expect(d.getByRole('button', { name: 'Shelf GLB' })).toBeEnabled()
    assert.equal(await d.locator('.sp-map-info').innerText(), counts)
    await d.getByRole('button', { name: 'Close dialog' }).click()
    await expect(p).toHaveURL(/#\/photos\/sample\?photo=4$/)
    await expect(p.locator('.replay-verdict')).toContainText('Target Lower')
  }
  console.log(
    '8 saved choices matched in reverse, 4 upper, 0 lower, 1 outside and 3 unknown. No photo data persisted.',
  )
} finally {
  if (issues.length) console.log(issues)
  writeFileSync(resolve(root, 'issues.json'), JSON.stringify(issues))
  await browser.close()
}
assert.deepEqual(issues, [])

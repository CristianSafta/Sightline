import { chromium, expect } from '@playwright/test'
import { existsSync, mkdirSync, readFileSync, readdirSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import { resolve } from 'node:path'
import { createHash } from 'node:crypto'
import assert from 'node:assert/strict'
import { unzipSync, strFromU8 } from 'fflate'

const root = process.argv[3] ?? '.local/action-qa'
mkdirSync(root, { recursive: true })
const url = pathToFileURL(resolve(process.argv[2] ?? 'release/Sightline.html')).href
const browser = await chromium.launch({
  channel:
    process.env.PLAYWRIGHT_CHANNEL ??
    (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined),
})
const context = await browser.newContext({ offline: true, viewport: { width: 1366, height: 900 } })
const page = await context.newPage()
const issues = []
page.on('pageerror', (e) => issues.push(e.message))
page.on('request', (r) => {
  if (/^https?:/.test(r.url())) issues.push('network')
})
page.on('console', (msg) => {
  if (msg.type() === 'error') issues.push(msg.text().slice(0, 220))
})
page.setDefaultTimeout(12000)
const button = (name) => page.getByRole('button', { name, exact: true })
const group = (title, label) =>
  page.getByRole('group', { name: title }).getByRole('button', { name: label })
const screen = async (name) => {
  const spill = await page.evaluate(() => [innerWidth, document.documentElement.scrollWidth])
  assert.equal(...spill, name)
  if (name) await page.screenshot({ path: resolve(root, name + '.png'), fullPage: true })
}
const download = async (name) => {
  const [file] = await Promise.all([page.waitForEvent('download'), button(name).click()])
  assert.ok(!/private|original/i.test(file.suggestedFilename()))
  return readFileSync(await file.path())
}
const getCheck = async () => await page.locator('.lab-packet summary .mono').innerText()
const accept = async (check, choice) => {
  await page.getByLabel('Reader reply').fill(JSON.stringify({ check, choice }))
  await button('Check and import reply').click()
}
const confirm = button('Confirm order and position')
const setShelf = (s) => page.getByLabel('Shelf position in the image').selectOption(s)
const packet = async (mode, n) => {
  await group('Number of images', mode).click()
  const check = await getCheck()
  const data = unzipSync(await download('Download review ZIP'))
  assert.deepEqual(
    Object.keys(data).sort(),
    ['read.txt', ...Array.from({ length: n }, (_, i) => i + 1 + '.png')].sort(),
  )
  const prompt = strFromU8(data['read.txt'])
  assert.ok(prompt.includes(check) && prompt.includes('right of the image'))
  assert.ok(!/private|original|\.mp4/i.test(prompt))
  for (let i = 1; i <= n; i++) {
    const bytes = Buffer.from(data[i + '.png'])
    assert.equal(bytes.readUInt32BE(0), 0x89504e47)
    assert.equal(bytes.readUInt32BE(16), 1280)
    assert.equal(bytes.readUInt32BE(20), 720)
    assert.ok(!bytes.includes('eXIf') && !bytes.includes('private-operator'))
  }
  return { data, check }
}

try {
  await page.goto(url + '#/actions')
  await page.locator('.act-overlay').waitFor()
  await expect(page.locator('.act-note')).toContainText('144 px')
  await button('Close-up').click()
  await screen('reach')
  for (const width of [1366, 820, 390, 320]) {
    await page.setViewportSize({ width, height: 850 })
    for (const gaze of ['Lower', 'Upper']) {
      await group('Head and eyes', gaze).click()
      for (const hand of ['At rest', 'Lower', 'Upper']) {
        await group('Hand position', hand).click()
        await page.locator('.act-overlay').waitFor()
        await expect(page.locator('.act-readings dd')).toHaveText([
          gaze,
          hand,
          hand === 'At rest' ? 'Clear' : 'Unknown',
        ])
        await expect(page.locator('.act-photo img')).toHaveJSProperty('naturalWidth', 1280)
        await screen()
      }
    }
    await button('Guides').click()
    await expect(page.locator('.act-overlay')).toHaveCount(0)
    await button('Guides').click()
  }
  await screen('reach-small')
  const reach = JSON.parse(await download('Results JSON'))
  assert.equal(reach.presentations, 12)
  assert.equal(reach.cases.upper_upper.joint.contact, 'unknown')
  await button('Lower gaze · hand upper').click()
  await page.reload()
  await expect(page.locator('.act-readings dd')).toHaveText(['Lower', 'Upper', 'Unknown'])
  await expect(page.locator('.act-note')).toContainText('No local point')

  await page.getByRole('link', { name: 'Shelf changes', exact: true }).click()
  await expect(button('Play from start')).toBeEnabled()
  const videoStep = page.getByRole('slider', { name: 'Video frame' })
  const suggestion = page.locator('.change-decision')
  const sourceList = () =>
    page.locator('.transfer-proof-strip img').evaluateAll((imgs) => imgs.map((i) => i.src))
  const readouts = page.locator('.transfer-proof-readings dd')
  const shelf = page.locator('.transfer-proof')
  await expect(videoStep).toHaveValue('66')
  await button('Play from start').click()
  await expect(button('Pause')).toBeVisible()
  await expect.poll(() => videoStep.evaluate((el) => Number(el.value))).toBeLessThan(50)
  await button('Pause').click()
  await button('Slot guides').click()
  await expect(page.locator('.change-video .act-overlay')).toHaveCount(0)
  await button('Slot guides').click()
  const movie = page.locator('.change-video video')
  for (const r of ['AA', 'AB', 'BB', 'BA']) {
    await group('Clip route', r[0] + ' → ' + r[1]).click()
    await expect(movie).toHaveJSProperty('videoWidth', 1280)
    await expect(suggestion).toHaveAttribute('data-state', r[0] === r[1] ? 'allowed' : 'check')
    for (const [name, n] of [
      ['Start', 0],
      ['Grip', 32],
      ['In hand', 66],
      ['Set down', 100],
      ['End', 132],
    ]) {
      await group('Scripted moments', name).click()
      await expect(videoStep).toHaveValue(String(n))
      await expect
        .poll(() => movie.evaluate((el) => !el.seeking && Math.floor(el.currentTime * 24 + 0.00001)))
        .toBe(n)
    }
    await expect(page.locator('.change-phase')).toContainText('Seated in ' + r[1])
    for (const plan of ['Either', 'A only', 'B only']) {
      await group('Allowed slot', plan).click()
      await expect(suggestion).toHaveAttribute(
        'data-state',
        plan === 'Either' || plan[0] === r[1] ? 'allowed' : 'check',
      )
    }
    await group('Allowed slot', 'Start slot').click()
  }
  const receipt = JSON.parse(await download('Review JSON'))
  assert.equal(receipt.key, 'BA_two')
  assert.equal(receipt.result, 'check')
  await group('Clip route', 'A → B').click()
  await button('Inspect start slot').click()
  await expect(button('View picture 1')).toHaveAttribute('aria-pressed', 'true')
  await button('Inspect end slot').click()
  await expect(button('View picture 2')).toHaveAttribute('aria-pressed', 'true')
  for (const width of [1366, 820, 390, 320]) {
    await page.setViewportSize({ width, height: 900 })
    await button('Reverse the motion').click()
    await expect(readouts).toHaveText(['Outward', 'Outward', 'Outward'])
    await button('Local match').click()
    await expect(shelf.locator('figcaption')).toContainText('correlation')
    await button('View picture 4').click()
    await expect(shelf.locator('img').first()).toHaveJSProperty('naturalWidth', 480)
    const outgoing = await sourceList()
    await button('Reverse picture order').click()
    await expect(readouts).toHaveText(['Back in', 'Back in', 'Back in'])
    assert.deepEqual(
      await sourceList(),
      [0, 3, 2, 1, 4].map((i) => outgoing[i]),
    )
    await expect(shelf.locator('.transfer-proof-image img')).toHaveJSProperty('naturalWidth', 480)
    await screen(width === 1366 ? 'transfer' : width === 390 ? 'transfer-small' : undefined)
    await button('See the missed slot').click()
    await expect(readouts).toHaveText(['Orange · A → ?', 'Orange · A → A', 'Orange · A → A'])
    await expect(shelf).toContainText('Need a clearer view')
    const missed = await sourceList()
    assert.equal(missed[0], missed[1])
    await page.getByRole('combobox', { name: 'Pictures', exact: true }).selectOption('five')
    await expect(readouts.first()).toHaveText('Orange · A → A')
    await button('Hide the middle').click()
    await expect(readouts).toHaveText(['Unknown', 'Unknown', 'Unknown'])
    const hidden = await sourceList()
    await button('Same pictures, different question').click()
    assert.deepEqual(await sourceList(), hidden)
    await expect(readouts).toHaveText(['Not seen', 'Not seen', 'Not seen'])
    await expect(page.locator('.transfer-proof')).toBeVisible()
    assert.ok(
      await page.evaluate(
        () =>
          document.querySelector('.transfer-proof-pictures').getBoundingClientRect().bottom <
          document.querySelector('.change-study').getBoundingClientRect().top,
      ),
    )
  }
  await page.reload()
  await expect(readouts).toHaveText(['Not seen', 'Not seen', 'Not seen'])
  const testCases = JSON.parse(await download('All readings'))
  assert.equal(testCases.presentations, 78)
  const zip = unzipSync(await download('Reader ZIP'))
  assert.deepEqual(Object.keys(zip).sort(), [
    '1.webp',
    '2.webp',
    '3.webp',
    '4.webp',
    '5.webp',
    'read.txt',
  ])
  const records = testCases.blocks.apple
  const trial = records.trials.BB_grip
  const hashed = (data) => createHash('sha256').update(data).digest('hex')
  assert.equal(hashed(zip['read.txt']), trial.prompt)
  trial.source.forEach((f, i) => assert.equal(hashed(zip[i + 1 + '.webp']), records.frames[f].webp))
  await page.setViewportSize({ width: 1366, height: 900 })

  await page.getByRole('link', { name: 'Follow the can', exact: true }).click()
  const pathValue = page.getByRole('slider', { name: 'Recording frame' })
  const pathAnswer = page.locator('.path-answer h3')
  const review = page.locator('.path-review')
  const changeStory = (v) => page.getByLabel('Three reaches').selectOption(v)
  const pathMethod = (name) => group('Compare review methods', name).click()
  const images = () =>
    page.locator('.path-control-picks img').evaluateAll((list) => list.map((img) => img.src))
  const moved = async () => {
    const original = await images()
    await button('Swap in a grip').click()
    await expect(page.locator('.path-challenge strong')).toHaveText('Unknown')
    const swap = await images()
    assert.deepEqual(
      swap.map((v, i) => v !== original[i]),
      [false, false, false, true, false],
    )
    await page.getByLabel('Show timestamps to Astra').check()
    await expect(page.locator('.path-challenge strong')).toHaveText('Unknown')
    assert.deepEqual(await images(), swap)
    await button('Original').click()
    await expect(page.locator('.path-challenge strong')).toHaveText('Return · F319')
    await page.getByLabel('Show timestamps to Astra').uncheck()
    assert.deepEqual(await images(), original)
  }
  for (const width of [1366, 820, 390, 320]) {
    await page.setViewportSize({ width, height: 850 })
    await expect(pathValue).toHaveValue('319')
    await expect(review.locator('.path-display img')).toHaveJSProperty('naturalWidth', 480)
    await screen(width === 1366 ? 'return' : width === 390 ? 'return-small' : undefined)
    await moved()
    await pathMethod('Even spacing')
    await expect(pathAnswer).toHaveText('Unresolved')
    await pathValue.press('Home')
    await expect(pathValue).toHaveValue('0')
    await expect(button('Previous frame')).toBeDisabled()
    await pathValue.press('End')
    await expect(button('Next frame')).toBeDisabled()
    await changeStory('second')
    await expect(pathAnswer).toHaveText('Out and back')
    await expect(pathValue).toHaveValue('198')
    await changeStory('third')
    await pathMethod('Biggest change')
    await expect(pathValue).toHaveValue('314')
    await expect(page.locator('.path-state')).toHaveText('Partly in')
    await button('Fully out · F316').click()
    await expect(pathValue).toHaveValue('316')
    await expect(page.locator('.path-state')).toHaveText('Fully out')
    await button('Previous frame').click()
    await expect(page.locator('.path-state')).toHaveText('Partly in')
    await button('Next frame').click()
    await expect(page.locator('.path-state')).toHaveText('Fully out')
    await pathMethod('Video + tools')
    await expect(pathValue).toHaveValue('330')
    await changeStory('seated')
    await expect(pathAnswer).toHaveText('Stayed seated')
    await changeStory('gap2')
    await expect(pathAnswer).toHaveText('Unresolved')
    await expect(review.locator('.path-display')).toContainText('Missing interval')
    await pathMethod('Local rule')
    await changeStory('third')
    await group('Starting opening', 'B · Lower').click()
    await expect(pathValue).toHaveValue('320')
    await expect(review.locator('.act-overlay')).toBeVisible()
    await button('Label').click()
    await expect(review.locator('.act-overlay')).toHaveCount(0)
    await button('Label').click()
    await group('Starting opening', 'A · Upper').click()
    await pathMethod('Track the label')
    await button('Picture 2 · frame 36').click()
    await expect(pathValue).toHaveValue('36')
    await button('Citation · F319').click()
    await screen()
  }
  const traceFile = JSON.parse(await download('Results JSON'))
  assert.deepEqual(traceFile.study, JSON.parse(readFileSync('docs/path-results.json', 'utf8')))
  assert.deepEqual(traceFile.control, JSON.parse(readFileSync('docs/path-control.json', 'utf8')))
  await page.reload()
  await expect(pathValue).toHaveValue('319')
  await button('Play from start').click()
  await expect.poll(async () => Number(await pathValue.inputValue())).toBeLessThan(140)
  await expect.poll(async () => Number(await pathValue.inputValue())).toBeGreaterThan(2)
  await button('Pause recording').click()
  await expect(button('Resume recording')).toBeVisible()
  await button('Resume recording').click()
  await changeStory('gap3')
  await expect(button('Play from start')).toBeVisible()
  await pathMethod('Video + tools')
  await expect(review.locator('.path-display')).toContainText('Missing interval')
  await page.getByRole('link', { name: 'Transfers & placement', exact: true }).click()
  await expect(button('Play from start')).toBeEnabled()
  await page.setViewportSize({ width: 1366, height: 900 })
  await page.getByRole('link', { name: 'Find a real can', exact: true }).click()
  const canPhoto = page.locator('.recover-window')
  const canTitle = page.locator('.recover-stage h2')
  const canPoint = page.locator('.recover-stage figcaption b')
  const reader = (name) =>
    page.getByRole('group', { name: 'Which reader' }).getByRole('button', { name, exact: true }).click()
  await expect(canPhoto.locator('img')).toHaveJSProperty('naturalWidth', 640)
  await expect(canTitle).toHaveText('Picture 39 · F689')
  await expect(canPoint).toHaveText('Astra · (510, 345)')
  await screen('recovery')
  await button('Mask').click()
  await button('Zoom').click()
  await expect(canPhoto.locator('path')).toHaveCount(1)
  await expect(canPhoto.locator('g')).toHaveAttribute('transform', /510.5 345.5/)
  await reader('Colour')
  await expect(canPoint).toHaveText('Colour · (515, 337)')
  await button('OWLv2').click()
  await expect(canPoint).toHaveText('OWLv2 · name · (496, 321)')
  await reader('OWLv2 · image')
  await expect(canPoint).toHaveText('OWLv2 · image · (378, 305)')
  await page.getByText('Does the product name help?', { exact: true }).click()
  assert.deepEqual(
    JSON.parse(await download('Detector JSON')),
    JSON.parse(readFileSync('docs/owl-results.json', 'utf8')),
  )
  await button('Single reader').click()
  await reader('DINOv2')
  await expect(canPoint).toHaveText('DINOv2 · (368, 295)')
  await expect(page.locator('.recover-key-results strong')).toHaveText(['37 / 47', '41 / 48'])
  await button('Point').click()
  await expect(canPhoto.locator('g')).toHaveCount(0)
  await button('Point').click()
  await button('Label turned away').click()
  await expect(canTitle).toContainText('Picture 22')
  await expect(canPoint).toContainText('No point')
  await reader('Astra')
  await expect(canPoint).toHaveText('Astra · (523, 154)')
  await button('Soup can absent').click()
  await expect(canPoint).toContainText('No point')
  await reader('DINOv2')
  await expect(canPoint).toContainText('(624, 288)')
  await expect(canPhoto.locator('path')).toHaveCount(0)
  await button('Two readers').click()
  await expect(canPoint).toContainText('(624, 288)')
  await reader('Both must agree')
  await expect(canPoint).toContainText('No point')
  await button('Uncertain visibility').click()
  await expect(page.locator('.recover-uncertain')).toContainText('excluded')
  await button('Single reader').click()
  await expect(page.getByLabel('Photo filter').locator('option[value=wrong]')).toBeDisabled()
  await reader('DINOv2')
  await page.getByLabel('Photo filter').selectOption('wrong')
  await expect(page.getByLabel('Choose picture').locator('option')).toHaveCount(50)
  await button('Next picture').click()
  const chosenTitle = await canTitle.innerText()
  await page.reload()
  await expect(canTitle).toHaveText(chosenTitle)
  await expect(page.getByLabel('Photo filter')).toHaveValue('wrong')
  await button('Previous picture').click()
  await expect(button('Previous picture')).toBeDisabled()
  await page.getByLabel('Photo filter').selectOption('disagree')
  await expect(page.getByLabel('Choose picture').locator('option')).toHaveCount(51)
  await button('Development · 16').click()
  await expect(page.locator('.recover-key-results strong')).toHaveText('14 / 14')
  await button('Test · 96').click()
  await button('Next to a different can').click()
  assert.deepEqual(
    JSON.parse(await download('Results JSON')),
    JSON.parse(readFileSync('docs/recovery-results.json', 'utf8')),
  )
  await page.locator('.recover-cutoff summary').click()
  await expect(page.locator('.recover-pair strong')).toHaveText(['24 / 47 located', '47 / 47 located'])
  await button('Original · 0.40').click()
  await expect(page.locator('.recover-pair strong')).toHaveText(['37 / 47 located', '38 / 47 located'])
  await page.getByLabel('Minimum DINOv2 similarity').press('End')
  await expect(page.locator('.recover-pair')).toContainText('96 / 96 sent to Astra')
  await button('Try 0.75').click()
  await reader('Astra')
  for (const width of [1366, 820, 390, 320]) {
    await page.setViewportSize({ width, height: 900 })
    await screen('recover-' + width)
    if (width <= 390) {
      for (const [label, number] of [
        ['Label turned away', 22],
        ['Soup can absent', 27],
        ['Next to a different can', 39],
      ]) {
        await button(label).click()
        await expect(canTitle).toContainText('Picture ' + number)
        await expect(canTitle).toBeFocused()
        await expect(canTitle).toBeInViewport()
        await expect(canPhoto).toBeInViewport({ ratio: 0.9 })
      }
    }
  }
  await page.setViewportSize({ width: 1366, height: 900 })
  await page.getByRole('link', { name: 'Location', exact: true }).click()
  const numbers = page.locator('.fixture-numbers dd')
  const ruling = page.locator('.fixture-decision h3')
  const pairChoice = page.getByLabel('View pair')
  await button('Choose V12').click()
  await expect(page.locator('.fixture-answer')).toContainText('V06 and V09')
  await button('Different markings').click()
  await expect(pairChoice).toHaveValue('V09-V12')
  await expect(ruling).toHaveText('Keep separate')
  await button('Before').click()
  await expect(numbers.first()).toHaveText('4/44')
  await button('After').click()
  await expect(numbers.first()).toHaveText('44/44')
  for (const width of [1366, 820, 390, 320]) {
    await page.setViewportSize({ width, height: 900 })
    await button('Likely repeat').click()
    await expect(ruling).toHaveText('Possible repeat')
    await expect(page.locator('.fixture-slot')).toContainText('Label on one side only')
    await screen(width === 1366 ? 'location' : width === 390 ? 'location-small' : undefined)
    await button('Large camera shift').click()
    await expect(numbers.first()).toHaveText('4/43')
    await button('After').click()
    await expect(numbers.first()).toHaveText('43/43')
    await button('Unreadable sticker').click()
    await expect(ruling).toHaveText('Verify location')
  }
  const observations = JSON.parse((await download('View data')).toString())
  assert.deepEqual(observations, JSON.parse(readFileSync('docs/fixtures.json', 'utf8')))
  for (const entry of observations.comparisons) {
    await pairChoice.selectOption(entry.views.join('-'))
    await expect(numbers.first()).toHaveText(entry.projected_nearest + '/' + entry.shared)
    await expect(page.locator('.fixture-visual svg line')).toHaveCount(entry.shared)
    await expect(page.locator('.fixture-decision')).toHaveAttribute('data-result', entry.sticker)
    await screen()
  }
  await page.setViewportSize({ width: 1366, height: 900 })
  await page.getByRole('link', { name: 'Alerts', exact: true }).click()
  const result = page.locator('.stream-focus dd')
  const vote = page.getByRole('slider', { name: 'Local vote cutoff' })
  const marks = page.locator('.stream-points b')
  const method = (rule) => page.locator('.stream-list button').nth(rule)
  const alertReport = JSON.parse((await download('Alert data')).toString())
  assert.deepEqual(alertReport, JSON.parse(readFileSync('docs/stream.json', 'utf8')))
  await expect(result).toHaveText(['59/91', '32', '15', '64.8%', '79.7%', '1.25'])
  await expect(page.locator('.stream-sweep')).toContainText('55 or more false alerts')
  for (const width of [1366, 820, 390, 320]) {
    await page.setViewportSize({ width, height: 900 })
    await expect(marks).toHaveText(['52 hits · 39 false', '59 hits · 15 false'])
    await screen(width === 1366 ? 'alerts' : width === 390 ? 'alerts-small' : undefined)
    await button('Whole reach').click()
    await expect(result.first()).toHaveText('62/91')
    await expect(marks.last()).toHaveText('59 hits · 15 false')
    await button('First second').click()
    const rows = [
      'gate',
      'strict',
      'two',
      'five',
      'confirm_two',
      'confirm_five',
      'rescue_two',
      'rescue_five',
    ]
    for (const [i, rule] of rows.entries()) {
      await method(i).click()
      const numbers = alertReport.results.methods[rule]
      await expect(result.first()).toHaveText(numbers.tp + '/91')
      await expect(page.locator('.stream-cost')).toContainText(numbers.calls + ' Astra requests')
      await expect(method(i)).toHaveAttribute('aria-pressed', 'true')
      await screen()
    }
    await method(2).click()
    await vote.press('Home')
    await expect(marks.first()).toHaveText('65 hits · 72 false')
    await vote.press('End')
    await expect(vote).toHaveValue('96')
    await button('Reset to 38').click()
    await expect(vote).toHaveValue('38')
  }
  await page.setViewportSize({ width: 1366, height: 900 })
  await page.getByRole('link', { name: 'Movement', exact: true }).click()
  await expect(page.locator('.move-method h2')).toHaveText('Two endpoints')
  for (const width of [1366, 820, 390, 320]) {
    await page.setViewportSize({ width, height: 850 })
    await group('Scoring question', 'All actions').click()
    await group('Evidence per moment', 'Two endpoints').click()
    await expect(page.locator('.move-values b')).toHaveText(['62', '16', '9'])
    await group('Scoring question', 'Direction').click()
    await expect(page.locator('.move-values b')).toHaveText(['30', '0', '0'])
    await expect(page.locator('.move-method')).toContainText('3 false direction calls')
    await expect(page.locator('.move-matrix')).toBeVisible()
    const matrixSpill = await page
      .locator('.move-matrix')
      .evaluate((el) => el.scrollWidth - el.clientWidth)
    assert.equal(matrixSpill, 0)
    await screen(width === 1366 ? 'direction' : width === 390 ? 'action-mobile' : undefined)
    await group('Scoring question', 'Hand activity').click()
    await group('Evidence per moment', 'One still').click()
    await expect(page.locator('.move-values b')).toHaveText(['42', '3', '0'])
    await page.getByLabel('Reader setup').selectOption('forward')
    await button('Inspecting shelf').click()
    await expect(page.locator('.move-row')).toContainText('9 / 15')
    await group('Evidence per moment', 'Still first').click()
    await expect(page.locator('.move-method')).toContainText('129 requests')
    await page.getByLabel('Paired comparison').selectOption('3')
    await expect(page.locator('.move-counts b')).toHaveText(['7', '7', '58', '15'])
    await page.getByLabel('Paired comparison').selectOption('0')
    await expect(page.locator('.move-counts b')).toHaveText(['5', '2', '60', '20'])
  }
  await page.reload()
  await expect(page.locator('.move-method h2')).toHaveText('Still first')
  assert.equal(JSON.parse(await download('Follow-up counts')).presentations, 261)
  assert.equal(JSON.parse(await download('Pilot counts')).presentations, 84)

  await page.setViewportSize({ width: 1366, height: 900 })
  await page.getByRole('link', { name: 'Try a clip', exact: true }).click()
  await button('Open video').waitFor()
  await button('Use transfer example').click()
  await expect(page.locator('.act-video-side .mono')).toContainText('1.950 s')
  await expect(button('Capture five frames')).toBeEnabled()
  await button('Capture five frames').click()
  await expect(confirm).toBeEnabled()
  await expect(page.locator('.lab-strip button')).toHaveCount(5)
  await expect(page.getByLabel('Shelf position in the image')).toHaveValue('right')
  await screen('transfer-review')
  await button('Clear files').click()
  const video = page.getByLabel('Select local video')
  await video.setInputFiles({
    name: 'private-operator.mp4',
    mimeType: 'video/mp4',
    buffer: Buffer.from('#EXTM3U'),
  })
  await expect(page.getByRole('alert')).toContainText('decoded')
  await button('Change file').click()
  await video.setInputFiles({
    name: 'private-operator.mp4',
    mimeType: 'video/mp4',
    buffer: readFileSync('demo/scene.mp4'),
  })
  await expect(button('Capture five frames')).toBeEnabled()
  await page.locator('.act-video video').evaluate((el) => (el.currentTime = 1))
  await expect(page.locator('.act-video-side .mono')).toContainText('1.000 s')
  await button('Capture five frames').click()
  await expect(confirm).toBeDisabled()
  await expect(page.locator('.lab-strip button')).toHaveCount(5)
  await setShelf('right')
  await confirm.click()
  await expect(button('Download review ZIP')).toBeDisabled()
  await page.getByRole('checkbox', { name: /permission to export/ }).check()
  const full = await packet('5 frames', 5)
  const ends = await packet('2 endpoints', 2)
  const still = await packet('1 still', 1)
  assert.equal(new Set([full.check, ends.check, still.check]).size, 3)
  assert.deepEqual(ends.data['1.png'], full.data['1.png'])
  assert.deepEqual(ends.data['2.png'], full.data['5.png'])
  assert.deepEqual(still.data['1.png'], full.data['3.png'])
  await accept(ends.check, 'unknown')
  await expect(page.getByRole('alert')).toContainText('different selection')
  await accept(still.check, 'shelf')
  await expect(page.locator('.lab-result')).toContainText('Looking at shelf')
  await group('Number of images', '2 endpoints').click()
  await accept(ends.check, 'unknown')
  await expect(page.locator('.lab-result')).toContainText('Insufficient')
  await group('Number of images', '5 frames').click()
  await accept(full.check, 'shelf')
  await expect(page.locator('.lab-record h2')).toContainText('3 of 3')
  await screen('clip')
  await button('Clear files').click()
  await page.getByRole('dialog').getByRole('button', { name: 'Cancel' }).click()
  const report = JSON.parse(await download('Save results JSON'))
  assert.equal(report.origin, 'unverified import')
  assert.equal(report.side, 'right')
  assert.equal(report.times_seconds.length, 5)
  assert.deepEqual(
    report.readings.map((r) => r.positions),
    [[3], [1, 5], [1, 2, 3, 4, 5]],
  )
  assert.deepEqual(
    report.readings.map((r) => r.choice),
    ['shelf', 'unknown', 'shelf'],
  )
  assert.ok(!JSON.stringify(report).includes('private-operator') && JSON.stringify(report).length < 1600)
  await button('Pick another moment').click()
  await expect(page.getByRole('dialog')).toContainText('Check that the results file was saved')
  await button('Discard').click()
  await expect(page.locator('.act-video-side .mono')).toContainText('1.000 s')
  await button('Change file').click()
  await page.setViewportSize({ width: 360, height: 780 })
  const photos = page.getByLabel('Select five pictures')
  const inputs = readdirSync('demo/stills')
    .filter((name) => name.endsWith('.jpg'))
    .sort()
    .slice(0, 5)
    .map((name) => 'demo/stills/' + name)
  await photos.setInputFiles(inputs.slice(0, 3))
  await expect(page.getByRole('alert')).toContainText('exactly five')
  await photos.setInputFiles(inputs)
  await expect(page.locator('.lab-frames')).toContainText('Time unverified')
  await button('Inspect frame 3').click()
  await button('Earlier').click()
  await expect(button('Inspect frame 2')).toHaveAttribute('aria-pressed', 'true')
  await setShelf('right')
  await screen('ordered-photos')
  await confirm.click()
  const code = await getCheck()
  await expect(page.locator('.lab-packet pre')).toHaveText(/Timing has not been verified/)
  await page.getByLabel('Reader reply').fill('{"choice":"')
  await page.getByRole('link', { name: 'Look & reach' }).click()
  await expect(page.getByRole('dialog')).toContainText('Discard unsaved')
  await button('Cancel').click()
  await expect(page.getByLabel('Reader reply')).toHaveValue('{"choice":"')
  await accept(code, 'withdraw')
  await expect(page.locator('.lab-result')).toContainText('Hand away')
  await screen('small')
  await button('Remove reply').click()
  await button('Discard').click()
  await expect(page.locator('.lab-record h2')).toContainText('0 of 3')
  await button('Clear files').click()
  await button('Open video').waitFor()
  assert.deepEqual(issues, [])
  console.log(
    'Offline actions · six poses, four films, plan rules, motion reversal, unknown history, five return methods, scrub and clock controls, real can locations and threshold replay, 66 location pairs, 8 alert rules, cutoff sweep, four widths, three sources, motion counts, three ZIPs, 1/2/5 exact PNG matches, invalid inputs, permission, discard and anonymous export verified',
  )
} finally {
  await browser.close()
}

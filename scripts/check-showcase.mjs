import { chromium } from '@playwright/test'
import { existsSync, mkdirSync, readFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import { resolve } from 'node:path'
import assert from 'node:assert/strict'
const file = resolve(process.argv[2] ?? 'release/Sightline.html')
const destination = resolve(process.argv[3] ?? '.local/showcase')
mkdirSync(destination, { recursive: true })
const channel =
  process.env.PLAYWRIGHT_CHANNEL ??
  (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined)

// Leave the real HTML parser open after the module. A fast file cache must not
// make this check depend on winning a race against DOMContentLoaded.
async function checkEarlyNavigation(page) {
  const thumbnails = await page.evaluateHandle(() => {
    const scripts = [...document.scripts]
    const module = scripts.find((s) => s.type === 'module')
    if (!module?.async) throw Error('Expected an early offline module')
    const first = scripts.slice(0, scripts.indexOf(module) + 1).map((s) => s.outerHTML)
    const { assets } = JSON.parse(document.getElementById('sightline-demo').textContent)
    const later = Object.entries(assets)
      .filter(([path]) => path.startsWith('/api/media/') && path.endsWith('/frame.webp'))
      .map(([, item]) => document.getElementById(item.base85).outerHTML)
    const head = document.head.outerHTML
    document.open()
    document.write('<!doctype html><html lang="en">' + head + '<body><div id="root"></div>')
    for (const tag of first) document.write(tag)
    return later
  })
  // The current hash is still #/library. Its thumbnails have not arrived yet.
  const loading = page.getByText('Loading offline examples…', { exact: true })
  await loading.waitFor()
  const button = (name) => page.getByRole('button', { name, exact: true })
  await page.getByRole('link', { name: 'Example report', exact: true }).click()
  await page.waitForFunction(() => document.querySelector('.sl-player video')?.readyState >= 2)
  await button('Help and privacy').click()
  assert.match(await page.getByText('Third-party notices').getAttribute('href'), /^blob:/)
  await button('Close dialog').click()
  await page.evaluate(() => {
    location.hash = '/shopper'
  })
  await page.locator('.sh-stage img').evaluate((img) => img.decode())
  await button('Pair 1 · Same row').press('Enter')
  await button('Play visit').click()
  await page.waitForFunction(() => document.querySelector('video')?.paused === false)
  await page.evaluate(() => {
    location.hash = '/actions'
    location.hash = '/photos/sample'
    location.hash = '/library'
  })
  await loading.waitFor()
  await page.evaluate((tags) => {
    for (const tag of tags) document.write(tag)
    document.write('</body></html>')
    document.close()
  }, thumbnails)
  await thumbnails.dispose()
  await page.waitForFunction(() => {
    const images = [...document.querySelectorAll('.library-item img')]
    return images.length === 3 && images.every((img) => img.naturalWidth > 0)
  })
}

const browser = await chromium.launch({ channel })
try {
  const context = await browser.newContext({
    offline: true,
    viewport: { width: 1440, height: 940 },
    acceptDownloads: true,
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
  page.setDefaultTimeout(12000)
  const btn = (name) => page.getByRole('button', { name, exact: true })
  const goto = async (name) => page.getByRole('link', { name, exact: true }).click()
  const research = async (name) => {
    await btn('Research tools').click()
    await goto(name)
  }
  const capture = async (name) => {
    await page.evaluate(() => document.fonts.ready)
    await page.screenshot({ path: resolve(destination, name + '.png'), fullPage: true })
  }
  const size = async (width, height = 880) => {
    await page.setViewportSize({ width, height })
    assert.equal(
      await page.evaluate(() => document.body.scrollWidth - window.innerWidth),
      0,
      'Horizontal overflow at ' + width + ' on ' + page.url(),
    )
  }
  await page.goto(pathToFileURL(file).href)
  await page.waitForFunction(() => document.querySelector('.sl-player video')?.readyState >= 2)
  const player = page.locator('.sl-player video')
  assert.equal(await player.evaluate((v) => v.duration), 12)
  assert.match(await player.evaluate((v) => v.currentSrc), /^blob:/)
  assert.equal(await btn('Astra').getAttribute('aria-pressed'), 'true')
  assert.equal(await page.getByRole('link', { name: 'History', exact: true }).count(), 0)
  assert.equal(await btn('Connect OpenAI').count(), 0)
  await capture('report')
  await size(390, 844)
  await capture('report-mobile')
  await btn('Gaze-LLE').click()
  assert.equal(await btn('Gaze-LLE').getAttribute('aria-pressed'), 'true')
  assert.equal(await page.locator('.sl-ticks button').count(), 12)
  assert.equal(await page.locator('.sl-event-main').count(), 0)
  await btn('Play video').click()
  await page.waitForFunction(() => document.querySelector('.sl-player video')?.currentTime > 0.15)
  await btn('Pause video').click()
  await size(1440, 940)
  await goto('Experiments')
  await goto('Compare the animations')
  await page.locator('.sh-stage img').evaluate((img) => img.decode())
  await capture('shopper')
  await size(390, 844)
  await capture('shopper-mobile')
  await size(1440, 940)
  await btn('Pair 1 · Same row').click()
  await page.locator('.sh-stage img').evaluate((img) => img.decode())
  await capture('shopper-switch')
  await research('Workspace')
  await page.getByText('Attention by zone').waitFor()
  assert.equal(await btn('New analysis').count(), 0)
  await page.waitForFunction(() => document.querySelector('video')?.readyState >= 2)
  await page.getByText('Astra · video', { exact: true }).first().waitFor()
  await capture('workspace')
  await page.getByText('Full-clip heatmap', { exact: true }).waitFor()
  await btn('%').click()
  const ms = await page.locator('.split-values b').allTextContents()
  assert.equal(
    ms.reduce((sum, v) => sum + parseFloat(v), 0),
    100,
  )
  await btn('Time').click()
  await size(375, 667)
  await page.getByRole('button', { name: /^B1 Oat milk/ }).scrollIntoViewIfNeeded()
  await page.getByRole('button', { name: /^B1 Oat milk/ }).click()
  await page.waitForFunction(() => {
    const video = document.querySelector('video').getBoundingClientRect()
    return video.top >= -1 && video.bottom <= innerHeight + 1
  })
  await btn('Clear zone').click()
  await btn('Compare').click()
  const table = page.locator('.comparison-table')
  await table.locator('td').first().waitFor()
  const widthCheck = await table.evaluate((e) => e.scrollWidth - e.clientWidth)
  assert.ok(widthCheck <= 1, 'Mobile comparison must fit without sideways scrolling')
  await page.evaluate(() => document.fonts.ready)
  await page.screenshot({ path: resolve(destination, 'mobile-comparison.png') })
  await btn('Close dialog').click()
  await size(1440, 940)
  await page.locator('.lane').first().getByRole('button').first().click()
  await page.evaluate(() => window.scrollTo(0, 0))
  const options = await page
    .getByRole('combobox', { name: 'Compare with' })
    .locator('option')
    .allTextContents()
  assert.ok(
    options.includes('Gaze-LLE · detector · Sample') && options.includes('Gaze-LLE · flow · Sample'),
  )
  await btn('Play').click()
  await page.waitForFunction(() => document.querySelector('video').currentTime > 0.25)
  await btn('Pause').click()
  await btn('Help and privacy').click()
  await btn('Close dialog').click()
  await btn('Export analysis').click()
  await btn('Shelf report').click()
  await btn('Totals JSON').waitFor()
  assert.equal(await btn('Save report').count(), 0)
  await capture('totals')
  await page.locator('.ranking summary').click()
  const target = page.getByLabel('Give unknowns to another zone')
  assert.equal(await target.inputValue(), 'B2')
  await page.getByText(/it would move ahead of A2/).waitFor()
  await capture('ranking')
  await target.selectOption('A1')
  await page.getByText(/it would still trail A2/).waitFor()
  const totals = page.waitForEvent('download')
  await btn('Totals JSON').click()
  const shelf = await totals
  assert.ok(shelf.suggestedFilename().endsWith('.json'))
  assert.equal(await shelf.failure(), null)
  const storedTotals = JSON.parse(readFileSync(await shelf.path(), 'utf8'))
  assert.equal(storedTotals.unknown_ms, 4000)
  assert.equal(storedTotals.unscored_shelf_ms, 500)
  assert.equal(storedTotals.scorable_ms, 15500)
  assert.equal(storedTotals.zones.find((z) => z.id === 'A2').scored_ms, 5000)
  await page.locator('.shelf-support summary').click()
  assert.match(await page.locator('.shelf-support table').innerText(), /A2.+5\.00s.+0\.50s/)
  assert.equal(storedTotals.zones.find((z) => z.id === 'B2').duration_ms, 3500)
  assert.equal(storedTotals.zones.find((z) => z.id === 'A1').duration_ms, 1000)
  await btn('Close dialog').click()
  await btn('Export analysis').click()
  const promise = page.waitForEvent('download')
  await page.getByText('Sample CSV').click()
  const receipt = await promise
  assert.ok(receipt.suggestedFilename().endsWith('.csv'))
  assert.equal(await receipt.failure(), null)
  await page.pdf({
    path: resolve(destination, 'report.pdf'),
    format: 'A4',
    printBackground: true,
    preferCSSPageSize: true,
  })
  await btn('Compare').click()
  await page.getByText('Sample evidence').waitFor()
  await btn('Unscored').click()
  assert.equal(await page.locator('.evidence tbody tr').count(), 9)
  await page.getByText('Time by target and reference', { exact: true }).click()
  await capture('comparison')
  await btn('Close dialog').click()
  await btn('Choose analysis').click()
  await btn('Gaze-LLE · detector · Sample').click()
  for (const width of [320, 345, 375, 390, 399, 412]) {
    await size(width, 740)
    await btn('Study options').click()
    const rect = await page.locator('.actions .popover').boundingBox()
    assert.ok(rect.x >= 0 && rect.x + rect.width <= width, 'Options outside screen at ' + width)
    await page.keyboard.press('Escape')
  }
  await btn('Choose analysis').click()
  await btn('Astra · video · Sample').click()
  await size(1280, 768)
  await capture('laptop')
  for (const width of [320, 375, 390, 440, 710, 770, 820, 888, 950, 1000, 1100, 1300]) await size(width)
  await size(390, 844)
  await capture('mobile')
  await btn('Export analysis').click()
  await btn('Shelf report').click()
  await btn('Totals JSON').waitFor()
  await size(320, 720)
  await capture('mobile-totals')
  await btn('Close dialog').click()
  await size(390, 844)
  await goto('Try the steady-head test')
  await btn('Inspect eye movement').click()
  await btn('Watch sample 00:02.75').waitFor()
  assert.equal(await page.locator('.eye-series button').count(), 4)
  await size(1440, 940)
  await capture('eye-detail')
  await btn('Watch sample 00:02.75').click()
  await page.waitForFunction(() => document.querySelector('video')?.currentTime === 2.75)
  await capture('steady')
  await research('Photos')
  await goto('Inspect 12 synthetic examples')
  await page.getByRole('heading', { name: 'One photo at a time' }).waitFor()
  const count = await page.locator('.example-strip button').count()
  assert.equal(count, 12)
  await page.waitForFunction(() =>
    Array.from(document.querySelectorAll('.examples img')).every(
      (p) => p.complete && p.naturalWidth > 0,
    ),
  )
  await capture('photos')
  await btn('Try a blind read').click()
  await btn('A2 · Blood orange').click()
  await page.getByText('Your call', { exact: true }).waitFor()
  await btn('Next photo').click()
  assert.equal(await page.getByText('Your call', { exact: true }).count(), 0)
  await btn('Show all estimates').click()
  for (const width of [320, 390, 432, 701, 780, 815, 920, 950]) await size(width)
  await size(390, 844)
  await capture('mobile-photos')
  // Switch between different clips through sample links.
  if (count === 12) {
    await btn('Head turns').click()
    await btn('Open photo 2').click()
    await goto('Watch at 00:02.75')
    await page.waitForFunction(() => document.querySelector('video')?.currentTime === 2.75)
    assert.equal(await page.locator('.study-heading h1').innerText(), 'Chilled drinks')
    await research('Photos')
    await goto('Inspect 12 synthetic examples')
    await btn('Steady head').click()
    await btn('Open photo 11').click()
    await goto('Watch at 00:05.25')
    await page.waitForFunction(() => document.querySelector('video')?.currentTime === 5.25)
    assert.match(await page.locator('.study-heading h1').innerText(), /Steady head/)
  }
  await research('Shelf swap')
  await page.getByText('Target consistency').waitFor()
  await page.waitForFunction(() =>
    Array.from(document.querySelectorAll('video')).every((v) => v.readyState >= 2),
  )
  await capture('mobile-swap')
  await size(1440)
  await btn('Next pair').click()
  await page.waitForFunction(() =>
    Array.from(document.querySelectorAll('video')).every((v) => v.currentTime === 0.75),
  )
  await capture('swap')
  await btn('By product').click()
  const orange = page.getByRole('row', { name: /Blood orange/ })
  await orange.getByText('−4.5s', { exact: true }).waitFor()
  assert.match(await orange.innerText(), /A2\s+5\.5s\s+A1\s+1\.0s/)
  await capture('swap-product')
  for (const width of [320, 375, 430, 710, 854, 940]) await size(width)
  await size(1440)
  await btn('By zone').click()
  await btn('Gaze-LLE · flow').click()
  await page.waitForFunction(() =>
    Array.from(document.querySelectorAll('video')).every((v) => v.currentTime === 4.25),
  )
  await page.getByText('Estimates differ', { exact: true }).first().waitFor()
  await capture('swap-change')
  await btn('Gaze-LLE · detector').click()
  await page.getByText('9 of 13 paired answers', { exact: false }).waitFor()
  await btn('Astra · frames').click()
  await page.getByText('31 of 31 paired answers', { exact: false }).waitFor()
  await research('Benchmark')
  await page.getByText('Images all three answered').waitFor()
  const scores = page.locator('.shared-score small')
  assert.deepEqual(await scores.allTextContents(), ['263 / 375', '223 / 375', '230 / 375'])
  await page.getByLabel('Compare models').selectOption('astra_gaze')
  await page.getByText('Images both answered').waitFor()
  assert.deepEqual(await scores.allTextContents(), ['279 / 395', '239 / 395'])
  await capture('paired')
  await size(390, 840)
  await capture('mobile-benchmark')
  await btn('Inside bay only').click()
  await page.getByText('130 / 226', { exact: true }).waitFor()
  const pairedExport = page.waitForEvent('download')
  await btn('Download results').click()
  const pairedFile = await pairedExport
  assert.equal(pairedFile.suggestedFilename(), 'sightline-paired-full-on-shelf.json')
  const exported = JSON.parse(readFileSync(await pairedFile.path(), 'utf8'))
  assert.equal(exported.paired_filter, 'on_shelf')
  assert.deepEqual(exported.methods, ['astra', 'gaze'])
  assert.equal(exported.shared_answers, 226)
  assert.equal(exported.shared_resolution.answered, 226)
  assert.equal(exported.shared_resolution.astra[3], 130)
  assert.equal(exported.shared_resolution.gaze[3], 104)
  for (const model of ['astra', 'gaze', 'page']) assert.equal(exported.all_photos[model].total, 512)
  await btn('Shelf bias').click()
  await page.getByText('Column totals').waitFor()
  for (const width of [320, 375, 425, 767, 866, 940]) await size(width)
  await size(390, 844)
  await capture('mobile-bias')
  await size(1440)
  await capture('bias')
  await btn('Moving shoppers').click()
  await page.getByText('Can we follow a moving shopper?').waitFor()
  await capture('moving')
  await btn('Second half').click()
  await btn('Optical flow').click()
  await page.getByText('65 / 117', { exact: true }).waitFor()
  await btn('Outside bay').click()
  await page.getByText('6 / 9', { exact: true }).waitFor()
  await btn('Head detector').click()
  await page.locator('.transfer-joint').getByText('PaGE', { exact: true }).waitFor()
  await page.getByLabel('Compare models').selectOption('astra_gaze')
  await page.getByText('27 / 51', { exact: true }).waitFor()
  await page.locator('.transfer-joint').getByText('38 / 51', { exact: true }).waitFor()
  const flow = page.getByRole('row', { name: /Gaze-LLE · flow/ })
  await flow.getByText('9 / 105', { exact: true }).first().waitFor()
  assert.equal(await flow.getByText('9 / 105', { exact: true }).count(), 2)
  const transferFile = page.waitForEvent('download')
  await page.getByText('Download results', { exact: true }).click()
  const transfer = await transferFile
  assert.equal(transfer.suggestedFilename(), 'retail-gaze-results.json')
  assert.equal(await transfer.failure(), null)
  for (const width of [320, 350, 390, 432, 600, 655, 678, 722, 790, 855, 932, 978, 1010, 1100])
    await size(width)
  await size(390, 844)
  await capture('mobile-moving')
  await size(1440)
  await btn('Local diagnostics').click()
  assert.equal(await btn('Gaze-LLE').getAttribute('aria-pressed'), 'true')
  await page.getByText('Where the model gets confused').waitFor()
  await size(1440)
  await capture('benchmark')
  await research('Library')
  await page.getByRole('heading', { name: 'Study library' }).waitFor()
  assert.equal(await page.locator('.library-item').count(), 3)
  await capture('library')
  await checkEarlyNavigation(page)
  assert.deepEqual(errors, [])
  await context.close()
} finally {
  await browser.close()
}
console.log(
  'PASS: offline example report, model switch, no network, video, controls, downloads, print, comparison, studies, diagnostics, library and responsive sizes.',
)

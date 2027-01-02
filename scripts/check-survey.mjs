import { chromium } from '@playwright/test'
import { existsSync, mkdirSync, readFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import { resolve } from 'node:path'
import assert from 'node:assert/strict'
const file = resolve(process.argv[2] ?? 'release/Sightline.html')
const destination = resolve(process.argv[3] ?? '.local/retail-qa')
mkdirSync(destination, { recursive: true })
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
  await page.goto(pathToFileURL(file).href + '#/photos')
  await btn('A2, 95 photos, 18.6%').waitFor()
  const trace = page.locator('.survey-trace')
  const values = () => page.locator('.survey-parts b').allTextContents()
  const check = async (re) => assert.match(await trace.innerText(), re)
  const model = async (which) =>
    page.getByRole('group', { name: 'Photo estimator' }).getByText(which, { exact: true }).click()
  assert.deepEqual(await values(), ['312', '199', '1'])
  await check(/55 of 95/)
  await size(1366, 768)
  await capture('photo-shelf')
  await btn('79 targets').click()
  await check(/24 of 79/)
  await page.locator('.survey-parts button').last().click()
  await check(/targets in photos without/)
  await btn('A2, 95 photos, 18.6%').click()
  await btn('60 · Benchmark').click()
  assert.deepEqual(await values(), ['37', '23', '0'])
  await btn('60 · Photo survey').click()
  assert.deepEqual(await values(), ['23', '19', '18'])
  await capture('photo-app')
  const viewpoint = page.getByLabel('Camera', { exact: true })
  await viewpoint.selectOption('0')
  assert.deepEqual(await values(), ['8', '11', '11'])
  await viewpoint.selectOption('1')
  assert.deepEqual(await values(), ['15', '8', '7'])
  await btn('A2, 11 photos, 36.7%').click()
  await model('Gaze-LLE')
  assert.match(page.url(), /set=survey&model=gaze&camera=1&show=targets$/)
  await page.reload()
  await trace.waitFor()
  assert.equal(await viewpoint.inputValue(), '1')
  assert.match(await trace.locator('[aria-pressed=true]').innerText(), /targets/)
  await viewpoint.selectOption('-1')
  assert.deepEqual(await values(), ['23', '22', '15'])
  const downloaded = page.waitForEvent('download')
  await btn('Study matrix JSON').click()
  const data = JSON.parse(readFileSync(await (await downloaded).path(), 'utf8'))
  assert.equal(data.photos, 60)
  assert.equal(data.counts.hits, 30)
  assert.equal(data.counts.falseShelf, 2)
  assert.equal(
    data.reference_by_estimate.flat().reduce((n, v) => n + v, 0),
    data.photos,
  )
  assert.equal(data.counts.unknown, 15)
  assert.equal(data.counts.wrong, 15)
  await model('Astra · Codex')
  for (const width of [320, 360, 375, 390, 414, 500, 699, 760, 800, 924, 926, 1024, 1120, 1330, 1450]) {
    await size(width, 800)
    if ([320, 390, 926].includes(width)) await capture('photo-dashboard-' + width)
  }
  await size(1280, 920)
  await goto('Try a blind read')
  await btn('Reveal without guessing').click()
  await page.getByRole('link', { name: 'Watch at 00:02.75' }).waitFor()
  await goto('Explore 512 retail photos')
  await goto('Inspect 12 synthetic examples')
  await btn('Open photo 12').waitFor()
  assert.equal(await page.locator('.example-strip button').count(), 12)
  await btn('Research tools').click()
  await goto('Workspace')
  await goto('Try one photo')
  await btn('Reveal without guessing').click()
  await page.getByRole('link', { name: 'Watch at 00:02.75' }).waitFor()
  await capture('quick-reveal')
  await goto('See how Astra did on 60 retail photos')
  await trace.waitFor()
  await check(/10 of 12/)
  await btn('12 targets').click()
  await check(/2 of 12/)
  await page.goBack()
  await btn('Reveal without guessing').waitFor()
  await btn('Reveal without guessing').click()
  await goto('Compare two rows')
  await btn('Show a miss').waitFor()
  await size(1366, 768)
  await capture('row-start')
  assert.match(await page.locator('.row-answer').innerText(), /Match/)
  await btn('Combine six cells Unknown').click()
  assert.equal(await page.locator('.example-frame polygon').count(), 6)
  assert.match(await page.locator('.row-answer').innerText(), /Withheld/)
  await btn('Show a miss').click()
  assert.equal(await page.locator('.example-frame polygon').count(), 2)
  assert.match(await page.locator('.row-answer').innerText(), /Miss/)
  await btn('Camera 1').click()
  const info = page.locator('.row-evidence')
  assert.match(await info.innerText(), /Of 5 lower-row calls, 2 matched/)
  await info.locator('summary').click()
  assert.match(await info.innerText(), /18.3 points/)
  for (const w of [320, 360, 390, 520, 710, 930, 955, 1030, 1240, 1366, 1470]) {
    await size(w, 800)
    if ([320, 390, 955, 1366].includes(w)) await capture('row-miss-' + w)
  }
  const event = page.waitForEvent('download')
  await btn('Study JSON').click()
  const saved = JSON.parse(readFileSync(await (await event).path(), 'utf8'))
  assert.equal(saved.scores.all.direct.correct, 45)
  assert.deepEqual(saved.scores.all.changes[2], [6, 2, 10])
  await page.reload()
  await btn('Show another miss').waitFor()
  assert.match(await info.innerText(), /Of 5 lower-row calls, 2 matched/)
  assert.deepEqual(errors, [])
  await context.close()
  console.log(
    'Verified retail counts, camera filters, reference traces, exported file, offline and responsive behavior.',
  )
} finally {
  await browser.close()
}

/** Capture a local, network-disabled walkthrough. The installed shots come from
 * python -m scripts.shopper_story. Run with --stills to check the framing first.
 */
import { execFileSync } from 'node:child_process'
import { chromium, expect } from '@playwright/test'
import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { createHash } from 'node:crypto'
import assert from 'node:assert/strict'

const file = resolve(
  process.argv.includes('--candidate')
    ? (process.env.SIGHTLINE_TEST_HTML ?? '.local/candidate/Sightline.html')
    : 'release/Sightline.html',
)
const out = resolve('.local/tour')
const stills = process.argv.includes('--stills')
const fps = 24
const viewport = { width: 1280, height: 920 }
const scale = 1.5
mkdirSync(out, { recursive: true })
const info = {
  fps,
  scale,
  viewport,
  stills,
  source: createHash('sha256').update(readFileSync(file)).digest('hex'),
  shots: {},
}

const sha = (path) => createHash('sha256').update(readFileSync(path)).digest('hex')
if (process.argv.includes('--installed')) {
  const parent = resolve('.local/shopper-proof')
  const repeat = 'Repeat python -m scripts.shopper_story after rebuilding the app.'
  const name = readFileSync(resolve(parent, 'last-verified.txt'), 'utf8').trim()
  assert.match(name, /^replay-[a-z0-9_-]+$/)
  const capture = resolve(parent, name)
  const read = (filename) => JSON.parse(readFileSync(resolve(capture, filename), 'utf8'))
  const { schema, summary, browser, reopened, ui, screenshots } = read('manifest.json')
  assert.equal(schema, 'sightline-shopper-proof-v1')
  assert.equal(summary.visits, 14)
  assert.equal(summary.posts, 1)
  assert.equal(summary.reopened_posts, 0)
  assert.equal(summary.sqlite.customer_reports, 1)
  assert.equal(summary.export_bytes, 1480)
  assert.deepEqual(summary.report, JSON.parse(readFileSync('docs/visit-counts.json', 'utf8')))
  for (const filename of ['counts.json', 'reopened.json'])
    assert.equal(sha(resolve(capture, filename)), summary.counts_sha256)
  assert.equal(browser.counts_sha256, reopened.counts_sha256)
  assert.equal(reopened.counts_sha256, summary.counts_sha256)
  assert.equal(reopened.posts.length, 0)
  assert.ok(ui['index.html'])
  for (const [path, hash] of Object.entries(ui)) {
    assert.ok(/^(?:assets\/)?[a-zA-Z0-9_.-]+$/.test(path))
    assert.equal(sha(resolve('dist', path)), hash, repeat)
  }
  const installed = { ...browser.shots, ...reopened.shots }
  for (const k of ['choose', 'replies', 'save', 'reopened']) {
    const filename = k + '.png'
    assert.equal(installed[k]?.filename, filename, repeat)
    const path = resolve(capture, filename)
    assert.equal(sha(path), screenshots[filename], repeat)
    copyFileSync(path, resolve(out, filename))
    info.shots[k] = installed[k]
    if (k === 'replies') {
      // Keep the checked answer and both marked pictures large enough to read.
      const { panel, answer, action } = info.shots[k].regions
      const top = answer.y - 9
      assert.ok(top >= panel.y && action.y + action.height <= panel.y + panel.height)
      info.shots[k].regions.panel = { ...panel, y: top, height: panel.y + panel.height - top }
    }
  }
  info.installed = true
}
const python =
  process.env.SIGHTLINE_PYTHON ??
  resolve(process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python')
execFileSync(python, ['-m', 'scripts.tour_frames', ...(stills ? ['--stills'] : [])], {
  stdio: 'inherit',
  windowsHide: true,
})
for (const key of ['motion', 'four']) {
  const seq = Array.from({ length: 168 }, (_, i) => key + '-' + String(i).padStart(3, '0') + '.jpg')
  info.shots[key] = {
    filename: seq[100],
    regions: {},
    width: 1280,
    height: 720,
    scale: 1,
    ...(stills ? {} : { sequence: seq }),
  }
}
const channel =
  process.env.PLAYWRIGHT_CHANNEL ??
  (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined)
const browser = await chromium.launch({ channel })
try {
  const ctx = await browser.newContext({
    viewport,
    deviceScaleFactor: scale,
    offline: true,
    reducedMotion: 'reduce',
  })
  const page = await ctx.newPage()
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('request', (r) => {
    if (/^https?:/.test(r.url())) errors.push('Unexpected network access')
  })
  page.setDefaultTimeout(30000)
  const btn = (name) => page.getByRole('button', { name, exact: true })
  const tick = async () =>
    page.evaluate(
      () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => r(true)))),
    )

  const nav = (view) => page.locator('.sh-tabs a[href="#/shopper' + (view ? '?view=' + view : '') + '"]')
  const stage = page.locator('.sh-player > .sh-stage > img')
  async function ready() {
    await expect(stage).toHaveJSProperty('naturalWidth', 1280)
    await stage.evaluate((img) => img.decode())
    await tick()
  }
  async function shot(key, selectors, panelKeys = []) {
    assert.ok(!Object.hasOwn(info.shots, key), 'Duplicate shot ' + key)
    await page.mouse.move(3, 3)
    await page.evaluate(async () => {
      await document.fonts.ready
      window.scrollTo(0, 0)
    })
    await tick()
    const regions = {}
    for (const [name, selector] of Object.entries(selectors)) {
      const el = typeof selector === 'string' ? page.locator(selector) : selector
      const box = await el.first().boundingBox()
      assert.ok(box, key + ' missing ' + name)
      regions[name] = Object.fromEntries(Object.entries(box).map(([k, v]) => [k, Math.round(v)]))
    }
    if (panelKeys.length) {
      const a = panelKeys.map((k) => regions[k])
      const x = Math.min(...a.map((r) => r.x)) - 14,
        y = Math.min(...a.map((r) => r.y)) - 14
      const width = Math.max(...a.map((r) => r.x + r.width)) + 14 - x,
        height = Math.max(...a.map((r) => r.y + r.height)) + 14 - y
      regions.panel = { x, y, width, height }
    }
    const filename = key + '.png'
    const bytes = await page.screenshot({
      path: resolve(out, filename),
      animations: 'disabled',
      fullPage: true,
    })
    info.shots[key] = {
      filename,
      regions,
      width: bytes.readUInt32BE(16) / scale,
      height: bytes.readUInt32BE(20) / scale,
    }
    console.log(key, JSON.stringify(regions.panel))
  }

  await page.goto(pathToFileURL(file).href + '#/shopper')
  await ready()
  await expect(page.locator('.sh-specific b')).toHaveText(['Berry', 'Apple'])
  await shot('open', { panel: '.sh-player', action: btn('Play visit') })
  await page.locator('.sh-switch button').first().click()
  await ready()
  await expect(page.locator('.sh-verdict strong')).toHaveText('2 / 2')
  const pair = {
    panel: '.sh-grid',
    action: page.locator('.sh-switch button').last(),
    score: '.sh-verdict',
  }
  await shot('same', pair)
  await pair.action.click()
  await ready()
  await expect(page.locator('.sh-verdict strong')).toHaveText('0 / 2')
  await shot('crossed', pair)
  await nav('counts').click()
  await btn('Visit details').click()
  const graph = {
    start: '.vp-matches',
    chart: '.vp-graph',
    action: page
      .getByRole('group', { name: 'Filter by item state' })
      .getByRole('button', { name: /Out and back/ }),
  }
  const list = page.locator('.vp-list a')
  await expect(list).toHaveCount(14)
  await shot('paths', graph, ['start', 'chart'])
  await graph.action.click()
  await page.getByRole('group', { name: 'Filter by first look' }).getByText('Upper row').click()
  await page.getByRole('group', { name: 'Filter by reached for' }).getByText('Lower row').click()
  await expect(list).toHaveCount(1)
  await shot('filtered', { ...graph, match: list }, ['start', 'chart', 'match'])
  await list.click()
  await ready()
  await expect(page.locator('.sh-reply summary .mono')).toHaveText(['A', 'BR'])
  await btn('Grip only').click()
  await ready()
  const shots = { panel: '.sh-check-grid', answer: '.sh-predictions', action: btn('Out and back') }
  const answer = page.locator('.sh-predictions .sh-signal').last().locator('b')
  await expect(answer).toHaveText(['Berry', 'Apple', 'No lift visible'])
  await shot('grip', shots)
  await shots.action.click()
  await page.locator('.sh-cues button').nth(3).click()
  await ready()
  await expect(answer).toHaveText(['Berry', 'Apple', 'Out and back'])
  await shot('lifted', shots)
  await shot('split', { panel: '.sh-reader', answer: '.sh-predictions' })
  const experiments = page.getByRole('navigation', { name: 'Reading experiments' })
  await experiments.getByRole('link', { name: 'With examples' }).click()
  await expect(page.locator('.ca-strip .gc-image[data-ready="ready"]')).toHaveCount(3)
  await expect(page.locator('.ca-replies b')).toHaveText(['Berry', 'Berry', 'Apple'])
  await shot('examples', { panel: '.ca-strip', answer: '.ca-replies' })
  await page.goto(pathToFileURL(file).href + '#/shopper?view=readings&part=elevation&test=pairs')
  const directions = page.locator('.pt-report .el-result')
  await expect(page.locator('.pt-report strong')).toHaveText(['119', '117'])
  await shot('change', { panel: directions.first(), score: directions.first().locator('.el-big') })
  await shot('control', { panel: directions.last(), score: directions.last().locator('.el-big') })
  await page.goto(pathToFileURL(file).href + '#/shopper?view=evidence&study=shelf')
  await expect(page.locator('.sr-code b')).toHaveText('NY')
  await btn('Show the middle pictures').click()
  await expect(page.locator('.sr-code b')).toHaveText('OY')
  await expect(page.locator('.sr-load strong')).toHaveText('−111.1 g')
  await page.locator('.sr-main img').evaluate((img) => img.decode())
  await shot('field', { panel: '.sr-main' })
  await page.goto(pathToFileURL(file).href + '#/shopper?view=evidence&study=motion&test=filter')
  await expect(page.locator('.mr-coverage b')).toHaveText(['98%', '18.7%'])
  await expect(page.locator('.mr-study .ss-rows button b')).toHaveText(['51', '50', '37'])
  await shot(
    'after',
    { rows: '.mr-study .ss-rows', score: page.locator('.mr-study .ss-rows button').nth(1) },
    ['rows'],
  )
  await page.getByRole('navigation', { name: 'Sources of evidence' }).getByText('Frame timing').click()
  const window = {
    panel: '.ec-time .se-layout',
    score: '.ec-time .ec-bars .ec-bar',
    action: btn('Before 2.5 s'),
  }
  const rates = page.locator('.ec-time .ec-bars').first()
  await expect(rates).toContainText('128 / 138')
  await shot('tight', window)
  await btn('Before 2.5 s').click()
  await btn('After 2.5 s').click()
  await expect(rates).toContainText('11 / 138')
  await shot('wide', window)
  await page.goto(pathToFileURL(file).href + '#/shopper?view=evidence&study=workcell')
  await expect(page.locator('.wc-picture')).toHaveAttribute('data-ready', 'ready')
  await expect(page.locator('.wc-current b')).toHaveText(['Plate', 'Tray side'])
  await expect
    .poll(() =>
      page
        .locator('.wc-picture video')
        .evaluate((v) => (v.seeking ? -1 : Math.floor(v.currentTime * 30))),
    )
    .toBe(85)
  await shot('measured', { film: '.wc-picture', cue: '.wc-current' }, ['film', 'cue'])
  await nav('').click()
  await ready()
  await page.locator('.sh-cues button').last().click()
  await ready()
  await shot('end', { panel: '.sh-player', cues: '.sh-cues' })
  assert.deepEqual(errors, [])
  writeFileSync(
    resolve(out, stills ? 'layout.json' : 'captures.json'),
    JSON.stringify(info, null, 2) + '\n',
  )
  console.log('Saved checked captures.')
} finally {
  await browser.close()
}

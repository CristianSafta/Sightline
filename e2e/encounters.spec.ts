import { expect, test, type Page } from '@playwright/test'
import { resolve } from 'node:path'
import type { Visit } from '../ui/encounters/data'
import { readFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'

const saved = JSON.parse(readFileSync(resolve('demo/encounters/report.json'), 'utf8')) as Visit

const movie = resolve('demo/encounters/two-drinks.mp4')
const preview = '/#/report/example'
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const model = (page: Page, name: string) =>
  page.getByRole('group', { name: 'Report model' }).getByRole('button', { name })
const video = (page: Page) => page.getByLabel('Shopper video', { exact: true })
const overflow = async (page: Page) => {
  const extra = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)
  if (extra > 1) {
    const widest = await page.evaluate(() =>
      Array.from(document.querySelectorAll('main *'))
        .filter((element) => element.getBoundingClientRect().right > innerWidth + 1)
        .map((element) => [element.tagName, element.className, element.parentElement?.className])
        .slice(0, 10),
    )
    console.warn('Overflowing elements', widest)
  }
  return extra
}
async function capture(page: Page, name: string) {
  const folder = process.env.SIGHTLINE_ENCOUNTER_SCREENSHOTS
  if (!folder) return
  await page.evaluate(async () => {
    await document.fonts.ready
    await Promise.all(Array.from(document.images, (image) => image.decode()))
  })
  await page.screenshot({ path: resolve(folder, name + '.png'), fullPage: true, animations: 'disabled' })
}

// Emulate only the server's safe metadata. The isolated test server has
// no credentials. Intercept every attempt to enqueue an analysis.
async function availableModels(page: Page, native = true, gaze = true) {
  await page.route('**/api/capabilities', async (route) => {
    const response = await route.fetch()
    await route.fulfill({
      json: {
        ...(await response.json()),
        astra: true,
        gaze,
        page: native || undefined,
        detector: true,
        encounter_video: native || undefined,
      },
    })
  })
  await page.route('**/api/openai/connection', (route) =>
    route.fulfill({ json: { source: 'session', revision: 14 } }),
  )
}
function videoVisit(): Visit {
  const visit = structuredClone(saved)
  visit.astra_mode = 'video'
  const reading = visit.lanes.astra!.result!
  const gaze_ms = reading.gaze.map((s) => s.ms)
  const full_ms = Array.from({ length: 144 }, (_, i) => Math.round((i * 1000) / 12)).filter(
    (ms) => ms !== gaze_ms[1],
  )
  gaze_ms[1] = 1000
  Object.assign(reading, {
    requests: 1,
    frames: full_ms.length,
    version: 'encounter-video-v1',
    video: { reads: 3, full_ms, gaze_ms, remote_deleted: true },
  })
  return visit
}
const offline = process.env.SIGHTLINE_TEST_HTML
test('paired frame benchmark shows verified views, cost and timing without paid calls', async ({
  page,
}) => {
  const submissions: string[] = []
  page.on('request', (req) => {
    if (req.method() === 'POST') submissions.push(req.url())
  })
  const { films, totals } = JSON.parse(readFileSync(resolve('docs/encounter-density.json'), 'utf8'))
  await page.goto(offline ? pathToFileURL(resolve(offline)).href + '#/experiments' : '/#/experiments')
  const study = page.locator('#frame-study')
  const modes = ['adaptive', 'dense']
  await expect(study.getByRole('row', { name: /Cost for all four/ }).getByRole('cell')).toHaveText(
    modes.map((m) => '$' + totals[m].cost_usd.toFixed(3)),
  )
  for (const film of ['A', 'B', 'C', 'D']) {
    const choice = study.getByRole('button', { name: film, exact: true })
    await choice.click()
    await expect(choice).toHaveAttribute('aria-pressed', 'true')
    for (const [i, m] of modes.entries()) {
      const row = study.locator('.sl-frame-row').nth(i)
      const stats = films[film][m]
      await expect(row).toContainText(stats.frames + ' / ' + stats.playback + ' frames')
      expect((await row.locator('path').getAttribute('d'))?.split('M').length).toBe(stats.frames + 1)
    }
  }
  await study.locator('summary').click()
  await expect(study.getByRole('row', { name: /Exact F1/ }).getByRole('cell')).toHaveText([
    '0.606',
    '0.606',
  ])
  for (const width of [1280, 390, 320]) {
    await page.setViewportSize({ width, height: 840 })
    expect(await study.evaluate((el) => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1)
    if (process.env.SIGHTLINE_ENCOUNTER_SCREENSHOTS)
      await study.screenshot({
        path: resolve(process.env.SIGHTLINE_ENCOUNTER_SCREENSHOTS, 'density-' + width + '.png'),
        animations: 'disabled',
      })
  }
  expect(submissions).toEqual([])
})

test('all four films replay in both modes without a new analysis or crossing evidence', async ({
  page,
}) => {
  test.setTimeout(60000)
  const submissions: string[] = []
  page.on('request', (request) => {
    if (!['GET', 'HEAD'].includes(request.method())) submissions.push(new URL(request.url()).pathname)
  })
  await page.goto(offline ? pathToFileURL(resolve(offline)).href + '#/experiments' : '/#/experiments')
  const studies = page.getByRole('navigation').getByRole('link', { name: 'Experiments' })
  await expect(page.getByRole('heading', { name: /could replay/ })).toBeVisible()
  const reach = page.locator('.sl-native-reach')
  await expect(reach).toContainText('96 gaze samples unclear')
  for (const [index, count] of [14, 9, 3].entries()) {
    const track = reach.locator('.sl-reach-track').nth(index)
    await expect(track.locator('i')).toHaveCount(20)
    await expect(track.locator('.matched')).toHaveCount(count)
  }
  const timing = reach.locator('summary')
  await timing.click()
  await expect(reach.getByRole('row', { name: /Inside interval/ }).getByRole('cell')).toHaveText([
    '14 / 20',
    '9 / 20',
    '3 / 20',
  ])
  await expect(reach.getByRole('row', { name: /Within/ }).getByRole('cell')).toHaveText([
    '16 / 20',
    '11 / 20',
    '5 / 20',
  ])
  if (process.env.SIGHTLINE_ENCOUNTER_SCREENSHOTS)
    await reach.screenshot({
      path: resolve(process.env.SIGHTLINE_ENCOUNTER_SCREENSHOTS, 'reach.png'),
      animations: 'disabled',
    })
  await timing.click()
  await page.getByText('How precise were the timestamps?').click()
  await expect(page.locator('.sl-video-study .sl-timing table')).toContainText('10 / 16')
  await expect(page.locator('.sl-video-study .sl-timing table')).toContainText('11 / 16')
  await button(page, 'End · 17.92 s').click()
  await expect(page.locator('.sl-film-pair img').first()).toHaveAttribute('alt', /both cans/)
  await button(page, '15.25 s').click()
  await capture(page, 'experiments')
  if (process.env.SIGHTLINE_ENCOUNTER_SCREENSHOTS)
    await page.locator('.sl-video-study').screenshot({
      path: resolve(process.env.SIGHTLINE_ENCOUNTER_SCREENSHOTS, 'comparison.png'),
      animations: 'disabled',
    })
  for (const [film, pickups, durationSeconds] of [
    ['A', 2, 12],
    ['B', 1, 12],
    ['C', 1, 18],
    ['D', 0, 18],
  ] as const) {
    await page.getByRole('link', { name: 'Video report for film ' + film }).click()
    await expect(page.locator('.sl-crumb')).toContainText('3D example ' + film)
    await expect(page.locator('.sl-toggle-bar')).toContainText('Native video')
    await expect
      .poll(() => video(page).evaluate((v) => (v as HTMLVideoElement).duration))
      .toBe(durationSeconds)
    const src = await video(page).getAttribute('src')
    expect(src).toBeTruthy()
    if (offline) expect(src).toMatch(/^blob:/)
    const labels = page.locator('.sl-event-main b')
    async function checkWithdrawal() {
      if (film !== 'B' && film !== 'D') return
      const path = page.locator('.sl-product').filter({ hasText: film === 'B' ? /green/i : /red/i })
      const note = path.getByRole('button', { name: /empty hand/ })
      await expect(note).toBeVisible()
      await expect(page.locator('.sl-conclusions')).toContainText('After contact')
      await note.click()
      await expect(page.locator('.sl-event[data-on=true]')).toContainText('empty hand')
      await expect(page.locator('.sl-frames canvas[data-ready]').first()).toBeVisible()
      await button(page, 'Heatmap').click()
    }
    await checkWithdrawal()
    await expect(labels.filter({ hasText: 'Picked up' })).toHaveCount(pickups)
    await expect(labels.filter({ hasText: 'Reached short' })).toHaveCount(durationSeconds === 18 ? 2 : 0)
    const access = page.locator('.sl-category').filter({ hasText: 'Access issues & dropped items' })
    await expect(access.locator('.sl-line span')).toHaveText(
      film === 'C' || film === 'D' ? '2' : 'None seen',
    )
    if (film === 'A' || film === 'B') {
      await model(page, 'PaGE').click()
      await expect(page.locator('.sl-toggle-bar')).toContainText('PaGE · 12 samples')
      await expect(page.locator('.sl-timeline')).toContainText('PaGE estimates attention only')
      await model(page, 'Gaze-LLE').click()
      await expect(page.locator('.sl-toggle-bar')).toContainText('Gaze-LLE · 12 samples')
      await model(page, 'Astra').click()
    } else {
      await expect(model(page, 'PaGE')).toHaveCount(0)
    }
    if (film === 'C') {
      await page.locator('.sl-event-main').filter({ hasText: 'Reached short' }).first().click()
      await expect(page.locator('.sl-frames canvas[data-ready]')).toHaveCount(6)
      await capture(page, 'reaches')
    }
    await page.getByRole('link', { name: 'See stills report' }).click()
    await expect(page.locator('.sl-toggle-bar')).toContainText('Selected stills')
    await expect(video(page)).toHaveAttribute('src', src!)
    await expect(labels.filter({ hasText: 'Picked up' })).toHaveCount(pickups)
    await checkWithdrawal()
    await page.getByRole('button', { name: /^Sample 1 at / }).click()
    await expect(page.locator('.sl-aim')).toHaveCount(durationSeconds === 12 ? 1 : 0)
    await model(page, 'Gaze-LLE').click()
    await expect(labels).toHaveCount(0)
    await studies.click()
  }
  expect(submissions).toEqual([])
})
test('research pictures and both reach films are available in this build', async ({ page }) => {
  const external: string[] = []
  page.on('request', (req) => {
    if (offline && /^https?:/.test(req.url())) external.push(req.url())
  })
  await page.goto((offline ? pathToFileURL(resolve(offline)).href : '/') + '#/experiments')
  const photo = page.locator('.sl-arm-stage img')
  await photo.scrollIntoViewIfNeeded()
  await expect.poll(() => photo.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(960)
  await button(page, 'Revised reaches').click()
  for (const name of ['Original reach', 'Revised reach']) {
    const movie = page.getByLabel(name, { exact: true })
    await expect
      .poll(() => movie.evaluate((m: HTMLVideoElement) => m.readyState))
      .toBeGreaterThanOrEqual(2)
    await expect(movie).toHaveAttribute('src', offline ? /^blob:/ : /shopbench-stop-.*\.mp4$/)
  }
  expect(external).toEqual([])
})

test('offline evidence frames and the reference check work without a server', async ({ page }) => {
  test.skip(!offline)
  const requests: string[] = []
  page.on('request', (r) => {
    if (/^https?:/.test(r.url())) requests.push(new URL(r.url()).host)
  })
  await page.goto(pathToFileURL(resolve(offline!)).href)
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Two drinks, one visit')
  await page.locator('.sl-event-main').filter({ hasText: 'Put back' }).click()
  await expect(page.locator('.sl-frames canvas[data-ready]')).toHaveCount(6)
  await page.getByRole('link', { name: 'Experiments' }).click()
  await page.getByRole('link', { name: /Check a point against/ }).click()
  await expect(page.locator('.sl-aim')).toBeVisible()
  await model(page, 'Gaze-LLE').click()
  await expect(page.locator('.sl-event-main')).toHaveCount(0)
  expect(requests).toEqual([])
})

test.describe('installed app', () => {
  test.skip(!!offline, 'Uses the isolated installed server.')

  test('the dashboard opens the stored report without approval, work or external requests', async ({
    page,
    baseURL,
  }) => {
    const external: string[] = []
    const submissions: string[] = []
    page.on('request', (request) => {
      const url = new URL(request.url())
      if (url.protocol.startsWith('http') && url.origin !== baseURL) external.push(url.host)
      if (request.method() !== 'GET' && request.method() !== 'HEAD') submissions.push(url.pathname)
    })
    await page.goto('/')
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Analyze a shopper video')
    await expect(page.getByRole('navigation').getByRole('link')).toHaveText([
      'Analyze',
      'History',
      'Experiments',
    ])
    await capture(page, 'analyze')
    await page.getByRole('link', { name: /Explore the sample report/ }).click()
    await expect(model(page, 'Astra')).toHaveAttribute('aria-pressed', 'true')
    await expect(page.locator('.sl-density')).toBeVisible()
    await expect(page.locator('.sl-event-main')).toHaveCount(saved.lanes.astra!.event_count!)
    await expect(page.getByText('12 of 12 mapped')).toBeVisible()
    await expect
      .poll(() => video(page).evaluate((v) => (v as HTMLVideoElement).readyState))
      .toBeGreaterThanOrEqual(2)
    await expect(page.locator('.sl-point, .sl-aim')).toHaveCount(0)
    await expect(page.locator('.sl-toggle-bar')).toContainText('Native video')
    await capture(page, 'report')
    const event = page.locator('.sl-event-main').filter({ hasText: 'Put back' })
    await event.click()
    await expect(page.getByRole('group', { name: 'Evidence frames' })).toBeVisible()
    await expect(page.locator('.sl-frames canvas[data-ready]')).toHaveCount(6)
    await expect(page.locator('.sl-action-pin')).toBeVisible()
    await capture(page, 'evidence')
    await button(page, 'Evidence at 6.50s').click()
    await expect(page.locator('.sl-action-pin')).toHaveCount(0)
    await expect(page.locator('.sl-film-note')).toContainText('Before')
    await expect
      .poll(() => video(page).evaluate((v) => Math.round((v as HTMLVideoElement).currentTime * 1000)))
      .toBe(6512)
    await model(page, 'Gaze-LLE').click()
    await expect(page.locator('.sl-density')).toBeVisible()
    await expect(page.getByText('7 of 12 mapped')).toBeVisible()
    await expect(
      page.locator('.sl-frames, .sl-event-main, .sl-action-pin, .sl-product, .sl-note'),
    ).toHaveCount(0)
    await expect(page.locator('main')).not.toContainText(/green apple|red grape/i)
    await expect(page.locator('.sl-strip strong')).toHaveText(['7 / 12', '—', '—', '—'])
    await capture(page, 'local')
    await model(page, 'Astra').click()
    await expect(page.locator('.sl-strip strong')).toHaveText([
      '12 / 12',
      '2',
      '1',
      'green can with white lettering',
    ])
    await page
      .locator('.sl-product')
      .last()
      .getByRole('button', { name: /Held at end/ })
      .click()
    await expect(page.locator('.sl-event[data-on=true]')).toBeInViewport()
    await expect(page.locator('.sl-frames canvas[data-ready]')).toHaveCount(1)
    await button(page, 'Help and privacy').click()
    const help = page.getByRole('dialog', { name: 'How Sightline works' })
    await expect(help).toContainText('Access issues & dropped items')
    await expect(help).toContainText('two paid requests for clips over 18 seconds')
    expect(external).toEqual([])
    expect(submissions).toEqual([])
  })

  test('the two demonstration endings can be compared, and only the example has reference points', async ({
    page,
  }) => {
    await page.goto('/#/experiments')
    const images = page.locator('.sl-pair-images img')
    await expect(images).toHaveCount(2)
    const matches = () =>
      images.evaluateAll((img) => img[0].getAttribute('src') === img[1].getAttribute('src'))
    expect(await matches()).toBe(false)
    await button(page, 'Grip · 9.50 s').click()
    expect(await matches()).toBe(true)
    await button(page, 'End · 11.92 s').click()
    expect(await matches()).toBe(false)
    await page.getByRole('link', { name: 'Check a point against the script' }).click()
    await expect(page.locator('.sl-aim')).toBeVisible()
    await expect(page.getByText('Model estimate')).toBeVisible()
    await expect(page.locator('.sl-aim-legend')).toContainText('26 px apart')
    await model(page, 'Gaze-LLE').click()
    await expect(page.locator('.sl-aim-legend')).toContainText('No model point')
    await expect(page.locator('.sl-point')).toHaveCount(0)
    await page.getByRole('button', { name: /^Sample 3 at/ }).click()
    await expect(page.locator('.sl-aim-legend')).toContainText('18 px apart')
    await button(page, 'Heatmap').click()
    await expect(page.locator('.sl-aim')).toHaveCount(0)
  })

  const reportId = 'e'.repeat(32)
  test('model markers stay on paused sample frames through scrubbing and playback', async ({ page }) => {
    for (const film of ['A', 'C']) {
      await page.goto('/#/report/example?film=' + film + '&input=stills')
      await expect(page.locator('.sl-crumb')).toContainText('3D example ' + film)
      const target = page.locator('.sl-ticks button[data-state=target]').nth(1)
      await target.click()
      await expect(page.locator('.sl-point')).toBeVisible()
      const slider = page.getByRole('slider', { name: 'Video time' })
      const ms = Number(await slider.inputValue())
      expect(ms).toBeGreaterThan(33)
      for (const offset of [-33, 33]) {
        const t = ms + offset
        await slider.fill(String(t))
        await expect(page.locator('.sl-point, .sl-aim')).toHaveCount(0)
        await target.click()
        await expect(page.locator('.sl-point')).toBeVisible()
      }
      await button(page, 'Play video').click()
      await expect(button(page, 'Pause video')).toBeVisible()
      await expect(page.locator('.sl-point, .sl-aim')).toHaveCount(0)
    }
  })
  async function stored(page: Page, value: Visit) {
    await page.route('**/api/encounters/' + reportId, (route) =>
      route.fulfill({ json: { ...value, id: reportId } }),
    )
    await page.goto('/#/report/' + reportId)
  }

  test('inferred attention starts on and can be hidden without losing individual samples', async ({
    page,
  }) => {
    const visit = videoVisit()
    const reading = visit.lanes.astra!.result!
    reading.version = 'encounter-video-v3'
    for (const s of reading.gaze) {
      Object.assign(s, {
        state: 'target',
        basis: 'inferred',
        x: 0.5,
        y: 0.5,
        reason: 'Inferred from head pose.',
      })
    }
    await stored(page, visit)
    const include = page.getByRole('checkbox', { name: 'Include inferred points on heatmap' })
    const heat = page.locator('canvas.sl-density')
    await expect(include).toBeChecked()
    await expect(heat).toBeVisible()
    await expect(page.locator('.sl-gaze-basis')).toContainText('12 inferred')
    await include.uncheck()
    await expect(heat).toBeHidden()
    await expect(page.getByText(/No eye-supported points/)).toBeVisible()
    await page.getByRole('button', { name: /^Sample 2 .*Inferred/ }).click()
    await expect(page.locator('.sl-point[data-basis="inferred"]')).toBeVisible()
    await button(page, 'Heatmap').click()
    await expect(include).not.toBeChecked()
    await include.check()
    await expect(heat).toBeVisible()
    await page.setViewportSize({ width: 360, height: 740 })
    expect(await overflow(page)).toBeLessThanOrEqual(1)
    await model(page, 'Gaze-LLE').click()
    await expect(include).toHaveCount(0)
    await expect(heat).toBeVisible()
  })

  test('short laptop view keeps playback and selected evidence in reach', async ({ page }) => {
    await page.setViewportSize({ width: 1265, height: 711 })
    await page.goto(preview)
    await expect(page.locator('.sl-playbar')).toBeInViewport({ ratio: 1 })
    await capture(page, 'laptop')
    await page.locator('.sl-event-main').filter({ hasText: 'Put back' }).click()
    await expect(page.locator('.sl-frames')).toBeInViewport({ ratio: 1 })
    await expect(page.locator('.sl-action-pin')).toBeInViewport()
  })

  test('native video shows actual read timestamps and the selected sample follows a model switch', async ({
    page,
  }) => {
    await stored(page, videoVisit())
    await expect(page.locator('.sl-toggle-bar')).toContainText('Native video')
    await page.getByRole('button', { name: /^Sample 2 at 1\.00s/ }).click()
    await expect(page.locator('.sl-caption')).toContainText('Nearest video frame for 1.08s')
    await expect
      .poll(() => video(page).evaluate((v) => Math.round((v as HTMLVideoElement).currentTime * 1000)))
      .toBe(1012)
    await model(page, 'Gaze-LLE').click()
    await expect(page.getByRole('button', { name: /^Sample 2 at 1\.08s/ })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    await expect
      .poll(() => video(page).evaluate((v) => Math.round((v as HTMLVideoElement).currentTime * 1000)))
      .toBe(1095)
    await model(page, 'Astra').click()
    await expect(page.getByRole('button', { name: /^Sample 2 at 1\.00s/ })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    await page.getByText('How this report was made').click()
    const detail = page.locator('.sl-audit')
    await expect(detail).toContainText('143 distinct full-frame timestamps across 3 video read requests')
    const coverage = page.getByRole('figure', { name: 'Astra video coverage' })
    await expect(coverage.getByRole('img', { name: /143 distinct full frames/ })).toBeVisible()
    await expect(coverage.locator('i[data-missing="false"]')).toHaveCount(12)
    await expect(coverage.locator('i').nth(1)).toHaveAttribute('title', '1.08s · Frame at 1.00s')
    expect((await coverage.locator('path').getAttribute('d'))?.split('M').length).toBe(144)
    await expect(detail).toContainText('OpenAI confirmed deletion')
    await expect(detail).toContainText('1 API request')
    await expect(detail).not.toContainText('selected stills')
    await model(page, 'Gaze-LLE').click()
    await expect(coverage).toHaveCount(0)
  })

  function everyFrameVisit() {
    const visit = videoVisit()
    visit.local_every_frame = true
    const task = visit.lanes.local!
    task.gaze_count = task.mapped = task.result!.frames = 144
    task.result!.gaze = Array.from({ length: 144 }, (_, i) => ({
      ms: Math.round((1000 * i) / 12),
      state: 'target',
      x: 0.5,
      y: 0.5,
      reason: null,
      head: null,
    }))
    return visit
  }

  test('every frame keeps the inspected local frame across model switches', async ({ page }) => {
    await stored(page, everyFrameVisit())
    await model(page, 'Gaze-LLE').click()
    const controls = page.getByRole('group', { name: 'Inspect gaze frames' })
    await expect(controls).toContainText('Frame 1 of 144')
    await expect(button(page, 'Previous frame')).toBeDisabled()
    await button(page, 'Next frame').click()
    await expect(controls).toContainText('Frame 2 of 144')
    await expect
      .poll(() => video(page).evaluate((v) => Math.round((v as HTMLVideoElement).currentTime * 1000)))
      .toBe(95)
    await model(page, 'Astra').click()
    await expect(controls).toHaveCount(0)
    await model(page, 'Gaze-LLE').click()
    await expect(controls).toContainText('Frame 2 of 144')
    await capture(page, 'frame-step')
    await page.getByRole('slider').first().press('End')
    await expect(controls).toContainText('Frame 144 of 144')
    await expect(button(page, 'Next frame')).toBeDisabled()
    await page.setViewportSize({ width: 320, height: 820 })
    expect(await overflow(page)).toBeLessThanOrEqual(1)
  })

  test('an incomplete native cleanup stays visible and missing evidence cannot place a marker', async ({
    page,
  }) => {
    const visit = videoVisit()
    const reading = visit.lanes.astra!.result!
    reading.video!.remote_deleted = false
    reading.video!.gaze_ms[1] = null
    reading.video!.full_ms = reading.video!.full_ms.filter((ms) => Math.abs(ms - 1083) > 125)
    reading.frames = reading.video!.full_ms.length
    reading.warnings.push('Remote file deletion was unconfirmed. A one-hour expiry was requested.')
    Object.assign(reading.gaze[1], {
      state: 'unclear',
      x: null,
      y: null,
      reason: 'No confirmed full video frame nearby.',
    })
    visit.lanes.astra!.mapped--
    await stored(page, visit)
    await expect(page.getByText(/Remote file deletion was unconfirmed/)).toBeVisible()
    await page.getByRole('button', { name: /^Sample 2 at 1\.08s/ }).click()
    await expect(page.locator('.sl-point')).toHaveCount(0)
    await expect(page.locator('.sl-caption')).toContainText('No confirmed full video frame nearby')
    await page.getByText('How this report was made').click()
    await expect(page.locator('.sl-audit')).toContainText('11 of 12 gaze samples')
    await expect(page.locator('.sl-audit')).toContainText('did not confirm deletion')
    await expect(page.locator('.sl-coverage i[data-missing="true"]')).toHaveCount(1)
    await capture(page, 'coverage-mock')
    await page.setViewportSize({ width: 320, height: 820 })
    expect(await overflow(page)).toBeLessThanOrEqual(1)
  })

  test('abstaining Astra can use an explicitly attributed local map without changing model results', async ({
    page,
  }) => {
    const visit = structuredClone(saved) as Visit
    const astra = visit.lanes.astra!
    astra.mapped = 0
    astra.result!.gaze = astra.result!.gaze.map((s) => ({ ...s, state: 'unclear', x: null, y: null }))
    await stored(page, visit)
    await expect(page.getByText(/No samples could/)).toBeVisible()
    await expect(page.locator('.sl-density')).toBeHidden()
    await button(page, 'Use Gaze-LLE for attention').click()
    await expect(page.getByText('7 of 12 mapped')).toBeVisible()
    await expect(page.locator('.sl-density')).toBeVisible()
    await expect(page.getByText(/Showing attention from Gaze-LLE with actions from Astra/)).toBeVisible()
    await expect(page.locator('.sl-strip strong')).toHaveText(['7 / 12', '2', '1', 'green apple can'])
    await page.getByRole('button', { name: /^Sample 3 at/ }).click()
    await expect(page.locator('.sl-aim')).toHaveCount(0)
    await expect(page.locator('.sl-point')).toHaveCount(1)
    await button(page, 'Show Astra only').click()
    await expect(page.locator('.sl-density')).toBeHidden()
    await expect(page.getByText('0 of 12 mapped')).toBeVisible()
    await model(page, 'Gaze-LLE').click()
    await expect(page.locator('.sl-conclusions')).toHaveCount(0)
  })

  test('a motion warning keeps the heatmap available when the other model failed', async ({ page }) => {
    const visit = structuredClone(saved) as Visit
    visit.lanes.local!.result!.camera_moved = true
    Object.assign(visit.lanes.astra!, {
      status: 'failed',
      result: null,
      error: 'Astra was interrupted.',
    })
    await stored(page, visit)
    await expect(model(page, 'Astra')).toBeDisabled()
    await expect(model(page, 'Gaze-LLE')).toHaveAttribute('aria-pressed', 'true')
    await expect(page.getByText(/camera movement|scene shifts under the heatmap/i)).toHaveCount(0)
    await expect(button(page, 'Heatmap')).toHaveAttribute('aria-pressed', 'true')
    await expect(page.locator('.sl-density')).toBeVisible()
    await button(page, 'Moment').click()
    await expect(page.locator('.sl-density')).toBeHidden()
    await button(page, 'Heatmap').click()
    await expect(page.locator('.sl-density')).toBeVisible()
    await expect(page.getByText(/Astra was interrupted/)).toBeVisible()
    await expect(page.locator('.sl-aim')).toHaveCount(0)
    await expect(page.locator('.sl-event')).toHaveCount(0)
  })

  test('a local motion flag preserves both heatmaps and the return from action evidence', async ({
    page,
  }) => {
    const visit = everyFrameVisit()
    visit.local_model = 'page'
    const reading = visit.lanes.local!.result!
    reading.model = 'PaGE'
    reading.camera_moved = true
    visit.lanes.astra!.result!.camera_moved = false
    await stored(page, visit)
    const heat = page.locator('canvas.sl-density')
    await expect(heat).toBeVisible()
    await page.locator('.sl-event-main').filter({ hasText: 'Put back' }).click()
    await expect(heat).toBeHidden()
    await model(page, 'PaGE').click()
    await expect(heat).toBeVisible()
    await button(page, 'Next frame').click()
    await expect(button(page, 'Moment')).toHaveAttribute('aria-pressed', 'true')
    await button(page, 'Heatmap').click()
    await expect(heat).toBeVisible()
    await model(page, 'Astra').click()
    await expect(heat).toBeVisible()
    await expect(page.getByText(/camera movement|scene shifts under the heatmap/i)).toHaveCount(0)
  })

  test('PaGE report attributes the combined map and restores the local choice on rerun', async ({
    page,
  }) => {
    await availableModels(page)
    const visit = videoVisit()
    visit.local_model = 'page'
    const local = visit.lanes.local!.result!
    Object.assign(local, { model: 'PaGE', version: 'test', warnings: [] })
    const astra = visit.lanes.astra!
    astra.mapped = 0
    astra.result!.gaze = astra.result!.gaze.map((s) => ({ ...s, state: 'unclear', x: null, y: null }))
    await stored(page, visit)
    await button(page, 'Use PaGE for attention').click()
    await expect(page.getByText(/Showing attention from PaGE with actions from Astra/)).toBeVisible()
    await expect(page.locator('.sl-strip')).toContainText('PaGE mapped')
    await model(page, 'PaGE').click()
    await expect(page.locator('.sl-timeline')).toContainText('PaGE estimates attention only')
    await page.getByText('How this report was made').click()
    await expect(page.locator('.sl-audit')).toContainText('PaGE estimates the likely target')
    await expect(page.locator('.sl-report')).not.toContainText('Gaze-LLE')
    await button(page, 'Report options').click()
    await page.getByRole('link', { name: 'Analyze again' }).click()
    await expect(button(page, 'PaGE')).toHaveAttribute('aria-pressed', 'true')
    await expect(page.getByRole('checkbox', { name: /I have permission/ })).not.toBeChecked()
  })

  for (const width of [320, 390, 768, 1024, 1600]) {
    test('no sideways scrolling on main screens at ' + width + 'px', async ({ page }) => {
      await page.setViewportSize({ width, height: 840 })
      await page.goto('/')
      await expect(button(page, 'Choose video')).toBeVisible()
      expect(await overflow(page)).toBeLessThanOrEqual(1)
      await page.goto('/#/experiments')
      await expect(page.getByRole('heading', { name: /tell a grip/ })).toBeVisible()
      await page.locator('.sl-native-reach summary').click()
      await expect(page.locator('.sl-native-reach table')).toBeVisible()
      expect(await overflow(page)).toBeLessThanOrEqual(1)
      await page.goto(preview)
      await expect(page.locator('.sl-density')).toBeVisible()
      expect(await overflow(page)).toBeLessThanOrEqual(1)
      await page.locator('.sl-event-main').filter({ hasText: 'Put back' }).click()
      await expect(page.locator('.sl-frames canvas[data-ready]')).toHaveCount(6)
      expect(await overflow(page)).toBeLessThanOrEqual(1)
      await model(page, 'Gaze-LLE').click()
      await expect(page.locator('.sl-strip strong').last()).toHaveText('—')
      expect(await overflow(page)).toBeLessThanOrEqual(1)
      await page.getByRole('navigation').getByRole('link', { name: 'History' }).click()
      await expect(page.getByRole('searchbox')).toBeVisible()
      expect(await overflow(page)).toBeLessThanOrEqual(1)
    })
  }

  test('upload validates and stays local, change video discards an unsubmitted copy', async ({
    page,
  }) => {
    await page.goto('/')
    const file = page.getByLabel('Shopper video')
    await file.setInputFiles({ name: 'empty.mp4', mimeType: 'video/mp4', buffer: Buffer.alloc(0) })
    await expect(page.getByText(/file is empty/)).toBeVisible()
    const receipt = page.waitForResponse(
      (r) => r.url().endsWith('/api/uploads') && r.request().method() === 'POST',
    )
    await file.setInputFiles(movie)
    const result = await receipt
    expect(result.ok()).toBe(true)
    const { id } = await result.json()
    await expect(page.getByLabel('Selected shopper video')).toBeVisible()
    await expect(button(page, 'Choose a model')).toBeDisabled()
    const deleted = page.waitForResponse(
      (r) => r.url().endsWith('/api/uploads/' + id) && r.request().method() === 'DELETE',
    )
    await button(page, 'Change video').click()
    expect((await deleted).ok()).toBe(true)
    await expect(button(page, 'Choose video')).toBeVisible()
  })

  for (const mode of ['stills', 'legacy', 'local'] as const) {
    test(mode + ' submission cannot carry video permission', async ({ page, request }) => {
      const starts: Record<string, unknown>[] = []
      await availableModels(page, mode !== 'legacy')
      await page.route('**/api/encounters', async (route) => {
        starts.push(route.request().postDataJSON())
        await route.fulfill({ status: 409, json: { detail: 'Simulated rejection' } })
      })
      await page.setViewportSize({ width: 320, height: 820 })
      await page.goto('/#/analyze?from=example')
      const approve = page.getByRole('checkbox', { name: /I have permission/ })
      const run = button(page, 'Run both models')
      await expect(approve).toBeVisible()
      expect(await overflow(page)).toBeLessThanOrEqual(1)
      if (mode === 'legacy') {
        await expect(page.getByRole('group', { name: 'Astra input' })).toHaveCount(0)
        await expect(page.getByText(/To enable native video/)).toBeVisible()
      } else {
        await expect(button(page, 'Native video')).toHaveAttribute('aria-pressed', 'true')
        await approve.check()
        await expect(run).toBeEnabled()
        if (mode === 'local') {
          await page.getByRole('checkbox', { name: /Astra/ }).uncheck()
          await expect(approve).toHaveCount(0)
          await expect(button(page, '12 samples')).toHaveAttribute('aria-pressed', 'true')
          await button(page, 'Every frame').click()
          await expect(page.getByText(/All 144 frames/)).toBeVisible()
          await capture(page, 'frame-mobile')
        } else {
          await button(page, 'Selected stills').click()
          await expect(approve).not.toBeChecked()
          await expect(run).toBeDisabled()
        }
      }
      if (mode !== 'local') {
        await expect(page.getByText('Up to 3 paid requests')).toBeVisible()
        await expect(page.getByText(/share these pictures/)).toBeVisible()
        await approve.check()
        await run.click()
      } else {
        await button(page, 'Run Gaze-LLE').click()
      }
      await expect(page.getByText(/Simulated rejection/)).toBeVisible()
      expect(starts).toHaveLength(1)
      const body = starts[0]
      expect(body).toMatchObject({
        local: true,
        astra: mode !== 'local',
        consent: mode !== 'local',
        revision: mode === 'local' ? null : 14,
      })
      expect(body).not.toHaveProperty('video_consent')
      expect(body).not.toHaveProperty('astra_every_frame')
      if (mode === 'local') expect(body.local_every_frame).toBe(true)
      else expect(body).not.toHaveProperty('local_every_frame')
      if (mode === 'stills') expect(body.astra_mode).toBe('stills')
      else expect(body).not.toHaveProperty('astra_mode')
      if (mode !== 'local') await expect(approve).not.toBeChecked()
      await request.delete('/api/uploads/' + body.media_id, { headers: { 'X-Sightline': '1' } })
    })
  }

  for (const gaze of [true, false]) {
    test(
      'local PaGE runs without Astra with Gaze-LLE ' + (gaze ? 'installed' : 'unavailable'),
      async ({ page, request }) => {
        const starts: Record<string, unknown>[] = []
        await availableModels(page, true, gaze)
        await page.route('**/api/encounters', async (route) => {
          starts.push(route.request().postDataJSON())
          await route.fulfill({ status: 409, json: { detail: 'Simulated rejection' } })
        })
        await page.goto('/#/analyze?from=example')
        if (gaze) {
          await expect(button(page, 'Gaze-LLE')).toHaveAttribute('aria-pressed', 'true')
          await button(page, 'PaGE').click()
        } else {
          await expect(button(page, 'Gaze-LLE')).toBeDisabled()
        }
        await expect(button(page, 'PaGE')).toHaveAttribute('aria-pressed', 'true')
        await button(page, 'Every frame').click()
        await page.setViewportSize({ width: 320, height: 820 })
        expect(await overflow(page)).toBeLessThanOrEqual(1)
        await page.getByRole('checkbox', { name: /Astra/ }).uncheck()
        await button(page, 'Run PaGE').click()
        await expect(page.getByText('Simulated rejection', { exact: false })).toBeVisible()
        expect(starts).toHaveLength(1)
        expect(starts[0]).toMatchObject({
          local: true,
          local_model: 'page',
          local_every_frame: true,
          astra: false,
          consent: false,
          revision: null,
        })
        await request.delete('/api/uploads/' + starts[0].media_id, { headers: { 'X-Sightline': '1' } })
      },
    )
  }

  test('Astra previews the gaze schedule and requires fresh approval for two requests', async ({
    page,
  }) => {
    await availableModels(page)
    const starts: Record<string, unknown>[] = []
    const visit = { ...videoVisit(), id: reportId, duration_ms: 19167 }
    await page.route('**/api/encounters/' + reportId, (route) => route.fulfill({ json: visit }))
    await page.route('**/api/encounters', async (route) => {
      starts.push(route.request().postDataJSON())
      await route.fulfill({ status: 409, json: { detail: 'Simulated rejection' } })
    })
    await page.goto('/#/analyze?from=' + reportId)
    const approval = page.getByRole('checkbox', { name: /I have permission/ })
    const run = button(page, 'Run both models')
    for (const [name, count] of [
      ['Standard', 20],
      ['Detailed', 39],
      ['High density', 77],
    ] as const) {
      await button(page, name).click()
      await expect(button(page, name)).toHaveAttribute('aria-pressed', 'true')
      await expect(page.getByText(count + ' gaze checks', { exact: false })).toBeVisible()
      await expect(page.getByText('1 paid request')).toBeVisible()
      await expect(approval).not.toBeChecked()
      await approval.check()
    }
    await capture(page, 'astra-high-density')
    await run.click()
    await expect(approval).not.toBeChecked()
    expect(starts[0]).toMatchObject({ astra_density: 'high', astra_requests: 1 })
    await approval.check()
    await button(page, 'Every frame · 12 fps').click()
    await expect(approval).not.toBeChecked()
    await expect(run).toBeDisabled()
    await expect(page.getByText(/230 gaze checks/)).toBeVisible()
    await expect(page.getByText('2 paid requests')).toBeVisible()
    await expect(page.locator('.sl-consent')).toContainText('16 video reads')
    await capture(page, 'astra-split')
    await page.setViewportSize({ width: 320, height: 820 })
    expect(await overflow(page)).toBeLessThanOrEqual(1)
    await approval.check()
    await run.click()
    await expect(approval).not.toBeChecked()
    expect(starts[1]).toMatchObject({ astra_every_frame: true, astra_requests: 2 })
    expect(starts[1]).not.toHaveProperty('astra_density')
  })

  for (const density of ['high', 'every'] as const) {
    test('Astra ' + density + ' lets reviewers step through dense gaze evidence', async ({ page }) => {
      const visit = videoVisit()
      visit.astra_density = density
      visit.astra_every_frame = density === 'every'
      const reading = visit.lanes.astra!.result!
      const count = density === 'every' ? 144 : 48
      const times = Array.from({ length: count }, (_, i) =>
        Math.round((Math.round((i * 143) / (count - 1)) * 1000) / 12),
      )
      reading.gaze = times.map((ms, i) => ({ ...reading.gaze[i % 12], ms }))
      reading.video = { density, reads: 4, full_ms: times, gaze_ms: times, remote_deleted: true }
      reading.version = 'encounter-video-v4'
      await stored(page, visit)
      const noun = density === 'every' ? 'frame' : 'sample'
      const step = page.locator('.sl-frame-step')
      await expect(step).toContainText('1 of ' + count)
      await button(page, 'Next ' + noun).click()
      await expect(step).toContainText('2 of ' + count)
      await expect(button(page, 'Moment')).toHaveAttribute('aria-pressed', 'true')
      await expect
        .poll(() => video(page).evaluate((v) => Math.round((v as HTMLVideoElement).currentTime * 1000)))
        .toBe(times[1] + 12)
      await button(page, 'Previous ' + noun).click()
      await expect(step).toContainText('1 of ' + count)
      await button(page, 'Heatmap').click()
      await expect(page.locator('canvas.sl-density')).toBeVisible()
      await page.getByText('How this report was made').click()
      await expect(page.locator('.sl-audit')).toContainText(count + ' of ' + count + ' gaze samples')
      await page.setViewportSize({ width: 320, height: 820 })
      expect(await overflow(page)).toBeLessThanOrEqual(1)
    })
  }

  test('Astra every frame requires a fresh approval and reports actual coverage', async ({
    page,
    request,
  }) => {
    await availableModels(page)
    const starts: Record<string, unknown>[] = []
    await page.route('**/api/encounters', async (route) => {
      starts.push(route.request().postDataJSON())
      await route.fulfill({ status: 202, json: { id: reportId } })
    })
    await page.route('**/api/encounters/' + reportId, (route) =>
      route.fulfill({
        json: { ...videoVisit(), id: reportId, astra_every_frame: true },
      }),
    )
    await page.goto('/#/analyze?from=example')
    const approval = page.getByRole('checkbox', { name: /I have permission/ })
    const run = button(page, 'Run both models')
    const adaptive = button(page, 'Adaptive')
    const all = button(page, 'Every frame · 12 fps')
    await expect(adaptive).toHaveAttribute('aria-pressed', 'true')
    await approval.check()
    await expect(run).toBeEnabled()
    await all.click()
    await expect(approval).not.toBeChecked()
    await expect(run).toBeDisabled()
    await expect(button(page, '12 samples')).toHaveAttribute('aria-pressed', 'true')
    await expect(page.getByText(/Requests all 144 frames/)).toBeVisible()
    await expect(page.getByText(/144 gaze checks/)).toBeVisible()
    await button(page, 'Selected stills').click()
    await expect(all).toHaveCount(0)
    await button(page, 'Native video').click()
    await expect(adaptive).toHaveAttribute('aria-pressed', 'true')
    await all.click()
    await capture(page, 'astra-every-frame')
    await page.setViewportSize({ width: 1265, height: 711 })
    await expect(run).toBeInViewport({ ratio: 1 })
    await page.setViewportSize({ width: 320, height: 820 })
    expect(await overflow(page)).toBeLessThanOrEqual(1)
    await approval.check()
    await run.click()
    await expect(page.locator('.sl-toggle-bar')).toContainText('12 fps requested')
    expect(starts).toHaveLength(1)
    expect(starts[0]).toMatchObject({
      astra_mode: 'video',
      astra_every_frame: true,
      astra_requests: 1,
      video_consent: true,
      consent: true,
      revision: 14,
    })
    expect(starts[0]).not.toHaveProperty('local_every_frame')
    await page.getByText('How this report was made').click()
    await expect(page.locator('.sl-coverage')).toContainText('143 of 144 playback frames verified')
    await request.delete('/api/uploads/' + starts[0].media_id, { headers: { 'X-Sightline': '1' } })
  })

  test('one explicit approval starts both lanes, survives navigation and never approves a rerun', async ({
    page,
    request,
  }) => {
    // The temporary server has no credentials. Intercept the job boundary while
    // exercising real upload, normalization, media playback and preview deletion.
    const starts: Record<string, unknown>[] = []
    let ready = false
    let removed = false
    let media = ''
    await availableModels(page)
    await page.route('**/api/encounters', async (route) => {
      expect(route.request().method()).toBe('POST')
      starts.push(route.request().postDataJSON())
      media = starts[0].media_id as string
      await route.fulfill({ status: 202, json: { id: reportId } })
    })
    const content = () => {
      const out = videoVisit()
      Object.assign(out, { id: reportId, media_id: media, source: undefined, title: 'Review test' })
      if (!ready)
        for (const lane of Object.values(out.lanes)) {
          Object.assign(lane, {
            status: 'running',
            progress: 10,
            stage: 'Checking video',
            result: null,
          })
        }
      return out
    }
    await page.route('**/api/encounters/' + reportId, async (route) => {
      if (route.request().method() === 'DELETE') {
        removed = true
        return route.fulfill({ status: 204 })
      }
      await route.fulfill({ json: content() })
    })
    await page.route('**/api/encounters/search', (route) =>
      route.fulfill({ json: { items: removed ? [] : [content()], total: removed ? 0 : 1 } }),
    )
    await page.goto('/#/analyze?from=example')
    await expect(page.getByLabel('Selected shopper video')).toBeVisible()
    const approve = page.getByRole('checkbox', { name: /I have permission/ })
    const run = button(page, 'Run both models')
    await expect(button(page, 'Native video')).toHaveAttribute('aria-pressed', 'true')
    await expect(page.getByText('1 paid request')).toBeVisible()
    await expect(page.getByText(/send the full silent video/)).toBeVisible()
    await capture(page, 'configure')
    await page.setViewportSize({ width: 1265, height: 711 })
    await expect(run).toBeInViewport({ ratio: 1 })
    await capture(page, 'configure-laptop')
    await page.getByLabel('Report name').fill('Review test')
    await expect(run).toBeDisabled()
    await approve.check()
    await expect(run).toBeEnabled()
    const includeAstra = page.getByRole('checkbox', { name: /Astra/ })
    await includeAstra.uncheck()
    await expect(button(page, 'Run Gaze-LLE')).toBeEnabled()
    await includeAstra.check()
    await expect(approve).not.toBeChecked()
    await expect(run).toBeDisabled()
    await button(page, 'Selected stills').click()
    await approve.check()
    await expect(run).toBeEnabled()
    await button(page, 'Native video').click()
    await expect(approve).not.toBeChecked()
    await expect(run).toBeDisabled()
    expect(starts).toHaveLength(0)
    await approve.check()
    await run.click()
    await expect(page.getByRole('heading', { name: 'Analyzing your video' })).toBeVisible()
    expect(starts).toEqual([
      {
        media_id: expect.stringMatching(/^[0-9a-f]{32}$/),
        request_key: expect.stringMatching(/^[0-9a-f]{32}$/),
        title: 'Review test',
        astra: true,
        local: true,
        consent: true,
        astra_mode: 'video',
        astra_density: 'standard',
        astra_requests: 1,
        video_consent: true,
        revision: 14,
      },
    ])
    await page.getByRole('navigation').getByRole('link', { name: 'History' }).click()
    await expect(page.getByRole('link', { name: /Review test/ })).toContainText('Analyzing')
    await expect(page.locator('.sl-methods')).toContainText('Astra · Video')
    ready = true
    await page.reload()
    await expect(page.getByRole('link', { name: /Review test/ })).toContainText('Complete')
    await page.setViewportSize({ width: 320, height: 820 })
    await expect(page.getByText('Astra · Video')).toBeVisible()
    expect(await overflow(page)).toBeLessThanOrEqual(1)
    await page.setViewportSize({ width: 1320, height: 900 })
    await page.getByRole('link', { name: /Review test/ }).click()
    await button(page, 'Report options').click()
    await page.getByRole('link', { name: 'Analyze again' }).click()
    await expect(approve).not.toBeChecked()
    await expect(run).toBeDisabled()
    expect(starts).toHaveLength(1)
    await page.getByRole('navigation').getByRole('link', { name: 'History' }).click()
    await button(page, 'Delete Review test').click()
    await button(page, 'Keep report').click()
    expect(removed).toBe(false)
    await button(page, 'Delete Review test').click()
    await button(page, 'Delete report').click()
    await expect(page.getByText('No reports yet')).toBeVisible()
    expect(removed).toBe(true)
    await request.delete('/api/uploads/' + media, { headers: { 'X-Sightline': '1' } })
  })
})

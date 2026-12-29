import { expect, test, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

const offline = process.env.SIGHTLINE_TEST_HTML
const root = (offline ? pathToFileURL(resolve(offline)).href : '/') + '#/shopper'
const movie = root + '?view=readings&clip=A-approachA'
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const tab = (page: Page, query = '') => page.locator('.sh-tabs a[href="#/shopper' + query + '"]')
const problems = new WeakMap<Page, string[]>()

test.beforeEach(async ({ page, baseURL }) => {
  if (offline) await page.context().setOffline(true)
  const errors: string[] = []
  problems.set(page, errors)
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('request', (r) => {
    if (!/^https?:/.test(r.url())) return
    if (
      offline ||
      !baseURL ||
      r.method() !== 'GET' ||
      new URL(r.url()).origin !== new URL(baseURL).origin
    )
      errors.push(r.url())
  })
})
test.afterEach(({ page }) => {
  expect(problems.get(page)).toEqual([])
})

async function narrow(page: Page, width = 320) {
  await page.setViewportSize({ width, height: 720 })
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
}

async function exported(page: Page, name: string, fixture: string) {
  const pending = page.waitForEvent('download')
  await button(page, name).click()
  const file = await (await pending).path()
  expect(JSON.parse(readFileSync(file, 'utf8'))).toEqual(
    JSON.parse(readFileSync('docs/' + fixture + '.json', 'utf8')),
  )
}

test('one picture changes the visible lift or the opening while the other four stay identical', async ({
  page,
}) => {
  await page.goto(root + '?clip=A-reachB')
  const open = button(page, 'Which picture changed the answer?')
  await open.click()
  const d = page.getByRole('dialog', { name: 'One picture changes the answer' })
  const images = d.locator('.of-image img')
  const selected = d.locator('.of-frames [aria-pressed=true]')
  const equal = async (same: boolean) => {
    await expect(images).toHaveCount(2)
    await expect
      .poll(() =>
        images.evaluateAll((pictures) => {
          const photos = pictures as HTMLImageElement[]
          return (
            photos.length === 2 &&
            photos.every((img) => img.complete && img.naturalWidth === 1280 && img.naturalHeight === 720)
          )
        }),
      )
      .toBe(true)
    expect(
      await images.evaluateAll((pictures) => {
        const canvas = document.createElement('canvas')
        canvas.width = 1280
        canvas.height = 720
        const pen = canvas.getContext('2d', { willReadFrequently: true })!
        const [a, b] = pictures.map((p) => {
          pen.drawImage(p as HTMLImageElement, 0, 0)
          return pen.getImageData(0, 0, 1280, 720).data
        })
        return a.every((v, i) => v === b[i])
      }),
    ).toBe(same)
  }
  await expect(selected).toHaveAttribute('aria-label', /Picture 4.*different/)
  await expect(d.locator('.of-caption a')).toHaveText(['Out and back', 'No lift visible'])
  await expect(d.locator('.of-inspect p b')).toHaveText(['Berry', 'Apple'])
  await equal(false)
  const zoom = async () => images.first().evaluate((i) => getComputedStyle(i).transform)
  expect(await zoom()).not.toBe('none')
  await button(page, 'Full pictures').click()
  expect(await zoom()).toBe('matrix(1, 0, 0, 1, 0, 0)')
  await button(page, 'Zoom in').click()
  const compare = async (n: number, changed: boolean) => {
    await d
      .locator('.of-frames button')
      .nth(n - 1)
      .click()
    await expect(d.locator('.of-lede b')).toContainText('Picture ' + n)
    await equal(!changed)
  }
  for (const n of [1, 2, 3, 5]) await compare(n, false)
  await button(page, 'Change the look').click()
  await expect(selected).toHaveAttribute('aria-label', /Picture 1.*different/)
  await expect(d.locator('.of-caption a')).toHaveText(['Berry', 'Apple'])
  await equal(false)
  await narrow(page)
  await expect.poll(() => d.evaluate((e) => e.scrollWidth - e.clientWidth)).toBe(0)
  for (const n of [2, 3, 4, 5]) await compare(n, false)
  await page.keyboard.press('Escape')
  await expect(d).toHaveCount(0)
  await expect(open).toBeFocused()
  await button(page, 'Pair 1 · Same row').click()
  await open.press('Enter')
  await expect(selected).toHaveAttribute('aria-label', /Picture 4.*different/)
  await equal(false)
  await expect(d.locator('.of-inspect p b')).toHaveText(['Berry', 'Berry'])
  await d.locator('.of-caption a').last().click()
  await expect(page).toHaveURL(/view=readings&clip=A-gripA$/)
  await expect(d).toHaveCount(0)
})

test('the pair switch changes the link between the same two rows', async ({ page }) => {
  await page.goto(root + '?clip=A-reachA')
  await expect(tab(page)).toHaveAttribute('aria-current', 'page')
  const matches = page.locator('.sh-verdict strong')
  const path = page.locator('.sh-specific b')
  const inspect = page.locator('.sh-pair-card a')
  await expect(matches).toHaveText('2 / 2')
  await expect(path).toHaveText(['Berry', 'Berry'])
  await expect(page.locator('.sh-guide path')).toHaveCount(1)
  await narrow(page)
  await page.locator('.sh-switch button').last().press('Enter')
  await expect(matches).toHaveText('0 / 2')
  await expect(path).toHaveText(['Berry', 'Apple'])
  await expect(button(page, 'Follow reach to Apple')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.sh-cues button').nth(3)).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.sh-guide rect')).toHaveCount(2)
  await button(page, 'Follow reach to Berry').press('Space')
  await expect(button(page, 'Follow look at Apple')).toHaveAttribute('aria-pressed', 'true')
  await expect(path).toHaveText(['Apple', 'Berry'])
  await expect(inspect).toHaveAttribute('href', '#/shopper?view=readings&clip=B-reachA')
  await expect(page.locator('.sh-cues button').first()).toHaveAttribute('aria-pressed', 'true')
  await inspect.press('Enter')
  await expect(tab(page, '?view=readings')).toHaveAttribute('aria-current', 'page')
  await expect(page.locator('.sh-matrix [aria-pressed=true]')).toHaveAccessibleName(
    'Apple first, Out and back Berry',
  )
  await tab(page, '?view=evidence').click()
  await expect(page.locator('.se-tape')).toBeVisible()
  await tab(page).press('Enter')
  await expect(page.locator('.sh-pair-card')).toBeVisible()
})

test('separate and combined readings keep the viewing errors in the denominator', async ({ page }) => {
  await page.goto(root + '?view=readings&clip=A-reachB')
  const metrics = page.locator('.sh-results b')
  const answer = page.locator('.sh-predictions .sh-signal').last().locator('b')
  const replies = page.locator('.sh-reply summary .mono')
  await expect(page.locator('.sh-matrix button')).toHaveCount(14)
  await expect(metrics).toHaveText(['4 / 4', '2 / 2', '0 / 10', '0 / 14'])
  await expect(answer).toHaveText(['Berry', 'Apple', 'Out and back'])
  await expect(replies).toHaveText(['A', 'BR'])
  await button(page, 'Together').click()
  await expect(metrics).toHaveText(['1 / 4', '1 / 2', '0 / 10', '3 / 14'])
  await expect(answer).toHaveText(['Unclear', 'Unclear', 'Unclear'])
  await expect(replies).toHaveText('ABR')
  await page.locator('.sh-reply summary').press('Enter')
  await expect(page.locator('.sh-reply p').first()).toHaveText(/1 → 2 → 3 → 4 → 5 → 5/)
  await expect(page.locator('.sh-reader .se-warn')).toContainText('ABR')
  await narrow(page)
  await button(page, 'Apple first, Out and back Berry').click()
  await expect(answer).toHaveText(['Apple', 'Berry', 'Out and back'])
  await expect(page.locator('.sh-reader .se-warn')).toHaveCount(0)
  await button(page, 'Grip only').click()
  await expect(answer).toHaveText(['Apple', 'Berry', 'No lift visible'])
  await button(page, 'Hand still').click()
  await expect(answer).toHaveText(['Apple', 'No approach', 'No lift visible'])
  await expect(page.locator('.sh-picker button:disabled')).toHaveCount(2)
  await expect(page.locator('.sh-photo-tools [aria-pressed]')).toHaveCount(0)
  await button(page, 'Separate').click()
  await expect(metrics).toHaveText(['4 / 4', '2 / 2', '0 / 10', '0 / 14'])
  await exported(page, 'Readings JSON', 'customer')
})

test('guides stay outside the original and the keyboard can move between stills and video', async ({
  page,
}) => {
  await page.goto(movie)
  const cues = page.locator('.sh-cues button')
  const timeline = page.getByRole('slider', { name: 'Visit frame' })
  const video = page.locator('.sh-player video')
  const picture = page.locator('.sh-player > .sh-stage > img')
  await expect(picture).toHaveJSProperty('naturalWidth', 1280)
  await expect(timeline).toHaveValue('100')
  await expect(page.locator('.sh-guide')).toHaveCount(0)
  await button(page, 'Show guide').press('Enter')
  await expect(page.locator('.sh-guide rect')).toHaveCount(2)
  await narrow(page, 390)
  const zoom = button(page, 'View original picture')
  await zoom.press('Enter')
  const dialog = page.getByRole('dialog')
  await expect(dialog.locator('img')).toHaveJSProperty('naturalWidth', 1280)
  await expect(dialog.locator('.sh-guide')).toHaveCount(0)
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await expect(zoom).toBeFocused()
  await button(page, 'Hide guide').click()
  for (const [i, frame] of [12, 55, 68, 100, 162].entries()) {
    await cues.nth(i).press('Space')
    await expect(cues.nth(i)).toHaveAttribute('aria-pressed', 'true')
    await expect(timeline).toHaveValue(String(frame))
  }
  await expect(video).not.toHaveAttribute('src')
  await button(page, 'Half speed').click()
  await timeline.press('Home')
  await expect(timeline).toHaveValue('0')
  await expect(video).toBeVisible()
  await expect(video).toHaveJSProperty('muted', true)
  await expect(video).toHaveJSProperty('playbackRate', 0.5)
  await expect(button(page, 'Previous frame')).toBeDisabled()
  await button(page, 'Next frame').press('Enter')
  await expect(timeline).toHaveValue('1')
  await expect(timeline).toHaveAttribute('aria-valuetext', /0\.04 s/)
  await timeline.press('End')
  await expect(timeline).toHaveValue('167')
  await expect(button(page, 'Next frame')).toBeDisabled()
  await button(page, 'Replay clip').press('Enter')
  await expect(video).toHaveJSProperty('paused', false)
  await expect
    .poll(async () => {
      const frame = Number(await timeline.inputValue())
      return frame > 1 && frame < 167
    })
    .toBe(true)
  await button(page, 'Pause clip').click()
  await expect(video).toHaveJSProperty('paused', true)
  await cues.nth(1).click()
  await expect(video).toBeHidden()
  await expect(picture).toHaveJSProperty('naturalWidth', 1280)
  await expect(timeline).toHaveValue('55')
  await expect(page.locator('.sh-player [role=alert]')).toHaveCount(0)
})

test('missing or invalid media can be retried without losing the originals', async ({ page }) => {
  test.skip(!!offline, 'The standalone player reads its originals inline.')
  await page.route(
    '**/api/interactions/moment-08.webp',
    (route) => route.fulfill({ contentType: 'image/webp', body: 'not the recorded picture' }),
    { times: 1 },
  )
  await page.route(
    '**/api/interactions/visit-A-approachA.mp4',
    (route) => route.fulfill({ status: 503 }),
    { times: 1 },
  )
  await page.goto(movie)
  await expect(page.locator('.sh-stage [role=alert]')).toContainText(/verify/)
  await expect(page.locator('.sh-guide, .sh-stage img')).toHaveCount(0)
  await button(page, 'Retry').click()
  await expect(page.locator('.sh-stage img')).toHaveJSProperty('naturalWidth', 1280)
  await button(page, 'Play clip').click()
  await expect(page.locator('.sh-video-error')).toContainText(/verify/)
  await expect(page.locator('.sh-stage img')).toBeVisible()
  await button(page, 'Next frame').click()
  await expect(page.getByRole('slider', { name: 'Visit frame' })).toHaveValue('101')
  await expect(page.locator('.sh-video-error')).toHaveCount(0)
})

test('seeded shuffles preserve shelf totals and missing positions while changing sequence scores', async ({
  page,
}) => {
  await page.goto(root + '?view=evidence')
  const scores = page.locator('.se-results strong')
  const sequence = page.getByRole('combobox', { name: 'Sequence', exact: true })
  const pair = page.getByRole('combobox', { name: 'Sample pair' })
  const note = page.locator('.se-note[aria-live]')
  const steps = page.locator('.se-step')
  const original = steps.locator('span:nth-of-type(2)')
  const shuffled = steps.locator('span:nth-of-type(3)')
  await expect(scores).toHaveText(['265 / 370', '91 / 146'])
  await expect(sequence.locator('option')).toHaveCount(42)
  await expect(steps).toHaveCount(16)
  await sequence.selectOption('3')
  await pair.selectOption('9')
  await expect(note).toContainText('Reference missing.')
  await button(page, 'Six cells').press('Enter')
  await expect(scores).toHaveText(['124 / 370', '76 / 225'])
  const initial = await original.allTextContents()
  await button(page, 'Shuffle answers').click()
  await expect(scores).toHaveText(['15 / 370', '8 / 225'])
  const first = await shuffled.allTextContents()
  expect(first).not.toEqual(initial)
  expect([...first].sort()).toEqual([...initial].sort())
  expect(first[9]).toBe('Off')
  await button(page, 'Shuffle again').click()
  await expect(scores).toHaveText(['15 / 370', '10 / 225'])
  expect(await shuffled.allTextContents()).not.toEqual(first)
  await button(page, 'Restore order').click()
  await expect(shuffled).toHaveCount(0)
  await expect(original).toHaveText(initial)
  await button(page, 'Shuffle answers').click()
  await expect(shuffled).toHaveText(first)
  await button(page, 'Local vision').click()
  await expect(scores).toHaveText(['24 / 370', '6 / 225'])
  const missing = (values: string[]) => values.map((v) => v === '?')
  expect(missing(await shuffled.allTextContents())).toEqual(missing(await original.allTextContents()))
  await button(page, 'Restore order').click()
  await expect(scores).toHaveText(['46 / 370', '14 / 225'])
  await pair.selectOption('2')
  await expect(note).toContainText('No complete shelf answer.')
  await narrow(page)
  await sequence.selectOption('0')
  await expect(button(page, 'Previous sequence')).toBeDisabled()
  await button(page, 'Next sequence').press('Space')
  await expect(sequence).toHaveValue('1')
  await sequence.selectOption('41')
  await expect(button(page, 'Next sequence')).toBeDisabled()
  await steps.last().press('Enter')
  await expect(pair).toHaveValue('14')
  await expect(page.locator('.se-step.se-on')).toHaveCount(2)
  await button(page, 'Find a wrong shift').click()
  await expect(note).toContainText('The targets differ.')
  await button(page, 'Two rows').click()
  await button(page, 'Find a hidden change').click()
  await expect(button(page, 'Six cells')).toHaveAttribute('aria-pressed', 'true')
  await expect(note).toContainText('hide a change')
  await exported(page, 'Sequence data', 'attention-order')
})

test('hand activity keeps paired recordings separate from individual errors', async ({ page }) => {
  await page.goto(root + '?view=evidence')
  const study = page.locator('#after')
  const rates = study.locator('.se-rates strong')
  const correct = study.locator('.se-score strong')
  const wrong = study.locator('td.se-error')
  const group = page.getByRole('combobox', { name: 'Recording group' })
  await expect(rates).toHaveText(['6 / 20', '10 / 20'])
  await expect(correct).toHaveText('30 / 40')
  await expect(wrong).toHaveText('4')
  await button(page, 'One photo').click()
  await expect(correct).toHaveText('25 / 40')
  await expect(wrong).toHaveText('4')
  await group.selectOption('first')
  await expect(rates).toHaveText(['2 / 9', '4 / 9'])
  await expect(correct).toHaveText('10 / 18')
  await expect(study.locator('dd')).toHaveText(['2', '2', '0', '5'])
  await group.selectOption('later')
  await button(page, 'Four photos').click()
  await expect(rates).toHaveText(['4 / 11', '6 / 11'])
  await expect(correct).toHaveText('17 / 22')
  await expect(wrong).toHaveText('1')
  await narrow(page)
  await exported(page, 'Study counts', 'after')
})

test('event chains change the denominator independently of the link window', async ({ page }) => {
  await page.goto(root + '?view=evidence')
  const linked = page.locator('.se-countline b')
  const rate = page.locator('.se-countline strong')
  const parts = page.locator('.se-outcomes b')
  await expect(linked).toHaveText('358 of 463')
  await expect(rate).toHaveText('77.3%')
  await expect(parts).toHaveText(['111', '70', '177'])
  await button(page, 'Start with reaches').click()
  await expect(linked).toHaveText('358 of 1,023')
  await expect(rate).toHaveText('35.0%')
  await expect(parts).toHaveText(['111', '70', '177'])
  await page.getByRole('combobox', { name: 'Frame difference' }).selectOption('4')
  await expect(linked).toHaveText('401 of 1,023')
  await expect(rate).toHaveText('39.2%')
  await expect(parts).toHaveText(['175', '103', '123'])
  await narrow(page)
  await exported(page, 'Sequence counts', 'action-chains')
})
test('the same reach gets different coverage after trimming, independently of the scripted check', async ({
  page,
}) => {
  await page.goto(root + '?view=evidence')
  const nav = page.getByRole('navigation', { name: 'Sources of evidence' })
  await nav.getByText('Frame timing').click()
  const bars = page.locator('.ec-time .ec-bars').first()
  await expect(bars).toContainText('128 / 138')
  await button(page, 'Before 2.5 s').click()
  await expect(bars).toContainText('90 / 138')
  await button(page, 'After 2.5 s').click()
  await expect(bars).toContainText('11 / 138')
  await page.getByLabel('Gesture coverage').selectOption('prior_both')
  await expect(bars.locator('strong')).toHaveText(['7 / 138', '9 / 138', '9 / 138'])
  const cases = page.locator('.ec-time .ec-bars').last()
  await expect(cases).toContainText('4 / 4')
  await expect(cases).toContainText('0 / 4')
  await exported(page, 'Recorded answers', 'visit-replies')
  await narrow(page)
  await exported(page, 'Study data', 'visit-windows')
  await nav.getByText('Lift or hold').click()
  const lifts = page.locator('.ec-lift')
  await expect(lifts).toContainText('243 / 696')
  await expect(lifts).toContainText('28 / 340')
  await button(page, 'Overlap').click()
  await expect(lifts).toContainText('293 / 340')
  await button(page, 'Hand rise').click()
  await page.getByLabel('Time relative to approach end').selectOption('early')
  await expect(lifts).toContainText('90 / 696')
  await page.getByLabel('Time relative to approach end').selectOption('late')
  await expect(lifts).toContainText('393 / 696')
  await narrow(page)
  await exported(page, 'Study data', 'kit-lift')
})

test('a second observation preserves the visit and links to the independent cue test', async ({
  page,
}) => {
  await page.goto(root + '?clip=B-reachA')
  await page.getByText('Where did she look next?').click()
  const nav = page.getByRole('navigation', { name: 'Reading experiments' })
  await expect(nav.getByRole('link', { name: 'Before grip' })).toHaveAttribute('aria-current', 'page')
  await expect(page.getByRole('combobox', { name: 'Visit', exact: true })).toHaveValue('B-reachA')
  await expect(page.locator('.gc-time [data-ready=ready]')).toHaveCount(2)
  await page.getByRole('combobox', { name: 'Visit', exact: true }).selectOption('A-reachB')
  await expect(page.locator('.gc-time [data-ready=ready]')).toHaveCount(2)
  await expect(page.getByText('Check the hand sequence')).toHaveAttribute(
    'href',
    '#/shopper?view=readings&clip=A-reachB',
  )
  await exported(page, 'Study data', 'glance')
  await narrow(page)
  await page.getByText('Try the eye test').click()
  await expect(nav.getByRole('link', { name: 'Eyes or hand?' })).toHaveAttribute('aria-current', 'page')
  await expect(page.locator('.gc-lab .gc-image')).toHaveAttribute('data-ready', 'ready')
  await expect(page.locator('.gc-results')).toHaveCount(0)
  await expect(button(page, 'Eye guide')).toHaveCount(0)
  await expect(page.locator('.gc-zoom')).not.toBeVisible()
  await button(page, 'Magnify').click()
  await expect(page.locator('.gc-zoom')).toBeVisible()
  await button(page, 'B · Apple').click()
  await expect(page.locator('.gc-panel')).toContainText('Your answer was Apple')
  await button(page, 'Eye guide').press('Enter')
  await expect(page.locator('.gc-image svg')).toHaveCount(1)
  await narrow(page)
  const data = JSON.parse(readFileSync('docs/glance.json', 'utf8'))
  const again = JSON.parse(readFileSync('docs/glance-repeat.json', 'utf8'))
  const local = JSON.parse(readFileSync('docs/glance-local.json', 'utf8'))
  const checkRow = async (id: string) => {
    const tags: Record<string, string> = { A: 'Berry', B: 'Apple', X: 'Elsewhere', U: 'Unclear' }
    await expect(page.locator('.gc-lab .gc-image')).toHaveAttribute('data-ready', 'ready')
    await expect(page.locator('.gc-panel tbody td[data-picked=true]')).toHaveText(
      [id.slice(-1), data.answers[id], again.answers[id], local.box[id], local.point[id]].map(
        (v) => tags[v],
      ),
    )
  }
  await checkRow('side-mid-B-A')
  await button(page, 'Eyes · B · Apple').click()
  await checkRow('side-mid-B-B')
  await page.locator('.gc-panel').getByRole('button', { name: 'Hand', exact: true }).click()
  await button(page, 'Hand · A · Berry').click()
  await checkRow('side-mid-A-B')
  await button(page, 'Head').click()
  await button(page, 'Head · Down').click()
  await checkRow('side-down-A-B')
  await page.getByRole('combobox', { name: 'Camera', exact: true }).selectOption('aisle')
  await checkRow('aisle-down-A-B')
  await button(page, 'Eyes').click()
  await page.getByRole('combobox', { name: 'Hand', exact: true }).selectOption('N')
  await checkRow('aisle-down-N-B')
  await page.locator('.gc-results').getByRole('button', { name: 'Camera' }).click()
  await expect(page.locator('.gc-results h2')).toHaveText('Correct rows by camera')
  await narrow(page)
  const saving = page.waitForEvent('download')
  await button(page, 'All readings').click()
  const body = JSON.parse(readFileSync(await (await saving).path(), 'utf8'))
  expect(body).toEqual({ study: data, repeat: again, local })
  await button(page, 'Try another').click()
  await expect(page.locator('.gc-results')).toHaveCount(0)
  await expect(page.locator('.gc-image svg')).toHaveCount(0)
  await expect(page.locator('.gc-zoom')).not.toBeVisible()
  await button(page, 'Go straight to the results').click()
  await expect(page.locator('.gc-results')).toBeVisible()
})

test('all 36 cue pictures reproduce the saved RGB bytes after switching conditions', async ({
  page,
}) => {
  test.setTimeout(120000)
  const { frames } = JSON.parse(readFileSync('docs/glance.json', 'utf8'))
  await page.goto(root + '?view=readings&part=cues')
  await button(page, 'Go straight to the results').click()
  for (const camera of ['aisle', 'side']) {
    await page.getByRole('combobox', { name: 'Camera', exact: true }).selectOption(camera)
    for (const head of ['up', 'mid', 'down']) {
      await page.getByRole('combobox', { name: 'Head', exact: true }).selectOption(head)
      for (const arm of ['N', 'A', 'B']) {
        await page.getByRole('combobox', { name: 'Hand', exact: true }).selectOption(arm)
        for (const eye of ['A', 'B']) {
          const name = [camera, head, arm, eye].join('-')
          await button(page, eye === 'A' ? 'Eyes · A · Berry' : 'Eyes · B · Apple').click()
          const image = page.locator('.gc-scene [data-ready=ready] canvas').first()
          await expect(image).toBeVisible()
          const hash = await image.evaluate(async (node: HTMLCanvasElement) => {
            const ctx = node.getContext('2d')!
            const data = ctx.getImageData(0, 0, node.width, node.height).data
            const rgb = new Uint8Array(3 * node.width * node.height)
            let j = 0
            for (let i = 0; i < data.length; i += 4) {
              rgb[j++] = data[i]
              rgb[j++] = data[i + 1]
              rgb[j++] = data[i + 2]
            }
            return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', rgb)), (v) =>
              v.toString(16).padStart(2, '0'),
            ).join('')
          })
          expect(hash, name).toEqual(frames[name].rgb)
        }
      }
    }
  }
})

test('examples preserve the scene and expose the decisions behind each pair', async ({ page }) => {
  test.setTimeout(90000)
  const read = (tag: string) => JSON.parse(readFileSync('docs/' + tag + '.json', 'utf8'))
  const table = read('referent')
  await page.goto(root + '?view=readings&clip=B-reachA&part=cues')
  await button(page, 'Go straight to the results').click()
  await page.getByText('Do two examples help?').click()
  const imgs = page.locator('.ca-eyes [data-ready=ready] canvas')
  await expect(imgs).toHaveCount(3)
  const rgb = async () =>
    await imgs.evaluateAll((canvases) => canvases.map((c) => (c as HTMLCanvasElement).toDataURL()))
  const data = await rgb()
  await expect(page.locator('.ca-replies b')).toHaveText(['Berry', 'Berry', 'Apple'])
  await button(page, 'Upper · Berry').click()
  await expect(imgs).toHaveCount(3)
  const changed = await rgb()
  expect(changed[0]).toBe(data[0])
  expect(changed[1]).not.toBe(data[1])
  expect(changed[2]).toBe(data[2])
  await page.getByRole('combobox', { name: 'Camera', exact: true }).selectOption('aisle')
  await expect(imgs).toHaveCount(3)
  await expect(page.locator('.ca-eyes figcaption')).toHaveText(['B · Apple', 'Now', 'A · Berry'])
  await page.getByText('Full scene', { exact: true }).click()
  await expect(page).toHaveURL(/clip=B-reachA&part=cues&pose=aisle-down-A-A$/)
  await expect(page.locator('.gc-scene [data-ready=ready]')).toBeVisible()
  const crop = await page
    .locator('.gc-scene canvas')
    .first()
    .evaluate((c: HTMLCanvasElement) => {
      const dest = document.createElement('canvas')
      dest.width = 96
      dest.height = 64
      dest.getContext('2d')!.drawImage(c, 495 - 48, 225 - 32, 96, 64, 0, 0, 96, 64)
      return dest.toDataURL()
    })
  await page.getByText('Do two examples help?').click()
  await expect(page).toHaveURL(/clip=B-reachA&part=examples&pose=aisle-down-A-A$/)
  await expect(imgs).toHaveCount(3)
  expect((await rgb())[1]).toEqual(crop)
  const counts = page.locator('.ca-read b')
  await expect(counts).toHaveText(['0/8', '0/8', '8/8', '30/36', '33/36', '36/36'])
  await button(page, 'Pictures').click()
  await expect(counts).toHaveText(['8/16', '7/16', '16/16', '66/72', '69/72', '72/72'])
  await narrow(page)
  const cells = page.locator('.ca-duo button')
  await expect(cells).toHaveCount(36)
  const summary = page.locator('.ca-legend span')
  await expect(summary).toHaveText(['33 both right', '0 unchanged', '3 unclear'])
  await button(page, 'Original').click()
  await expect(summary).toHaveText(['30 both right', '6 unchanged', '0 unclear'])
  await button(page, 'With examples').press('Enter')
  await expect(summary).toHaveText(['36 both right', '0 unchanged', '0 unclear'])
  for (let i = 0; i < 36; i++) {
    const key = String(Math.floor(i / 2) + 1).padStart(2, '0')
    const s = table.sample.settings[key]
    const right = s.first,
      left = right === 'A' ? 'B' : 'A'
    const h = i % 2 ? right : left
    await cells.nth(i).click()
    await expect(cells.nth(i)).toHaveAttribute('aria-pressed', 'true')
    await expect(page.locator('.ca-answer td')).toHaveText(
      ['photo', 'close', 'examples'].flatMap((m) =>
        [left, right].map((a) => {
          const call = table.answers[m][key + h + a]
          return call === 'U' ? 'Unclear' : call === right ? 'Right' : 'Left'
        }),
      ),
    )
  }
  await page.getByText('Where the photos come from', { exact: false }).click()
  await narrow(page)
  await exported(page, 'Photo data', 'referent')
  const save = page.waitForEvent('download')
  await button(page, 'Rendered data').click()
  const body = JSON.parse(readFileSync(await (await save).path(), 'utf8'))
  expect(body).toEqual({
    full: read('glance'),
    close: read('glance-close'),
    aligned: read('glance-alignment'),
    scale: read('glance-pixels'),
  })
  await page.goto(root + '?view=readings&part=cues&pose=__proto__')
  await expect(page.locator('.gc-question')).toBeVisible()
})

test('simulated hand marks track the chosen edit and independent early or late errors', async ({
  page,
}) => {
  await page.goto(root + '?view=evidence&study=timing')
  const timing = page.locator('.ec-marks')
  const bars = timing.locator('.ec-bars strong')
  await expect(bars).toHaveText(['128 / 138', '97 / 138', '136 / 138'])
  await button(page, 'Before 2.5 s').click()
  await button(page, 'After 2.5 s').click()
  await expect(bars).toHaveText(['11 / 138', '97 / 138', '136 / 138'])
  await page.getByLabel('Gesture coverage').selectOption('prior_both')
  await expect(bars).toHaveText(['7 / 138', '68 / 138', '93 / 138'])
  await narrow(page)
  const issue = timing.locator('.se-note')
  await timing.getByLabel('Arrival').selectOption('0')
  await timing.getByLabel('Start back').selectOption('4')
  await expect(issue).toContainText('119 of 138')
  await expect(issue).toContainText('117 caught both every time')
  await button(page, 'Reset mark times').click()
  await expect(issue).toContainText('136 of 138')
  await exported(page, 'Timing data', 'hand-timing')
  await timing.getByRole('link', { name: 'Try Mark a reach' }).click()
  await expect(button(page, 'Mark a reach')).toBeEnabled({ timeout: 25000 })
})

test('eye-tracker timing changes coverage and compares the same pickups across rules', async ({
  page,
}) => {
  await page.goto(root + '?view=evidence')
  await page.getByRole('navigation', { name: 'Sources of evidence' }).getByText('Before pickup').click()
  await expect(page).toHaveURL(/study=before$/)
  const table = page.locator('.vs-read')
  const gap = page.locator('.vs-pairs')
  await expect(table.locator('td')).toHaveText(['9,951', '64.1%', '7,465', '48.1%', '3,897', '25.1%'])
  await expect(gap.locator('dd')).toHaveText(['295', '6,349', '1,576'])
  await expect(gap).toContainText('+39.0 percentage points')
  await expect(gap).toContainText('35.6 to 42.6')
  await button(page, 'Answered only').click()
  await expect(table.getByRole('table')).toHaveAccessibleName('Matches across 13,559 pickups')
  await expect(table.locator('td')).toHaveText(['9,951', '73.4%', '7,465', '55.1%', '3,897', '28.7%'])
  await expect(gap).toContainText('+39.0 percentage points')
  await narrow(page)
  await button(page, '1,000 ms before pickup').click()
  await expect(table).toContainText('8,144')
  await expect(table).toContainText('31.0%')
  await expect(gap).toContainText('+10.2 percentage points')
  await button(page, '500 ms before pickup').press('Enter')
  await expect(table).toContainText('55.0%')
  await button(page, 'Just before pickup').press('Space')
  await expect(table).toContainText('12,000')
  await expect(table).toContainText('81.8%')
  await expect(gap).toContainText('45.8 percentage points')
  await page.getByText('How we counted looks and tested the timing').click()
  await narrow(page)
  await exported(page, 'Study data', 'virtual-shelf')
})

test('the gaze comparison keeps all three attempts in a person group and separates the reversed pictures', async ({
  page,
}) => {
  const read = (key: string) => JSON.parse(readFileSync('docs/' + key + '.json', 'utf8'))
  const primary = read('elevation')
  await page.goto(root + '?view=readings&clip=B-reachA&part=detail')
  await page.getByRole('link', { name: 'Test 50 people' }).click()
  await expect(page).toHaveURL(/clip=B-reachA&part=elevation$/)
  const lab = page.locator('.el-study')
  const selection = lab.getByRole('combobox', { name: 'Compare pairs' })
  const heading = lab.locator('.el-big')
  const counts = lab.locator('.el-rank tbody tr')
  await expect(selection).toHaveValue('all')
  await expect(heading).toContainText('/ 150')
  await expect(counts.nth(3).locator('td:not(.el-graphic)')).toHaveText(['122', '28', '0'])
  await expect(counts.last().locator('td:not(.el-graphic)')).toHaveText(['137', '8', '5'])
  await lab.getByRole('button', { name: 'When head tilt disagrees' }).click()
  await expect(selection).toHaveValue('opposes')
  await expect(heading).toContainText('/ 28')
  await expect(heading).toContainText('21 people')
  await expect(counts.last().locator('td:not(.el-graphic)')).toHaveText(['27', '1', '0'])
  await narrow(page)
  await selection.selectOption('opposed')
  await expect(heading).toContainText('13 people')
  await expect(counts.last().locator('td:not(.el-graphic)')).toHaveText(['15', '0', '0'])
  const matrix = lab.locator('.el-matrix tbody td')
  await lab.getByRole('combobox', { name: 'Compare answers' }).selectOption('4')
  await expect(matrix).toHaveCount(9)
  expect((await matrix.allTextContents()).map(Number).reduce((a, b) => a + b, 0)).toBe(15)
  await selection.selectOption('all')
  await expect(matrix.first()).toHaveText(String(read('elevation-routing').rules.agree.all.right))
  for (const summary of await lab.locator('.sh-detail summary').all()) await summary.click()
  await expect(lab.locator('.el-ranges li')).toHaveCount(5)
  await expect(lab.locator('.el-audits')).toContainText('50 pairs')
  const route = lab.locator('.el-second')
  const rules = read('elevation-routing')
  const choice = route.getByRole('combobox', { name: 'Which pairs go to Astra?' })
  await expect(choice).toHaveValue('fill')
  for (const key of Object.keys(rules.rules)) {
    await choice.selectOption(key)
    const { all, same } = rules.rules[key]
    await expect(route.locator('tbody tr').last().locator('td')).toHaveText(
      [all.right, all.wrong, all.unclear, all.requests].map(String),
    )
    await expect(route).toContainText(
      'call Astra ' + same.requests + ' times and pick a side on ' + same.direction,
    )
  }
  await exported(page, 'Seven rules', 'elevation-routing')
  await narrow(page)
  const pending = page.waitForEvent('download')
  await button(page, 'All 550 readings').click()
  const out = JSON.parse(readFileSync(await (await pending).path(), 'utf8'))
  expect(out).toEqual({ observations: primary, uncertainty: read('elevation-intervals') })
  await lab.getByRole('link', { name: 'Try a cutoff' }).click()
  await expect(lab.locator('.el-result')).toHaveCount(2)
  await lab.getByRole('link', { name: 'Compare readers' }).click()
  await expect(selection).toHaveValue('all')
  await expect(page).toHaveURL(/clip=B-reachA&part=elevation$/)
})

test('reversing target order keeps both controls and all paired outcomes', async ({ page }) => {
  const read = (name: string) => JSON.parse(readFileSync('docs/' + name + '.json', 'utf8'))
  const intervals = read('turn-pairs-intervals')
  await page.goto(root + '?view=readings&clip=B-reachA&part=elevation')
  await page.getByRole('link', { name: 'Turn the head', exact: true }).click()
  await expect(page).toHaveURL(/clip=B-reachA&part=elevation&test=pairs$/)
  await expect(page.locator('.pt-edge')).toHaveCount(4)
  await expect(page.getByRole('link', { name: 'Turn the head', exact: true })).toHaveAttribute(
    'aria-current',
    'page',
  )
  const reader = page.getByRole('combobox', { name: 'Reader and input' })
  const check = async (sample: string) => {
    const key = await reader.inputValue()
    const expected = intervals[sample][key]
    await expect(page.locator('.pt-report strong')).toHaveText([
      String(expected.both.count),
      String(expected.direction.count),
    ])
    await expect(page.locator('.pt-report .el-scale b')).toHaveText(
      expected.strict.count + ' of ' + expected.strict.denominator + ' sets',
    )
  }
  await check('all')
  await button(page, 'Compare with Intel').click()
  await expect(reader).toHaveValue('intel2')
  await check('all')
  await page.getByText('How precise are these numbers?').click()
  const rounding = (100 * intervals.all.intel2.both.lower).toFixed(1)
  await expect(page.locator('.sh-detail[open]')).toContainText(rounding + '–')
  await narrow(page)
  for (const option of ['visible', 'head', 'intel0', 'intel5']) {
    await reader.selectOption(option)
    await check('all')
  }
  await button(page, '24 detail checks').press('Enter')
  await expect(reader).toHaveValue('visible')
  await check('detail')
  await button(page, 'Cover eyes').click()
  await expect(reader).toHaveValue('eyes')
  await check('detail')
  for (const option of ['lower', 'quarter', 'eighth', 'intel2', 'quarter2', 'eighth2']) {
    await reader.selectOption(option)
    await check('detail')
  }
  await narrow(page)
  await button(page, 'All 150 sets').click()
  await expect(reader).toHaveValue('visible')
  await check('all')
  const pending = page.waitForEvent('download')
  await button(page, 'All 984 readings').click()
  expect(JSON.parse(readFileSync(await (await pending).path(), 'utf8'))).toEqual({
    observations: read('turn-pairs'),
    intervals,
    intel: read('elevation-turn'),
  })
  await page.getByRole('link', { name: 'Try a cutoff' }).click()
  await expect(page.locator('.el-result dd')).toHaveCount(7)
})

test('cutoff withholds small changes but often calls a direction as head pose changes', async ({
  page,
}) => {
  await page.goto(root + '?view=readings&clip=A-reachB&part=elevation&test=turn')
  const tally = page.locator('.el-result dd')
  const nav = page.getByRole('navigation', { name: 'Reading experiments' })
  const combos = page.locator('.el-options')
  const change = (name: string, id: string) => combos.getByRole('combobox', { name }).selectOption(id)
  await expect(nav.getByRole('link', { name: 'Gaze change' })).toHaveAttribute('aria-current', 'page')
  await expect(tally).toHaveText(['161', '25', '102', '12', '141', '147', '12'])
  await expect(page.locator('.el-result').last()).toContainText('44 of 50 people')
  await change('Extra checks', 'both')
  await expect(tally).toHaveText(['57', '7', '32', '8', '40', '41', '3'])
  await expect(page.locator('.el-result').last()).toContainText('25 of 34 people')
  await change('Head position', 'lr')
  await expect(tally).toHaveText(['53', '13', '30', '4', '59', '37', '4'])
  await change('Head position', 'fixed')
  await expect(tally).toHaveText(['81', '1', '63', '5', '0', '48', '2'])
  await expect(combos.getByRole('combobox', { name: 'Extra checks' })).toBeDisabled()
  await change('Image size', '8')
  await expect(tally).toHaveText(['76', '4', '65', '5', '5', '43', '2'])
  await expect(page.locator('.el-scale')).toContainText('57 stayed correct')
  await narrow(page)
  await button(page, '0°').press('Enter')
  await expect(tally).toHaveText(['129', '16', '0', '5', '48', '0', '2'])
  await button(page, '5°').click()
  await expect(tally).toHaveText(['9', '1', '135', '5', '0', '48', '2'])
  await button(page, 'Reset controls').click()
  await expect(tally).toHaveText(['161', '25', '102', '12', '141', '147', '12'])
  await page.getByText('What does a direction tell us?').click()
  await expect(page.locator('.el-study .sh-detail[open]')).toContainText('400 frames')
  await exported(page, 'All 800 comparisons', 'elevation-turn')
  await page.getByRole('link', { name: 'Check the effect on visit counts' }).click()
  await expect(page).toHaveURL(/view=counts$/)
})

test('face detail separates a clear answer from getting both targets right', async ({ page }) => {
  await page.goto(root + '?view=readings&clip=A-reachB')
  await page
    .getByRole('navigation', { name: 'Reading experiments' })
    .getByRole('link', { name: 'Face detail' })
    .click()
  await expect(page).toHaveURL(/part=detail$/)
  const bars = page.locator('.fd-bars b')
  const panel = page.locator('.fd-answer')
  const filter = page.locator('.fd-filter select')
  const groups = panel.locator('.fd-target strong')
  await expect(bars).toHaveText(['14/18', '13/18', '1/18', '16/18', '0/18'])
  await expect(groups).toHaveText(['16/18', '2/18'])
  await expect(panel).toContainText('32 times')
  await narrow(page)
  await page.getByRole('button', { name: /^Eyes covered/ }).press('Space')
  await expect(groups).toHaveText(['12/18', '0/18'])
  await expect(panel.locator('[data-result=unclear]')).toHaveCount(13)
  await filter.selectOption('ordinary')
  await expect(bars).toHaveText(['13/17', '13/17', '1/17', '15/17', '0/17'])
  await page.locator('.fd-table summary').click()
  const rows = page.locator('.fd-table tbody tr')
  await expect(rows).toHaveCount(17)
  await expect(rows.getByRole('rowheader', { name: '13' })).toHaveCount(0)
  await filter.selectOption('front')
  await expect(bars).toHaveText(['6/6', '6/6', '0/6', '6/6', '0/6'])
  await expect(rows).toHaveCount(6)
  await filter.selectOption('3')
  await expect(bars).toHaveText(['4/6', '4/6', '1/6', '5/6', '0/6'])
  await filter.selectOption('all')
  await page.getByRole('button', { name: /^Quarter detail/ }).click()
  await expect(rows.nth(5).locator('td[data-result]')).toHaveText(['Left', 'Right'])
  await expect(rows.nth(8).locator('td[data-result]')).toHaveText(['Right', 'Left'])
  expect(
    await page
      .locator('.fd-table :is(td,th)')
      .evaluateAll((nodes) => nodes.every((n) => n.scrollWidth <= n.clientWidth + 1)),
  ).toBe(true)
  await narrow(page)
  await exported(page, 'All 180 readings', 'referent-stress')
  await page.getByRole('link', { name: 'Compare labelled examples' }).click()
  await expect(page).toHaveURL(/clip=A-reachB&part=examples$/)
})

test('occupied spots distinguish object identity across matched delays and radii', async ({ page }) => {
  await page.goto(root + '?view=evidence')
  await page.getByRole('navigation', { name: 'Sources of evidence' }).getByText('After pickup').click()
  await expect(page).toHaveURL(/study=after$/)
  const d = page.locator('.ap-grid')
  const totals = d.locator('dd')
  const matched = d.locator('aside')
  await expect(totals).toHaveText(['72 8.3%', '274 31.6%', '522 60.1%'])
  await expect(matched).toContainText('72 of 346')
  await expect(d).toContainText('868 readable')
  await button(page, 'Vary delay').click()
  await expect(matched).toContainText('54 of 264')
  await expect(d).toContainText('701 departures')
  await narrow(page)
  await d.getByRole('button', { name: /^15 s/ }).press('Enter')
  await expect(matched).toContainText('15 of 77')
  await button(page, 'Vary radius').click()
  await expect(d).toContainText('864 departures')
  await d.getByRole('button', { name: /^15 cm/ }).press('Space')
  await expect(matched).toContainText('88 of 460')
  await button(page, 'One minute').click()
  await expect(matched).toContainText('72 of 346')
  await page.getByText('What counted as an occupied spot?').click()
  await narrow(page)
  await exported(page, 'Study data', 'delayed-check')
})

test('eye measurements distinguish all events from clear calls and head from eye motion', async ({
  page,
}) => {
  await page.goto(root + '?view=evidence&study=gaze')
  const panel = page.locator('.ml-study')
  await expect(panel).toContainText('1,435')
  await expect(panel).toContainText('885')
  await button(page, 'Clear gaze only').click()
  await expect(panel).toContainText('918')
  await expect(panel).toContainText('96.4%')
  await button(page, 'Participant 6').click()
  await expect(panel).toContainText('97.3%')
  await narrow(page)
  await exported(page, 'Study counts', 'mogaze')
  const head = page.locator('.ec-head')
  await expect(head).toContainText('707 of 773')
  await button(page, 'Follow nine targets').click()
  await expect(head).toContainText('952 of 981')
  const slider = page.getByRole('slider', { name: 'Inspect a second' })
  await slider.press('End')
  await expect(head).toContainText('From 33 s')
  await expect(head).toContainText('8.71°')
  await button(page, 'Hold centre').click()
  await slider.press('Home')
  await expect(head).toContainText('From 1 s')
  await expect(head).toContainText('1.18°')
  await narrow(page)
  await exported(page, 'Study data', 'head-control')
})
test('filtering preserves complete visits and the archived procedure behind each answer', async ({
  page,
}) => {
  await page.goto(root + '?view=counts')
  const n = page.locator('.vp-matches')
  const list = page.locator('.vp-list a')
  const item = page.getByRole('group', { name: 'Filter by item state' })
  await expect(list).toHaveCount(14)
  await item.getByRole('button', { name: /Out and back/ }).click()
  await expect(list).toHaveCount(4)
  await page.getByRole('group', { name: 'Filter by first look' }).getByText('Upper row').click()
  await expect(list).toHaveCount(2)
  await page.getByRole('group', { name: 'Filter by reached for' }).getByText('Lower row').click()
  await expect(n).toContainText('1 / 14')
  await expect(list).toHaveCount(1)
  await expect(list).toHaveAttribute('href', /#\/shopper\?view=readings&clip=A-reachB/)
  await expect(item.getByRole('button', { name: /No lift visible/ })).toBeEnabled()
  await button(page, 'Clear filters').click()
  await expect(list).toHaveCount(14)
  await page.getByLabel('Recorded reading procedure').selectOption('joint')
  await item.getByRole('button', { name: /Unclear/ }).click()
  await expect(list).toHaveCount(3)
  await narrow(page)
  await list.first().click()
  await expect(button(page, 'Together')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.sh-reader .se-warn')).toBeVisible()
})

test('fixed row margins vary in feasible pairs and a count file reopens without footage', async ({
  page,
}) => {
  await page.goto(root + '?view=counts')
  await button(page, 'Pair 1').click()
  const range = page.getByRole('slider', { name: 'Same-row matches with unchanged totals' })
  await expect(range).toHaveValue('2')
  await range.press('Home')
  await expect(range).toHaveValue('0')
  const cells = page.locator('.vp-limits td')
  await expect(cells).toHaveText(['0', '1', '1', '0'])
  await expect(page.locator('.vp-matches')).toContainText('2 / 2')
  await button(page, 'Reset').click()
  await expect(cells).toHaveText(['1', '0', '0', '1'])
  await button(page, 'Pair 2').click()
  await expect(range).toHaveValue('0')
  await expect(cells).toHaveText(['0', '1', '1', '0'])
  const ready = page.waitForEvent('download')
  await button(page, 'Counts JSON').click()
  const bytes = readFileSync(await (await ready).path())
  const parsed = JSON.parse(bytes.toString('utf8'))
  expect(parsed.total).toBe(2)
  await button(page, 'All 14').click()
  const input = page.getByLabel('Visit counts file')
  const name = 'not-for-storage.json'
  await input.setInputFiles({ name, mimeType: 'application/json', buffer: bytes })
  await expect(page.locator('.vp-details')).toHaveCount(0)
  await expect(page.locator('.vp-matches')).toContainText('2 / 2')
  await expect(cells).toHaveText(['0', '1', '1', '0'])
  await input.setInputFiles({
    name,
    mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify({ ...parsed, total: 200 })),
  })
  await expect(page.locator('.vp-page')).toContainText('did not pass the count checks')
  await expect(cells).toHaveText(['0', '1', '1', '0'])
  await expect(page.locator('body')).not.toContainText(name)
  await narrow(page)
  await button(page, 'Close file').click()
  await expect(page.locator('.vp-matches')).toContainText('14 / 14')
})

test('first-look uncertainty keeps both full-report extremes separate from filtered observations', async ({
  page,
}) => {
  await page.goto(root + '?view=counts')
  const key = (name: string) => button(page, name)
  const view = key('Check first looks')
  const ignore = key('Ignore first looks')
  const chart = page.locator('.lr-bar b')
  const answer = page.locator('.lr-results strong')
  const changes = page.getByRole('slider', { name: 'First looks allowed to switch rows' })
  const exportCounts = async () => {
    const ready = page.waitForEvent('download')
    await key('Counts JSON').click()
    return readFileSync(await (await ready).path())
  }
  for (const same of [true, false]) {
    await key(same ? 'Pair 1' : 'Pair 2').click()
    await page.getByRole('group', { name: 'Filter by reached for' }).getByText('Lower row').click()
    await expect(page.locator('.vp-matches')).toContainText('1 / 2')
    await view.click()
    const original = same ? '2 same · 0 crossed' : '0 same · 2 crossed'
    await expect(chart).toHaveText([original])
    const saved = await exportCounts()
    await expect(changes).toHaveValue('0')
    await key('Change one look').press('Enter')
    const tie = '1 same · 1 crossed'
    await expect(chart).toHaveText([original, same ? tie : original, same ? original : tie])
    await expect(answer).toContainText('A tie is possible')
    await changes.press('End')
    await expect(answer).toContainText('Either pattern')
    await expect(changes).toHaveValue('2')
    await key('See reaches and item outcomes').click()
    await expect(page.locator('.lr-row dd')).toHaveText([
      '1',
      '0',
      '0',
      '0',
      '1',
      '1',
      '0',
      '0',
      '0',
      '1',
      '0',
      '0',
      '0',
      '0',
      '0',
      '0',
      '0',
      '0',
      '0',
      '0',
      '2',
      '0',
      '0',
      '0',
      '2',
    ])
    expect((await exportCounts()).equals(saved)).toBe(true)
    await key('Visit paths').click()
    await expect(page.locator('.vp-matches')).toContainText('1 / 2')
  }
  const source = JSON.parse(readFileSync('docs/visit-counts.json', 'utf8'))
  const load = async (counts: { look: string; reach: string; item: string; n: number }[]) => {
    const total = counts.reduce((v, x) => v + x.n, 0)
    await page.getByLabel('Visit counts file').setInputFiles({
      name: 'aggregate.json',
      mimeType: 'application/json',
      buffer: Buffer.from(JSON.stringify({ ...source, source: 'local', total, counts })),
    })
    await expect(page.locator('.vp-matches')).toContainText(total + ' / ' + total)
    await view.click()
  }
  await load([
    { look: 'A', reach: 'A', item: 'U', n: 3 },
    { look: 'U', reach: 'B', item: 'H', n: 2 },
    { look: 'X', reach: 'U', item: 'R', n: 3 },
    { look: 'U', reach: 'N', item: 'S', n: 1 },
  ])
  await expect(chart).toHaveText(['3 same · 0 crossed', '3 same · 2 crossed', '5 same · 0 crossed'])
  await expect(answer).toHaveText('Same row still leads in every case.')
  await key('Change one look').click()
  await expect(chart.nth(1)).toHaveText('2 same · 3 crossed')
  await narrow(page)
  await expect(answer).toContainText('Either pattern')
  await ignore.click()
  await expect(page.locator('.lr-total dd')).toHaveText(['3', '2', '1', '3', '9'])
  await expect(page.locator('.vp-list')).toHaveCount(0)
  await narrow(page)
  await load([{ look: 'A', reach: 'B', item: 'R', n: 1 }])
  await key('Change one look').click()
  await expect(answer).toContainText('A tie is impossible')
  await load([{ look: 'U', reach: 'U', item: 'U', n: 1000 }])
  await expect(changes).toHaveCount(0)
  await expect(chart).toHaveText([
    '0 same · 0 crossed',
    '0 same · 1000 crossed',
    '1000 same · 0 crossed',
  ])
  await narrow(page)
  await ignore.click()
  await narrow(page)
  await load([{ look: 'U', reach: 'N', item: 'R', n: 1 }])
  await expect(page.locator('.lr-check h3')).toHaveText('No visits to compare')
  await expect(answer).toHaveCount(0)
})

test('the eye tracker replay separates the gaze sample, hand estimate and uncertain interval', async ({
  page,
}) => {
  await page.goto(root)
  await page.getByText('Watch a real hand and gaze').click()
  const picture = page.locator('.wc-picture')
  const video = picture.locator('video')
  const slider = page.getByRole('slider', { name: 'Workbench frame' })
  async function frame(index: number) {
    await expect(slider).toHaveValue(String(index))
    await expect
      .poll(() =>
        video.evaluate((v: HTMLVideoElement) => (v.seeking ? -1 : Math.floor(v.currentTime * 30))),
      )
      .toBe(index)
  }
  await expect(picture).toHaveAttribute('data-ready', 'ready')
  await frame(85)
  await expect(page.locator('.wc-current b')).toHaveText(['Plate', 'Tray side'])
  await expect(page.locator('.wc-reading h3')).toHaveText('333–367 ms')
  await button(page, 'Gaze on plate Frame 81').click()
  await frame(81)
  await expect(page.locator('.wc-sync')).toHaveText('Cursor and sample differ')
  await button(page, 'After crossing, frame 92').click()
  await frame(92)
  await expect(page.locator('.wc-current b')).toHaveText(['Plate', 'Plate side'])
  await button(page, 'Previous frame').click()
  await frame(91)
  await expect(page.locator('.wc-current b')).toHaveText(['Plate', 'Tray side'])
  await page.getByLabel('Line position').selectOption('1')
  await expect(page.locator('.wc-current b')).toHaveText(['Plate', 'Plate side'])
  await expect(page.locator('.wc-reading h3')).toHaveText('300–333 ms')
  await button(page, 'Single frames').click()
  await expect(page.locator('.wc-reading h3')).toHaveText('Unresolved')
  await expect(picture.locator('svg g')).toHaveCount(0)
  await page.locator('.wc-steps button').last().click()
  await expect(page.locator('.wc-reading h3')).toHaveText('False crossing')
  await button(page, 'Before crossing, frame 409').click()
  await frame(409)
  await expect(page.locator('.wc-current b')).toHaveText(['Tray', 'Outside crop'])
  await button(page, 'Video tracker').click()
  await expect(page.locator('.wc-current b')).toHaveText(['Tray', 'Tray side'])
  await button(page, 'See finish').click()
  await frame(423)
  await button(page, 'Compare with start Frame 0').click()
  await frame(0)
  await slider.press('ArrowRight')
  await button(page, 'Next frame').click()
  await frame(2)
  await expect(page.locator('.wc-sync')).toHaveText('Gaze reading withheld')
  await page.getByLabel('Playback speed').selectOption('1')
  await button(page, 'Play from this frame').click()
  await expect.poll(async () => Number(await slider.inputValue())).toBeGreaterThan(4)
  await button(page, 'Pause recording').click()
  await frame(Number(await slider.inputValue()))
  await slider.press('End')
  await frame(516)
  await button(page, 'Play recording').click()
  await expect.poll(async () => Number(await slider.inputValue())).toBeLessThan(516)
  await button(page, 'Pause on this frame').click()
  await frame(Number(await slider.inputValue()))
  await exported(page, 'Timing data', 'workcell')
  await narrow(page)
  await page.getByRole('navigation', { name: 'Sources of evidence' }).getByText('Eye trackers').click()
  await expect(video).toHaveCount(0)
})

test('a wrong workcell film blocks overlay playback until the matching film loads', async ({ page }) => {
  test.skip(Boolean(offline), 'Requires an HTTP request')
  const url = '**/api/interactions/table.mp4'
  await page.route(url, (route) =>
    route.fulfill({ status: 200, contentType: 'video/mp4', body: 'invalid' }),
  )
  await page.goto(root + '?view=evidence&study=workcell')
  await expect(page.locator('.wc-fallback')).toContainText('could not be verified')
  await expect(button(page, 'Play recording')).toBeDisabled()
  await expect(page.locator('.wc-picture svg')).toHaveCount(0)
  await page.unroute(url)
  await button(page, 'Retry').click()
  await expect(page.locator('.wc-picture')).toHaveAttribute('data-ready', 'ready')
})

test('automatic motion reports every suggestion, including those outside a reach', async ({ page }) => {
  await page.goto(root + '?view=evidence')
  await page.getByRole('navigation', { name: 'Sources of evidence' }).getByText('Find motion').click()
  const budget = page.locator('.ss-budget')
  await expect(budget.locator('h3 strong')).toHaveText('323')
  await expect(budget.locator('dd')).toHaveText(['58', '15', '119', '131'])
  const rows = page.getByRole('group', { name: 'Select a method' }).locator('button')
  await expect(rows.locator('b')).toHaveText(['58 / 138', '62 / 138', '72 / 138'])
  await page.getByLabel('Required phases').selectOption('both')
  await expect(rows.locator('b')).toHaveText(['68 / 138', '78 / 138', '87 / 138'])
  await rows.last().click()
  await expect(budget.locator('dd')).toHaveText(['72', '24', '158', '167'])
  await button(page, 'Shelf line').click()
  await expect(rows).toHaveCount(5)
  await expect(rows.nth(2)).toHaveAttribute('aria-pressed', 'true')
  await page.getByLabel('Required phases').selectOption('exact')
  await expect(rows.locator('b')).toHaveText([
    '45 / 138',
    '66 / 138',
    '69 / 138',
    '66 / 138',
    '61 / 138',
  ])
  await rows.first().click()
  await expect(budget.locator('h3 strong')).toHaveText('277')
  await button(page, 'Other methods').click()
  await expect(rows.last()).toContainText('45 / 138')
  await rows.nth(3).click()
  await expect(budget.locator('h3 strong')).toHaveText('775')
  await expect(page.locator('.ss-study .se-note')).toContainText('gains 7 cases and loses 4')
  await narrow(page)
  await exported(page, 'Clip counts', 'edge-browser')
  await exported(page, 'Full results', 'shelf-events')
  await page.getByText('Try the motion picker').click()
  await expect(page).toHaveURL(/view=try&clip=A-reachB$/)
})
test('one movement choice compares reviews at fixed cost and links both readers to the same endings', async ({
  page,
}) => {
  const report = JSON.parse(readFileSync(resolve('docs/triage.json'), 'utf8'))
  const url = root + '?view=evidence&study=motion'
  await page.goto(url + '&test=budget')
  const nav = page.getByRole('navigation', { name: 'Motion questions' })
  const step = (name: string) => nav.getByRole('link', { name, exact: true })
  const rows = page.getByRole('group', { name: 'Pick one strategy' }).locator('button')
  const bucket = page.locator('.ss-budget')
  await expect(step('Pick one')).toHaveAttribute('aria-current', 'page')
  await expect(rows.nth(2)).toHaveAttribute('aria-pressed', 'true')
  await expect(rows.locator('b')).toHaveText(
    ['all', 'first', 'strongest', 'last', 'oracle'].map((k) => String(report.methods[k].hits)),
  )
  await expect(bucket.locator('h3 strong')).toHaveText(String(report.methods.strongest.hits))
  await rows.first().click()
  await expect(bucket.locator('dd')).toHaveText([
    String(report.methods.all.opening),
    String(report.methods.all.hits - report.methods.all.opening),
    String(report.methods.all.duplicates),
    String(report.methods.all.extra - report.methods.all.duplicates),
  ])
  await button(page, '67 with several suggestions').click()
  await expect(rows.locator('b')).toHaveText(
    ['all', 'first', 'strongest', 'last', 'oracle'].map((k) => String(report.multiple[k].hits)),
  )
  await narrow(page)
  await step('Filter with Astra').click()
  await expect(page).toHaveURL(url + '&test=filter')
  await expect(page.locator('.mr-coverage b')).toHaveText(['98%', '18.7%'])
  const filter = page.getByRole('group', { name: 'Filter strategy' })
  const controls = filter.locator('button')
  await expect(controls.nth(1)).toHaveAttribute('aria-pressed', 'true')
  const kept = String(report.methods.gate.offers)
  await expect(controls.locator(':scope > span:last-child')).toHaveText(['131', kept, kept])
  for (const [i, key] of ['strongest', 'gate', 'matched'].entries()) {
    await controls.nth(i).click()
    const current = report.methods[key]
    await expect(page.locator('.mr-filter dd')).toHaveText(
      [
        current.hits,
        current.extra,
        report.methods.strongest.hits - current.hits,
        report.methods.strongest.extra - current.extra,
      ].map(String),
    )
  }
  await narrow(page)
  await step('Read the ending').click()
  const truth = page.getByLabel('True action in last picture')
  await expect(truth.locator('option')).toHaveCount(2)
  await button(page, 'All clear labels').click()
  await expect(truth.locator('option')).toHaveCount(6)
  const matrix = page.locator('.mr-grid').last()
  for (const choice of ['product', 'shelf', 'reach', 'inside', 'withdraw', 'other']) {
    await truth.selectOption(choice)
    await expect(matrix.locator('tbody tr[data-hit=true] td')).toHaveText(
      ['still', 'context'].map((arm) => String(report.terminal[arm][choice][choice])),
    )
    await expect(matrix.locator('tbody td')).toHaveText(
      ['product', 'shelf', 'reach', 'inside', 'withdraw', 'other', 'unknown', 'invalid'].flatMap((key) =>
        ['still', 'context'].map((arm) => String(report.terminal[arm][choice][key])),
      ),
    )
  }
  await button(page, 'Product or shelf').click()
  await expect(truth).toHaveValue('product')
  await narrow(page)
  const waiting = page.waitForEvent('download')
  await button(page, 'Study counts').click()
  const exportFile = await waiting
  expect(exportFile.suggestedFilename()).toBe('Sightline-triage.json')
  expect(JSON.parse(readFileSync(await exportFile.path(), 'utf8'))).toEqual(report)
  await page.goBack()
  await expect(step('Filter with Astra')).toHaveAttribute('aria-current', 'page')
  await step('All suggestions').click()
  await expect(page.locator('.ss-budget h3 strong')).toHaveText('323')
  await expect(page).toHaveURL(url)
})

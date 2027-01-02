import { expect, test as base, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'

const clip = '/#/actions?study=clip'
const marker = 'private-action-fixture'
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const tab = (page: Page, name: string) =>
  page.locator('.act-tabs').getByRole('link', { name, exact: true })
const checkCode = (page: Page) => page.locator('.lab-packet summary .mono').innerText()
const reply = (page: Page) => page.getByLabel('Reader reply')
const confirm = (page: Page) => button(page, 'Confirm order and position')
const side = (page: Page) => page.getByLabel('Shelf position in the image')

type Traffic = { private: boolean; media: string[]; downloads: string[] }

// Exercise the real installed endpoints. Block and report writes or external
// requests even if the application would otherwise ignore a failed request.
const test = base.extend<{ traffic: Traffic }>({
  traffic: async ({ context, page, baseURL }, use) => {
    const traffic: Traffic = { private: false, media: [], downloads: [] }
    const problems: string[] = []
    const origin = new URL(baseURL!).origin
    await context.route(/^https?:/, (route) => {
      const request = route.request()
      const url = new URL(request.url())
      // Back and Forward can re-request the fixed icon when routing disables browser caching.
      const icon = request.method() === 'GET' && url.href === origin + '/mark.svg'
      if (
        (traffic.private && !icon) ||
        url.origin !== origin ||
        !['GET', 'HEAD'].includes(request.method()) ||
        url.href.includes(marker)
      ) {
        problems.push(request.method() + ' ' + url.origin + url.pathname)
        return route.abort()
      }
      if (url.pathname.startsWith('/api/interactions/')) traffic.media.push(url.pathname)
      return route.continue()
    })
    await context.routeWebSocket('**/*', (socket) => {
      problems.push('WebSocket connection')
      return socket.close()
    })
    // The installed CSP can stop an attempted upload before route() sees a request.
    await context.addInitScript(() => {
      document.addEventListener('securitypolicyviolation', (event) => {
        throw new Error('Blocked by Content Security Policy: ' + event.effectiveDirective)
      })
    })
    page.on('pageerror', (error) => problems.push(error.message))
    page.on('download', (file) => traffic.downloads.push(file.suggestedFilename()))
    await use(traffic)
    expect(problems).toEqual([])
  },
})

test.use({ serviceWorkers: 'block' })

async function storage(page: Page) {
  return page.evaluate(async () => ({
    local: JSON.stringify(localStorage),
    session: JSON.stringify(sessionStorage),
    cookies: document.cookie,
    caches: await caches.keys(),
    databases: (await indexedDB.databases()).map((db) => db.name),
    history: history.state,
  }))
}

async function noOverflow(page: Page) {
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth - innerWidth),
  ).toBeLessThanOrEqual(1)
}

test('seeking to the opening still enables the film even without loadeddata', async ({ page }) => {
  await page.addInitScript(() => {
    document.addEventListener('loadeddata', (event) => event.stopImmediatePropagation(), true)
  })
  await page.goto('/#/actions?study=transfer&route=BA&plan=B')
  const movie = page.locator('video[aria-label="Simulated transfer from slot B to slot A"]')
  await expect
    .poll(() => movie.evaluate((v: HTMLVideoElement) => !v.seeking && Math.floor(v.currentTime * 24)))
    .toBe(66)
  await expect(button(page, 'Play from start')).toBeEnabled()
  const frame = page.getByRole('slider', { name: 'Video frame' })
  await frame.press('Home')
  await expect(frame).toHaveValue('0')
})

test('installed film supports keyboard playback, guides and a history-safe plan change', async ({
  page,
  traffic,
}) => {
  await page.setViewportSize({ width: 360, height: 800 })
  const file = '/api/interactions/route-BA.mp4'
  const [response] = await Promise.all([
    page.waitForResponse((r) => r.url().endsWith(file)),
    page.goto('/#/actions?study=transfer&route=BA&plan=B'),
  ])
  expect([200, 206]).toContain(response.status())
  expect(response.headers()).toMatchObject({
    'content-type': 'video/mp4',
    'accept-ranges': 'bytes',
    'cache-control': 'private, no-store',
    'cross-origin-resource-policy': 'same-origin',
  })
  const movie = page.locator('video[aria-label="Simulated transfer from slot B to slot A"]')
  const frame = page.getByRole('slider', { name: 'Video frame' })
  const guides = button(page, 'Slot guides')
  const plan = page.getByRole('group', { name: 'Allowed slot' })
  const verdict = page.locator('.change-decision')
  await expect(movie).toHaveJSProperty('videoWidth', 1280)
  await expect(verdict).toHaveAttribute('data-state', 'check')
  await expect(button(page, 'Play from start')).toBeEnabled()
  await expect(frame).toHaveValue('66')
  await button(page, 'Play from start').press('Space')
  await expect(button(page, 'Pause')).toBeVisible()
  await expect
    .poll(() =>
      movie.evaluate((v: HTMLVideoElement) => !v.paused && v.currentTime > 0.25 && v.currentTime < 2),
    )
    .toBe(true)
  await page.keyboard.press('Space')
  await expect(movie).toHaveJSProperty('paused', true)
  const seekPosition = () =>
    movie.evaluate((v: HTMLVideoElement) => !v.seeking && Math.floor(v.currentTime * 24))
  await frame.press('Home')
  await expect.poll(seekPosition).toBe(0)
  await expect(frame).toHaveAttribute('aria-valuetext', 'Frame 0 · Seated in B')
  await frame.press('ArrowRight')
  await expect.poll(seekPosition).toBe(1)
  await expect(frame).toHaveValue('1')
  await frame.press('End')
  await expect.poll(seekPosition).toBe(132)
  await expect(frame).toHaveAttribute('aria-valuetext', 'Frame 132 · Seated in A')
  const overlay = page.locator('.change-video .act-overlay')
  await expect(overlay.locator('text')).toHaveText(['A', 'B'])
  await guides.press('Space')
  await expect(overlay).toHaveCount(0)
  await plan.getByRole('button', { name: 'A only' }).press('Enter')
  await expect(verdict).toHaveAttribute('data-state', 'allowed')
  await expect(guides).toHaveAttribute('aria-pressed', 'false')
  await expect(frame).toHaveValue('132')
  await noOverflow(page)
  const saved = page.url()
  expect(saved).toContain('route=BA&plan=A')
  await tab(page, 'Try a clip').press('Enter')
  await expect(button(page, 'Open video')).toBeEnabled()
  await page.goBack()
  await expect(page).toHaveURL(saved)
  await expect(plan.getByRole('button', { name: 'A only' })).toHaveAttribute('aria-pressed', 'true')
  await expect(verdict).toHaveAttribute('data-state', 'allowed')
  await page.goForward()
  await expect(page).toHaveURL(clip)
  expect(traffic.media).toContain(file)
  expect(traffic.downloads).toEqual([])
})

test('only the explicit installed example reads the server, even with the same MP4 opened privately', async ({
  page,
  context,
  baseURL,
  traffic,
}) => {
  await context.addCookies([{ name: 'probe', value: 'local-only', url: baseURL! }])
  await page.goto(clip)
  await expect(button(page, 'Open video')).toBeEnabled()
  expect(traffic.media).toEqual([])
  const example = '/api/interactions/route-AB.mp4'
  const [request] = await Promise.all([
    page.waitForRequest((r) => r.url().endsWith(example)),
    button(page, 'Use transfer example').press('Enter'),
  ])
  expect(request.resourceType()).toBe('fetch')
  expect(await request.headerValue('cookie')).toBeNull()
  const capture = button(page, 'Capture five frames')
  await expect(capture).toBeEnabled()
  await expect(page.getByLabel('Local clip')).toHaveJSProperty('currentTime', 1.95)
  await capture.click()
  await expect(side(page)).toHaveValue('right')
  await confirm(page).click()
  const exampleCode = await checkCode(page)
  await button(page, 'Clear files').click()
  await expect(button(page, 'Open video')).toBeEnabled()
  expect(traffic.media).toEqual([example])
  const initial = await storage(page)
  traffic.private = true
  const open = async (buffer: Buffer) => {
    const picker = page.waitForEvent('filechooser')
    await button(page, 'Open video').press('Enter')
    await (await picker).setFiles({ name: marker + '.mp4', mimeType: 'video/mp4', buffer })
  }
  await open(Buffer.from('#EXTM3U\n#EXTINF:5,\nhttps://example.invalid/private-action-fixture.ts'))
  await expect(page.getByRole('alert')).toContainText('could not be decoded')
  await expect(page.getByLabel('Local clip')).not.toHaveAttribute('src')
  await expect(capture).toHaveCount(0)
  await button(page, 'Change file').click()
  await open(readFileSync('demo/transfer/route-AB.mp4'))
  const local = page.getByLabel('Local clip')
  await expect(local).toHaveAttribute('src', /^blob:/)
  await expect(local).toHaveJSProperty('disableRemotePlayback', true)
  await expect(capture).toBeEnabled()
  await local.evaluate((v: HTMLVideoElement) => {
    v.currentTime = 0
  })
  await expect(page.getByText(/farther from the start/)).toBeVisible()
  await expect(capture).toBeDisabled()
  await local.evaluate((v: HTMLVideoElement) => {
    v.currentTime = 1.95
  })
  await expect(capture).toBeEnabled()
  await capture.click()
  await expect(side(page)).toHaveValue('')
  await expect(confirm(page)).toBeDisabled()
  await side(page).selectOption('right')
  await confirm(page).click()
  const localCode = await checkCode(page)
  expect(localCode).not.toBe(exampleCode)
  await reply(page).fill(JSON.stringify({ check: exampleCode, choice: 'unknown' }))
  await button(page, 'Check and import reply').click()
  await expect(page.getByRole('alert')).toContainText('different selection')
  await reply(page).fill(JSON.stringify({ check: localCode, choice: 'unknown' }))
  await button(page, 'Check and import reply').click()
  await expect(page.locator('.lab-result')).toContainText('Insufficient evidence')
  await expect(page.locator('body')).not.toContainText(marker)
  await expect(page).toHaveURL(clip)
  await button(page, 'Clear files').click()
  await page.getByRole('dialog').getByRole('button', { name: 'Discard' }).click()
  await expect(button(page, 'Open video')).toBeVisible()
  await expect(page.locator('video, img[src^="blob:"]')).toHaveCount(0)
  expect(await storage(page)).toEqual(initial)
  expect(traffic.downloads).toEqual([])
})

test('Back and Forward protect imported answers and independent drafts without persisting local pictures', async ({
  page,
  traffic,
}) => {
  await page.setViewportSize({ width: 375, height: 780 })
  await page.goto('/#/actions?study=motion')
  await tab(page, 'Try a clip').click()
  await tab(page, 'Look & reach').click()
  await expect(page.locator('.act-photo img')).toHaveJSProperty('naturalWidth', 1280)
  await page.goBack()
  await expect(button(page, 'Open video')).toBeEnabled()
  const initial = await storage(page)
  traffic.private = true
  const pictures = ['00250', '02750', '05250', '07750', '10250'].map((id) => ({
    name: marker + id + '.jpg',
    mimeType: 'image/jpeg',
    buffer: readFileSync('demo/stills/demo-' + id + '.jpg'),
  }))
  const picker = page.getByLabel('Select five pictures')
  await picker.setInputFiles([
    { ...pictures[0], buffer: Buffer.from('not a JPEG') },
    ...pictures.slice(1),
  ])
  await expect(page.getByRole('alert')).toContainText('content does not match')
  await picker.setInputFiles(pictures)
  await expect(page.getByRole('img', { name: 'Selected frame 3 of five' })).toHaveAttribute(
    'src',
    /^blob:/,
  )
  await side(page).selectOption('top')
  await confirm(page).press('Enter')
  const check = await checkCode(page)
  const accept = button(page, 'Check and import reply')
  await reply(page).fill(`{"check":"${check}","choice":"shelf","choice":"other"}`)
  await accept.press('Enter')
  await expect(page.getByRole('alert')).toContainText('exactly once')
  await expect(button(page, 'Save results JSON')).toBeDisabled()
  await reply(page).fill(JSON.stringify({ check, choice: 'shelf' }))
  await accept.press('Enter')
  await expect(page.locator('.lab-result')).toContainText('Looking at shelf')
  const discard = page.getByRole('dialog', { name: 'Discard unsaved replies?' })
  await page.goBack()
  await expect(discard).toBeVisible()
  await expect(page).toHaveURL(clip)
  await page.keyboard.press('Escape')
  await expect(discard).toHaveCount(0)
  await expect(page.locator('.lab-result')).toContainText('Looking at shelf')
  await button(page, '1 still').press('Enter')
  const draft = '{"choice":"draft-only'
  await reply(page).fill(draft)
  await noOverflow(page)
  expect(traffic.downloads).toEqual([])
  const [file] = await Promise.all([
    page.waitForEvent('download'),
    button(page, 'Save results JSON').press('Enter'),
  ])
  const saved = JSON.parse(Buffer.concat(await (await file.createReadStream()).toArray()).toString())
  expect(saved).toEqual({
    schema: 'sightline-visible-action/1',
    origin: 'unverified import',
    source: 'pictures',
    side: 'top',
    width: expect.any(Number),
    height: expect.any(Number),
    times_seconds: null,
    readings: [{ mode: 'forward', positions: [1, 2, 3, 4, 5], choice: 'shelf', check }],
  })
  expect(traffic.downloads).toEqual(['Sightline-visible-action.json'])
  await reply(page).focus()
  await page.goForward()
  await expect(discard).toBeVisible()
  await expect(discard).toContainText('Unfinished text is missing from the results file')
  await expect(page).toHaveURL(clip)
  await discard.getByRole('button', { name: 'Cancel' }).press('Enter')
  await expect(reply(page)).toHaveValue(draft)
  await expect(reply(page)).toBeFocused()
  await button(page, 'Edit setup').click()
  await expect(discard).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(reply(page)).toHaveValue(draft)
  expect(await storage(page)).toEqual(initial)
  await page.goBack()
  await discard.getByRole('button', { name: 'Discard' }).press('Enter')
  await expect(tab(page, 'Movement')).toHaveAttribute('aria-current', 'page')
  await page.goForward()
  await expect(button(page, 'Open video')).toBeVisible()
  await expect(reply(page)).toHaveCount(0)
  await expect(page.locator('img[src^="blob:"]')).toHaveCount(0)
  expect(await storage(page)).toEqual(initial)
})

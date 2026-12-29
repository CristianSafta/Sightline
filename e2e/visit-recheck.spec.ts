import { expect, test, type Locator, type Page } from '@playwright/test'
import { strFromU8, unzipSync } from 'fflate'
import { readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

const offline = process.env.SIGHTLINE_TEST_HTML
const base = (offline ? pathToFileURL(resolve(offline)).href : '/') + '#/shopper?view=try'
const sample = base + '&clip=A-reachB'
const button = (p: Page, name: string) => p.getByRole('button', { name, exact: true })
const compare = (p: Page) => button(p, 'Compare with counted look')
const reopen = (p: Page) => button(p, 'Recheck first look').click()
const original = (p: Page) => p.getByLabel('Original visit file')
const upload = (id = 'A-reachB', name = 'private-shelf.mp4') => ({
  name,
  mimeType: 'video/mp4',
  buffer: readFileSync('demo/customer/visit-' + id + '.mp4'),
})
const issues = new WeakMap<Page, string[]>()
test.beforeEach(async ({ page, baseURL }) => {
  test.setTimeout(120000)
  if (offline) await page.context().setOffline(true)
  const errors: string[] = []
  issues.set(page, errors)
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('request', (r) => {
    if (!/^https?:/.test(r.url())) return
    const url = new URL(r.url())
    if (offline || !baseURL || url.origin !== new URL(baseURL).origin) errors.push('External request')
    if (r.method() !== 'GET' && !url.pathname.startsWith('/api/customer-reports'))
      errors.push('Unexpected write')
    if (/private-shelf|\.mp4|digest|seconds|png|check|receipt|pins|"seen"/i.test(r.postData() ?? ''))
      errors.push('Private fields in saved report')
  })
})
test.afterEach(({ page }) => expect(issues.get(page)).toEqual([]))

async function rgb(locator: Locator) {
  return locator.evaluate(async (image: HTMLImageElement) => {
    await image.decode()
    const canvas = document.createElement('canvas')
    canvas.width = image.naturalWidth
    canvas.height = image.naturalHeight
    const ctx = canvas.getContext('2d')!
    ctx.drawImage(image, 0, 0)
    const rgba = ctx.getImageData(0, 0, canvas.width, canvas.height).data
    return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', rgba)))
  })
}
async function download(p: Page, name = 'Counts JSON') {
  const done = p.waitForEvent('download')
  await button(p, name).click()
  return readFileSync(await (await done).path())
}
async function packet(p: Page, choice: string, part: 'Look' | 'Hand' = 'Look') {
  const zip = unzipSync(await download(p, part + ' ZIP'))
  const files = part === 'Look' ? ['1.png'] : ['1.png', '2.png', '3.png', '4.png']
  expect(Object.keys(zip).sort()).toEqual([...files, 'read.txt'])
  const text = strFromU8(zip['read.txt'])
  expect(text).not.toMatch(/private-shelf|A-reachB|\.mp4|https?:/)
  const check = text.match(/"check" to "([a-f0-9]{20})"/)?.[1]
  expect(check).toBeTruthy()
  return {
    reply: JSON.stringify({ choice, check }),
    text,
    image: zip['1.png'],
    frames: files.map((k) => createHash('sha256').update(zip[k]).digest('hex')),
  }
}
async function review(p: Page, local = false) {
  if (local) {
    await p.getByLabel('Local visit file').setInputFiles(upload())
    const pins = p.locator('.vw-marking')
    await pins.press('Enter')
    await pins.press('ArrowRight')
  }
  await expect(button(p, 'Review five pictures')).toBeEnabled({ timeout: 30000 })
  if (local) await button(p, 'Later sample').click()
  await button(p, 'Review five pictures').click()
  const first = await rgb(p.getByAltText('Review image 1'))
  for (let i = 0; i < 4; i++) await button(p, 'Next picture').click()
  await expect(p.locator('.vw-green')).toContainText('All five viewed')
  return first
}
async function count(p: Page) {
  await p.getByRole('group', { name: 'First apparent look' }).getByText('Upper row').click()
  await p.getByRole('group', { name: 'Later reach' }).getByText('Lower row').click()
  await button(p, 'Held out').click()
  await button(p, 'Out in picture 3').click()
  await button(p, 'Count this visit').click()
  await expect(p.locator('.vw-counts')).toBeVisible()
}
async function checkOpening(p: Page, first: number[]) {
  await expect(button(p, 'Enlarge opening')).toBeEnabled({ timeout: 30000 })
  expect(await rgb(p.getByAltText('Opening picture for recheck'))).toEqual(first)
  await expect(p.locator('.vw-main img')).toHaveCount(1)
  await expect(p.locator('.vw-counts, .vw-frames, .vw-recheck-pair')).toHaveCount(0)
  await expect(p.locator('.vw-main')).not.toContainText(/later reach|held out|out and back/i)
  await expect(p.locator('.vw-main [aria-pressed=true]')).toHaveCount(0)
  await expect(compare(p)).toBeDisabled()
}

test('one opening at a time, explicit acceptance, unchanged downloads on cancellation', async ({
  page,
}) => {
  await page.goto(sample)
  const first = await review(page)
  await count(page)
  const before = await download(page)
  await page.setViewportSize({ width: 320, height: 720 })
  await reopen(page)
  await checkOpening(page, first)
  await button(page, 'Enlarge opening').press('Enter')
  expect(await rgb(page.getByAltText('Enlarged opening'))).toEqual(first)
  await button(page, 'Zoom in on opening').press('Enter')
  const detail = button(page, 'Fit opening picture')
  await expect.poll(() => detail.evaluate((el) => el.scrollLeft)).toBeGreaterThan(330)
  await expect.poll(() => page.evaluate(() => document.body.scrollWidth)).toBe(320)
  await detail.click()
  await expect(button(page, 'Zoom in on opening')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(button(page, 'Enlarge opening')).toBeFocused()
  await button(page, 'Lower row').press('Space')
  await compare(page).press('Enter')
  await expect(page.locator('.vw-recheck-pair b')).toHaveText(['Upper row', 'Lower row'])
  await expect(page.getByRole('heading', { name: 'The two looks differ' })).toBeFocused()
  await expect(page.locator('.vw-main [aria-pressed]')).toHaveCount(0)
  await expect.poll(() => page.evaluate(() => document.body.scrollWidth)).toBe(320)
  await button(page, 'Keep counted look').click()
  expect(await download(page)).toEqual(before)
  await reopen(page)
  await checkOpening(page, first)
  await button(page, 'Lower row').click()
  await compare(page).click()
  await button(page, 'Replace first look').click()
  await expect(page.locator('.vw-counts')).toContainText('0 crossed rows')
  await expect(page.locator('.vw-main')).toContainText('First look updated')
  await page.getByRole('link', { name: 'Astra readings', exact: true }).click()
  await expect(page.getByRole('dialog')).toContainText('Leave this report')
  await button(page, 'Cancel').click()
  const updated = await download(page)
  await expect(page.locator('.vw-main')).not.toContainText('First look updated')
  expect(JSON.parse(updated.toString())).toEqual({
    ...JSON.parse(before.toString()),
    counts: [{ look: 'B', reach: 'B', item: 'H', n: 1 }],
  })
  await reopen(page)
  await button(page, 'Lower row').click()
  await compare(page).click()
  await expect(page.locator('.vw-recheck-pair b')).toHaveText(['Lower row', 'Lower row'])
  await expect(button(page, 'Replace first look')).toHaveCount(0)
  await button(page, 'Back to counts').click()
  expect(await download(page)).toEqual(updated)
  await button(page, 'Start new report').click()
  await expect(button(page, 'Choose local clip')).toBeVisible()
  await expect(button(page, 'Recheck first look')).toHaveCount(0)
})

test('rechecking one of two examples splits their shared cell, keeps the duplicate guard', async ({
  page,
}) => {
  await page.goto(sample)
  const first = await review(page)
  await count(page)
  await button(page, 'Add another visit').click()
  await page.getByLabel('Example visit').selectOption('B-approachA')
  await button(page, 'Open example clip').click()
  expect(await review(page)).not.toEqual(first)
  await count(page)
  await button(page, 'Recheck first look').click()
  await expect(page.getByLabel('Counted example').locator('option')).toHaveCount(2)
  await page.getByLabel('Counted example').selectOption({ index: 0 })
  await button(page, 'Open counted example').click()
  await checkOpening(page, first)
  await button(page, 'Unclear').click()
  await compare(page).click()
  await button(page, 'Replace first look').click()
  await button(page, 'Add another visit').click()
  await page.getByLabel('Example visit').selectOption('A-reachB')
  await button(page, 'Open example clip').click()
  await expect(page.locator('.vw-main')).toContainText('already been counted', { timeout: 30000 })
  await button(page, 'Back to counts').click()
  expect(JSON.parse((await download(page)).toString())).toMatchObject({
    total: 2,
    counts: [
      { look: 'A', reach: 'B', item: 'H', n: 1 },
      { look: 'U', reach: 'B', item: 'H', n: 1 },
    ],
  })
})

test('imported openings require a fresh look-only reply and never offer manual replacement', async ({
  page,
}) => {
  await page.goto(sample)
  const first = await review(page)
  await button(page, 'Import replies').click()
  await button(page, 'Load recorded replies').click()
  const stale = await page.getByLabel('Look reply').inputValue()
  await button(page, 'Check both replies').click()
  await button(page, 'Out in picture 3').click()
  await button(page, 'Back in picture 5').click()
  await button(page, 'Count this visit').click()
  const attempt = async (previous: string) => {
    await reopen(page)
    await checkOpening(page, first)
    for (const name of ['Hand ZIP', 'Upper row', 'Mark by hand', 'Load recorded replies'])
      await expect(button(page, name)).toHaveCount(0)
    const reply = page.getByLabel('New look reply')
    await reply.fill(previous)
    await compare(page).click()
    await expect(page.getByRole('alert')).toContainText('different selection')
    await expect(page.locator('.vw-recheck-pair')).toHaveCount(0)
    await expect(button(page, 'Look ZIP')).toBeDisabled()
    await page.getByRole('checkbox', { name: /permission to export/ }).check()
    const fresh = await packet(page, 'U')
    expect(fresh.text).not.toContain(JSON.parse(previous).check)
    return fresh.reply
  }
  const old = await attempt(stale)
  await button(page, 'Cancel recheck').click()
  const fresh = await attempt(old)
  const reply = page.getByLabel('New look reply')
  await reply.fill(fresh.replace('{', '{"choice":"B",'))
  await compare(page).click()
  await expect(page.getByRole('alert')).toContainText('exactly once')
  await reply.fill(fresh)
  await compare(page).click()
  await expect(page.locator('.vw-recheck-pair b')).toHaveText(['Upper row', 'Unclear'])
  await button(page, 'Replace first look').click()
  expect(JSON.parse((await download(page)).toString())).toMatchObject({
    reader: 'import',
    total: 1,
    counts: [{ look: 'U', reach: 'B', item: 'R', n: 1 }],
  })
})

test('local rechecks match file bytes, both picture sets and the original marks and times', async ({
  page,
}) => {
  await page.goto(base)
  const first = await review(page, true)
  await count(page)
  const before = await download(page)
  await reopen(page)
  await original(page).setInputFiles(upload('B-reachA'))
  await expect(page.getByRole('alert')).toContainText('does not match a counted visit')
  await expect(button(page, 'Enlarge opening')).toHaveCount(0)

  // Cancel in the middle of the file check. A late result must not reopen the visit.
  await page.evaluate(() => {
    const read = File.prototype.arrayBuffer
    File.prototype.arrayBuffer = async function () {
      File.prototype.arrayBuffer = read
      document.body.dataset.reading = 'yes'
      await new Promise<void>((done) =>
        document.addEventListener('resume-file', () => done(), { once: true }),
      )
      return read.call(this)
    }
  })
  await original(page).setInputFiles(upload())
  await expect(page.locator('body')).toHaveAttribute('data-reading', 'yes')
  await button(page, 'Cancel recheck').click()
  await page.evaluate(() => document.dispatchEvent(new Event('resume-file')))
  expect(await download(page)).toEqual(before)

  // A change solely in a later picture must fail closed before displaying the opening.
  await reopen(page)
  await page.evaluate(() => {
    let n = 0
    const encode = HTMLCanvasElement.prototype.toBlob
    HTMLCanvasElement.prototype.toBlob = function (cb, type, quality) {
      if (++n === 3) {
        HTMLCanvasElement.prototype.toBlob = encode
        const ctx = this.getContext('2d')!
        ctx.fillStyle = '#ff00ff'
        ctx.fillRect(0, 0, 16, 16)
      }
      encode.call(this, cb, type, quality)
    }
  })
  await original(page).setInputFiles(upload())
  await expect(page.getByRole('alert')).toContainText('no longer match')
  await expect(button(page, 'Enlarge opening')).toHaveCount(0)
  await original(page).setInputFiles(upload('A-reachB', 'renamed.mp4'))
  await checkOpening(page, first)
  await expect(button(page, 'Look ZIP')).toHaveCount(0)
  await expect(page.locator('.vw-main')).not.toContainText(/private-shelf|renamed/)
  await button(page, 'Unclear').click()
  await compare(page).click()
  await expect(page.locator('.vw-recheck-pair b')).toHaveText(['Upper row', 'Unclear'])
  await button(page, 'Keep counted look').click()
  expect(await download(page)).toEqual(before)
})

test('the first save freezes the corrected counts even when the server reply is lost', async ({
  page,
}) => {
  test.skip(!!offline, 'Requires a disposable server')
  await page.goto(base)
  const first = await review(page, true)
  const permission = page.getByRole('checkbox', { name: /permission to export/ })
  await button(page, 'Import replies').click()
  await permission.check()
  const prior = await packet(page, 'A')
  await page.getByLabel('Look reply').fill(prior.reply)
  await page.getByLabel('Hand reply').fill((await packet(page, 'BH', 'Hand')).reply)
  await button(page, 'Check both replies').click()
  await button(page, 'Out in picture 3').click()
  await button(page, 'Count this visit').click()
  await reopen(page)
  await original(page).setInputFiles(upload())
  await checkOpening(page, first)
  await expect(button(page, 'Lower row')).toHaveCount(0)
  await expect(permission).not.toBeChecked()
  await permission.check()
  const fresh = await packet(page, 'B')
  expect(Buffer.from(fresh.image).equals(prior.image)).toBe(true)
  expect(fresh.text).not.toContain(JSON.parse(prior.reply).check)
  await page.getByLabel('New look reply').fill(fresh.reply)
  await compare(page).click()
  await button(page, 'Replace first look').click()
  const corrected = await download(page)
  expect(JSON.parse(corrected.toString())).toMatchObject({
    total: 1,
    counts: [{ look: 'B', reach: 'B', item: 'H', n: 1 }],
  })
  const posts: string[] = []
  let resume!: () => void
  const blocked = new Promise<void>((resolve) => {
    resume = resolve
  })
  await page.route('**/api/customer-reports', async (route) => {
    if (route.request().method() !== 'POST') return route.continue()
    posts.push(route.request().postData()!)
    if (posts.length > 1) return route.continue()
    await route.fetch()
    await blocked
    return route.fulfill({
      status: 503,
      body: '{"detail":"Lost reply"}',
      contentType: 'application/json',
    })
  })
  const locked = async () => {
    await expect(button(page, 'Recheck first look')).toHaveCount(0)
    await expect(button(page, 'Add another visit')).toHaveCount(0)
  }
  await button(page, 'Finish and save counts').click()
  try {
    await expect(button(page, 'Saving counts…')).toBeDisabled()
    await locked()
  } finally {
    resume()
  }
  await expect(page.locator('.vw-main')).toContainText('Lost reply')
  await locked()
  expect(await download(page)).toEqual(corrected)
  await button(page, 'Retry save').click()
  await expect(page.locator('.vw-main')).toContainText('Saved on this computer')
  await locked()
  expect(posts).toHaveLength(2)
  expect(posts[0]).toBe(posts[1])
  expect(JSON.parse(posts[0])).toEqual({
    id: expect.stringMatching(/^[0-9a-f]{32}$/),
    reader: 'import',
    source: 'local',
    counts: [{ look: 'B', reach: 'B', item: 'H', n: 1 }],
  })
  await page.getByRole('link', { name: 'Open library', exact: true }).click()
  await expect(page.locator('.vw-saved-row')).toHaveCount(1)
  await page.reload()
  await page.locator('.vw-saved-row>summary').click()
  await locked()
  expect(await download(page)).toEqual(corrected)
  expect(
    await page.evaluate(async () => ({
      persisted: [...Object.keys(localStorage), ...Object.keys(sessionStorage)],
      databases: await indexedDB.databases(),
    })),
  ).toEqual({ persisted: [], databases: [] })
  await button(page, 'Delete visit report').click()
  await page.getByRole('dialog').getByRole('button', { name: 'Delete report' }).click()
  await expect(page.locator('.vw-saved-row')).toHaveCount(0)
})

const later = (p: Page) => button(p, 'Recheck hand')
const compareHand = (p: Page) => button(p, 'Compare with counted hand')
async function fourLater(p: Page) {
  await expect(p.locator('.vw-read')).toContainText('1 of 4', { timeout: 30000 })
  await expect(p.getByAltText('Review image 1')).toHaveCount(0)
  await expect(p.getByRole('group', { name: 'First apparent look' })).toHaveCount(0)
  await expect(p.locator('.vw-recheck-pair,.vw-counts,.vw-choice-list [aria-pressed=true]')).toHaveCount(
    0,
  )
  await expect(p.locator('.vw-frames b')).toHaveText(['2', '3', '4', '5'])
  await expect(compareHand(p)).toBeDisabled()
  const pictures = []
  for (let i = 2; i <= 5; i++) {
    if (i > 2) await button(p, 'Next picture').click()
    pictures.push(await rgb(p.getByAltText('Review image ' + i)))
  }
  await expect(p.locator('.vw-read')).toContainText('All four viewed')
  return pictures
}

test('hand recheck keeps the opening hidden, requires evidence and changes one observation only', async ({
  page,
}) => {
  await page.goto(sample)
  const first = await review(page)
  const frames: number[][] = []
  for (let i = 2; i <= 5; i++) frames.push(await rgb(page.locator('.vw-frames img').nth(i - 1)))
  await count(page)
  const before = await download(page)
  const attempt = async () => {
    await later(page).click()
    expect(await fourLater(page)).toEqual(frames)
    await button(page, 'Lower row').click()
    await button(page, 'Out and back').click()
    await expect(compareHand(page)).toBeDisabled()
    await button(page, 'Out in picture 3').click()
    await expect(compareHand(page)).toBeDisabled()
    await button(page, 'Back in picture 5').click()
    await compareHand(page).click()
    await expect(page.locator('.vw-recheck-pair b')).toHaveText([
      'Lower row · Held out',
      'Lower row · Out and back',
    ])
    await expect(page.locator('.vw-instructions')).toContainText(
      'first look stays as counted (upper row)',
    )
    await expect(page.locator('.ie-box')).toHaveCount(0)
  }
  await attempt()
  await button(page, 'Keep counted hand').click()
  expect(await download(page)).toEqual(before)
  await page.setViewportSize({ width: 320, height: 740 })
  await attempt()
  await expect.poll(() => page.evaluate(() => document.body.scrollWidth)).toBe(320)
  await button(page, 'Replace hand reading').click()
  await expect(page.locator('.vw-main')).toContainText('Hand reading updated')
  const changed = await download(page)
  expect(JSON.parse(changed.toString())).toMatchObject({
    total: 1,
    counts: [{ look: 'A', reach: 'B', item: 'R', n: 1 }],
  })
  expect(changed.toString()).not.toMatch(
    /digest|picture|png|file|seconds|frame|receipt|support|marks|pixels/i,
  )
  await reopen(page)
  await checkOpening(page, first)
  await button(page, 'Lower row').click()
  await compare(page).click()
  await button(page, 'Replace first look').click()
  expect(JSON.parse((await download(page)).toString())).toMatchObject({
    total: 1,
    counts: [{ look: 'B', reach: 'B', item: 'R', n: 1 }],
  })
  await later(page).click()
  await fourLater(page)
  await button(page, 'Lower row').click()
  await button(page, 'Out and back').click()
  await button(page, 'Out in picture 3').click()
  await button(page, 'Back in picture 5').click()
  await compareHand(page).click()
  await expect(button(page, 'Replace hand reading')).toHaveCount(0)
  await button(page, 'Back to counts').click()
})

test('an imported hand recheck uses exactly four matching later frames and a new reply', async ({
  page,
  request,
}) => {
  await page.goto(base)
  await review(page, true)
  await button(page, 'Import replies').click()
  const consent = page.getByRole('checkbox', { name: /permission to export/ })
  await consent.check()
  const look = await packet(page, 'B')
  const hand = await packet(page, 'AU', 'Hand')
  await page.getByLabel('Look reply').fill(look.reply)
  await page.getByLabel('Hand reply').fill(hand.reply)
  await button(page, 'Check both replies').click()
  await button(page, 'Count this visit').click()
  const attempt = async (stale: string) => {
    await later(page).click()
    await original(page).setInputFiles(upload('B-reachA'))
    await expect(page.getByRole('alert')).toContainText('does not match a counted visit')
    await original(page).setInputFiles(upload('A-reachB', 'same-content.mp4'))
    await expect(consent).toBeDisabled()
    await fourLater(page)
    await expect(consent).not.toBeChecked()
    await expect(page.getByText(/export these four pictures/)).toBeVisible()
    for (const name of ['Look ZIP', 'Upper row', 'Mark by hand', 'Load recorded replies'])
      await expect(button(page, name)).toHaveCount(0)
    const box = page.getByLabel('New hand reply')
    await box.fill(stale)
    await button(page, 'Check hand reply').click()
    await expect(page.getByRole('alert')).toContainText('different selection')
    await expect(compareHand(page)).toBeDisabled()
    await consent.check()
    const fresh = await packet(page, 'BH', 'Hand')
    expect(fresh.text).not.toContain(JSON.parse(stale).check)
    expect(fresh.frames).toEqual(hand.frames)
    expect(fresh.frames).not.toContain(look.frames[0])
    return fresh.reply
  }
  const old = await attempt(hand.reply)
  await button(page, 'Cancel recheck').click()
  const next = await attempt(old)
  const box = page.getByLabel('New hand reply')
  await box.fill(next)
  await button(page, 'Check hand reply').click()
  await expect(compareHand(page)).toBeDisabled()
  await button(page, 'Out in picture 3').click()
  await expect(compareHand(page)).toBeEnabled()
  await box.fill(next.replace('"BH"', '"BR"'))
  await expect(compareHand(page)).toBeDisabled()
  await button(page, 'Check hand reply').click()
  await expect(page.locator('.ie-box [aria-pressed=true]')).toHaveCount(0)
  await button(page, 'Out in picture 3').click()
  await button(page, 'Back in picture 5').click()
  await compareHand(page).click()
  await button(page, 'Replace hand reading').click()
  expect(JSON.parse((await download(page)).toString())).toMatchObject({
    total: 1,
    reader: 'import',
    counts: [{ look: 'B', reach: 'B', item: 'R', n: 1 }],
  })
  if (!offline) {
    // The browser tests share a disposable server. Leave every existing report alone.
    const collection = '/api/customer-reports'
    const before = await (await request.get(collection)).json()
    const saved = page.waitForResponse(
      (r) => new URL(r.url()).pathname === collection && r.request().method() === 'POST',
    )
    await button(page, 'Finish and save counts').click()
    const response = await saved
    const { id } = response.request().postDataJSON()
    expect(id).toMatch(/^[0-9a-f]{32}$/)
    expect(before).not.toContainEqual(expect.objectContaining({ id }))
    const path = collection + '/' + id
    try {
      expect(response.status()).toBe(201)
      await expect(page.locator('.vw-main')).toContainText('Saved on this computer')
      await expect(later(page)).toHaveCount(0)
      expect(await (await request.get(path)).json()).toEqual({
        id,
        created: expect.any(Number),
        source: 'local',
        reader: 'import',
        total: 1,
        counts: [{ look: 'B', reach: 'B', item: 'R', n: 1 }],
      })
    } finally {
      expect((await request.delete(path, { headers: { 'X-Sightline': '1' } })).status()).toBe(204)
    }
    expect(await (await request.get(collection)).json()).toEqual(before)
  }
})

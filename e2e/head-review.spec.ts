import { expect, test, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { unzipSync, strFromU8 } from 'fflate'

const fixture = (digits: string) => ({
  name: 'Private-photo-' + digits + '.jpg',
  mimeType: 'image/jpeg',
  buffer: readFileSync('demo/stills/demo-' + digits + '.jpg'),
})
const originals = ['00250', '02750', '05250', '07750'].map(fixture)
const b = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const accept = (page: Page, n: number) => b(page, 'Confirm shelf and head in photo ' + n)
const review = (page: Page, n: number) => b(page, 'Review heads locally · ' + n)
const estimator = (page: Page) => page.getByRole('combobox', { name: 'Estimator', exact: true })
const suggest = { status: 'suggested', head: [0.09, 0.26, 0.24, 0.54] }

async function setup(page: Page, files: typeof originals, checking: boolean | 'manual' = false) {
  const posts: string[] = []
  const errors: string[] = []
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('request', (req) => {
    if (req.method() === 'POST') {
      posts.push(req.url().split('/').at(-1)!)
      if (checking) {
        const body = req.postDataJSON()
        if ('target' in body || JSON.stringify(body.layout?.names) !== '{}')
          errors.push('Exposed check data')
      }
      if (req.url().endsWith('/predict') && req.postDataJSON().consent !== false)
        errors.push('paid consent')
    }
  })
  await page.route('**/api/catalog', async (route) => {
    const response = await route.fetch()
    await route.fulfill({
      response,
      json: { ...(await response.json()), detector: true, gaze: true, astra: true },
    })
  })
  await page.goto('/#/photos')
  await b(page, 'New photo survey').click()
  await page.getByLabel('Choose photos').setInputFiles(files)
  if (checking) await page.getByLabel('Check this camera').check()
  const start = b(page, checking ? 'Set up check' : 'Set up survey')
  await expect(start).toBeDisabled()
  await page.getByRole('checkbox', { name: /permission to use/ }).check()
  await start.click()
  await page.getByPlaceholder('Zone A1').fill('Private test')
  if (checking) {
    await b(page, 'Enter targets').click()
    await estimator(page).selectOption(checking === 'manual' ? 'manual' : 'gaze')
    for (const [i, target] of ['A1', 'off', 'B1', 'A2'].entries())
      await page.getByLabel('Target for photo ' + (i + 1), { exact: true }).selectOption(target)
    await b(page, 'Lock targets').click()
  } else await b(page, 'Mark shopper').click()
  return { posts, errors }
}

async function fits(page: Page) {
  const wide = await page.evaluate(() =>
    [
      document.documentElement,
      ...document.querySelectorAll(
        'dialog[open],.dialog-body,.dialog-footer,.head-card,.heads-intro,.heads-progress,.head-approve,.pair-panel,.pair-scores',
      ),
    ]
      .filter((x) => x.scrollWidth > x.clientWidth + 1)
      .map((x) => x.className || x.nodeName),
  )
  expect(wide).toEqual([])
}

async function grab(page: Page, name: string) {
  const downloading = page.waitForEvent('download')
  await b(page, name).click()
  return Buffer.concat(await (await (await downloading).createReadStream()).toArray())
}
const gate = () => {
  let resolve!: () => void
  const wait = new Promise<void>((r) => {
    resolve = r
  })
  return { wait, resolve }
}

test('each approved box binds its guide, with corrections, exclusions and no paid option', async ({
  page,
}) => {
  const small = {
    name: 'small.png',
    mimeType: 'image/png',
    buffer: readFileSync('docs/images/suggested.png'),
  }
  const invalid = { ...small, buffer: Buffer.from('unreadable') }
  const [a, c, d] = originals
  const { posts, errors } = await setup(page, [a, c, a, d, small, invalid])
  let n = 0
  await page.route('**/api/photos/suggest-head', (route) =>
    route.fulfill({ json: ++n === 2 ? { status: 'multiple', head: null } : suggest }),
  )
  await estimator(page).selectOption('astra')
  await expect(review(page, 6)).toHaveCount(0)
  await estimator(page).selectOption('manual')
  await review(page, 6).click()
  await expect(page.getByText('Scan complete')).toBeVisible()
  await expect(page.getByText('Several heads')).toBeVisible()
  await expect(page.getByText('Copy of photo 1')).toBeVisible()
  await expect(page.getByText('Different image size')).toBeVisible()
  await expect(page.getByText('Could not open picture')).toBeVisible()
  expect(n).toBe(3)
  await expect(b(page, 'Queue 0 guides')).toBeDisabled()
  await expect(accept(page, 2)).toHaveCount(0)
  await expect(accept(page, 4)).toHaveAttribute('aria-pressed', 'false')
  await accept(page, 1).press('Space')
  await expect(accept(page, 1)).toHaveAttribute('aria-pressed', 'true')
  await b(page, 'Back to photos').click()
  await b(page, 'Keep reviewing').click()
  for (const w of [768, 360, 320]) {
    await page.setViewportSize({ width: w, height: 770 })
    await fits(page)
  }
  await b(page, 'Mark head in photo 2').click()
  const adjust = page.getByRole('dialog', { name: 'Photo 2 · Check head' })
  await expect(adjust.getByText('Shelf corners')).toBeDisabled()
  await expect(b(page, 'Confirm shelf and head')).toBeDisabled()
  await b(page, 'Head box top left').press('ArrowRight')
  await fits(page)
  await b(page, 'Confirm shelf and head').click()
  await expect(accept(page, 2)).toHaveAttribute('aria-pressed', 'true')
  await b(page, 'Adjust head in photo 1').click()
  await b(page, 'Cancel').click()
  await expect(accept(page, 1)).toHaveAttribute('aria-pressed', 'true')
  const chosen: number[][] = []
  await page.route('**/api/photos/guide', (route) => {
    chosen.push(route.request().postDataJSON().layout.head)
    return route.continue()
  })
  await b(page, 'Queue 2 guides').click()
  await expect(page.getByText('2 photos ready for review')).toBeVisible()
  expect(chosen[0]).toEqual(suggest.head)
  expect(chosen[1][0]).toBeGreaterThan(0.1)
  const zip = unzipSync(await grab(page, 'Download guides ZIP'))
  expect(Object.keys(zip).sort()).toEqual([
    'README.txt',
    'p001/guide.png',
    'p001/task.txt',
    'p002/guide.png',
    'p002/task.txt',
  ])
  const replies = ['p002', 'p001'].map((id) => {
    const text = strFromU8(zip[id + '/task.txt'])
    expect(text).not.toMatch(/Private/)
    return JSON.stringify({ check: text.match(/"check" to "([a-f0-9]{16})"/)![1], choice: 'off' })
  })
  await page.getByLabel('Batch replies').fill(replies.join('\n'))
  await b(page, 'Check replies').click()
  await b(page, 'Import 2 answers').click()
  const counts = JSON.parse((await grab(page, 'Counts JSON')).toString())
  expect(counts.selection).toEqual({
    selected: 6,
    pending: 1,
    duplicate: 1,
    different_size: 1,
    unreadable: 1,
  })
  expect(counts.off).toEqual(2)
  expect(posts).toEqual([
    ...Array(3).fill('suggest-head'),
    ...Array(4).fill('guide'),
    'predict',
    'predict',
  ])
  expect(errors).toEqual([])
})

test('pause and resume keep completed estimates, first answers and pending selections', async ({
  page,
}) => {
  const { posts, errors } = await setup(page, originals, true)
  const first = gate(),
    running = gate()
  let n = 0
  await page.route('**/api/photos/suggest-head', async (route) => {
    if (++n === 1) await first.wait
    await route.fulfill({ json: suggest })
  })
  const requested: string[] = []
  await page.route('**/api/photos/predict', async (route) => {
    const body = route.request().postDataJSON()
    expect(Object.keys(body).sort()).toEqual([
      'answer',
      'consent',
      'image',
      'layout',
      'method',
      'permission',
    ])
    expect(body.method).toBe('gaze')
    expect(body.consent).toBe(false)
    requested.push(body.image)
    const i = requested.length
    if (i === 1) await running.wait
    if (i === 3) return route.fulfill({ status: 503, json: { detail: 'Local worker busy.' } })
    return route.fulfill({
      json: {
        method: 'gaze',
        token: 'token-' + i,
        model: 'Gaze-LLE',
        version: 'same',
        zone: i === 1 ? 'unknown' : 'off',
        reason: 'test',
        elapsed_ms: 10,
        cost_usd: null,
      },
    })
  })
  await review(page, 4).click()
  await expect.poll(() => n).toBe(1)
  await b(page, 'Pause scan').click()
  first.resolve()
  await expect(b(page, 'Resume scan')).toBeEnabled()
  expect(n).toBe(1)
  await accept(page, 1).click()
  await b(page, 'Resume scan').click()
  await expect(page.getByText('Scan complete')).toBeVisible()
  for (let i = 2; i <= 4; i++) await accept(page, i).click()
  await expect(page.getByRole('dialog')).not.toContainText('Private test')
  await b(page, 'Run 4 photos locally').click()
  await expect.poll(() => requested.length).toBe(1)
  await b(page, 'Stop after this photo').click()
  running.resolve()
  await expect(b(page, 'Run 3 photos locally')).toBeEnabled()
  await expect(accept(page, 1)).toBeDisabled()
  expect(requested).toHaveLength(1)
  await b(page, 'Run 3 photos locally').click()
  await expect(page.getByRole('alert')).toContainText('Local worker busy.')
  await expect(accept(page, 2)).toBeDisabled()
  await expect(accept(page, 3)).toHaveAttribute('aria-pressed', 'true')
  await b(page, 'Run 2 photos locally').click()
  const check = JSON.parse((await grab(page, 'Check JSON')).toString())
  expect(check.score).toMatchObject({ pending: 0, scorable: 4, correct: 1, wrong: 2, withheld: 1 })
  await b(page, 'Back to photos').click()
  await expect(page.getByText(/First estimate kept/)).toBeVisible()
  await expect(b(page, 'Remove estimate')).toHaveCount(0)
  expect(new Set(requested).size).toBe(4)
  expect(requested[2]).toBe(requested[3])
  expect(posts).toEqual([...Array(4).fill('suggest-head'), ...Array(5).fill('predict')])
  expect(errors).toEqual([])
})

test('pending drafts and hand-drawn boxes survive switching to group review', async ({ page }) => {
  const { posts, errors } = await setup(page, originals)
  await page.route('**/api/photos/suggest-head', (route) => route.fulfill({ json: suggest }))
  await estimator(page).selectOption('manual')
  await page.getByRole('checkbox', { name: /checked this shelf/ }).check()
  await b(page, 'Prepare guide').click()
  await page.getByLabel('Photo answer').fill('draft to keep')
  await expect(review(page, 3)).toHaveCount(0)
  await b(page, 'Next photo').click()
  await b(page, 'Mark shopper').click()
  await b(page, 'Head box top left').press('ArrowRight')
  await review(page, 3).click()
  await expect(page.getByText('Scan complete')).toBeVisible()
  await expect(accept(page, 1)).toHaveCount(0)
  await expect(accept(page, 2)).toContainText('Your box')
  await accept(page, 2).click()
  await page.keyboard.press('Escape')
  await b(page, 'Leave review').click()
  await b(page, 'Previous photo').click()
  await page.getByRole('checkbox', { name: /checked this shelf/ }).check()
  await b(page, 'Prepare guide').click()
  await expect(page.getByLabel('Photo answer')).toHaveValue('draft to keep')
  expect(posts).toEqual(['guide', 'suggest-head', 'suggest-head', 'guide'])
  expect(errors).toEqual([])
})

test('a draft on another photo stays accessible until explicitly discarded', async ({ page }) => {
  const { posts, errors } = await setup(page, originals)
  await estimator(page).selectOption('manual')
  await page.getByRole('checkbox', { name: /checked this shelf/ }).check()
  await b(page, 'Prepare guide').click()
  await page.getByLabel('Photo answer').fill('my draft')
  await b(page, 'Next photo').click()
  await b(page, 'Mark shopper').click()
  await expect(estimator(page)).toBeDisabled()
  await expect(estimator(page)).toHaveValue('manual')
  await b(page, 'View draft').click()
  await expect(page.getByLabel('Draft text')).toHaveValue('my draft')
  await b(page, 'Keep draft').click()
  await expect(estimator(page)).toBeDisabled()
  await b(page, 'View draft').click()
  await b(page, 'Discard this draft').click()
  await expect(estimator(page)).toBeEnabled()
  await estimator(page).selectOption('gaze')
  await expect(review(page, 4)).toBeVisible()
  expect(posts).toEqual(['guide'])
  expect(errors).toEqual([])
})

test('partial counts protect unfinished answers, even when a duplicate has been counted', async ({
  page,
}) => {
  const [a, c, d] = originals
  const { posts, errors } = await setup(page, [a, c, a, d])
  await page.route('**/api/photos/suggest-head', (r) => r.fulfill({ json: suggest }))
  await estimator(page).selectOption('manual')
  const prepare = async () => {
    await page.getByRole('checkbox', { name: /checked this shelf/ }).check()
    await b(page, 'Prepare guide').click()
    const text = await page.getByLabel('Photo prompt').inputValue()
    return JSON.stringify({ check: text.match(/"check" to "([a-f0-9]{16})"/)![1], choice: 'off' })
  }
  const edit = page.getByLabel('Photo answer')
  await prepare()
  await edit.fill('draft not in export')
  await b(page, 'Next photo').click()
  await b(page, 'Mark shopper').click()
  const second = await prepare()
  await edit.fill(second)
  await b(page, 'Next photo').click()
  await b(page, 'Mark shopper').click()
  await review(page, 2).click()
  await accept(page, 3).click()
  await b(page, 'Queue 1 guide').click()
  const zip = unzipSync(await grab(page, 'Download guides ZIP'))
  const check = strFromU8(zip['p003/task.txt']).match(/"check" to "([a-f0-9]{16})"/)![1]
  await page.getByLabel('Batch replies').fill(JSON.stringify({ check, choice: 'A1.head' }))
  await b(page, 'Check replies').click()
  await b(page, 'Import 1 answer').click()
  const title = page.getByLabel('Survey name')
  await title.fill('Partial review')
  const save = b(page, 'Save survey')
  await expect(save).toBeDisabled()
  await expect(page.getByText(/2 photos have manual answer drafts/)).toBeVisible()
  const raw = (await grab(page, 'Counts JSON')).toString()
  expect(JSON.parse(raw)).toMatchObject({ photos: 1, selection: { duplicate: 1, pending: 2 } })
  expect(raw).not.toMatch(/draft|check|Private-photo|token/)
  await page.setViewportSize({ width: 320, height: 650 })
  await b(page, 'View draft').click()
  const text = page.getByLabel('Draft text')
  await expect(text).toHaveValue('draft not in export')
  await expect(page.getByText(/Another copy is already/)).toBeVisible()
  await fits(page)
  await page.getByLabel('Draft for').selectOption('1')
  await expect(text).toHaveValue(second)
  await b(page, 'Go to photo 2').click()
  expect(await prepare()).toEqual(second)
  await expect(edit).toHaveValue(second)
  await b(page, 'Import answer').click()
  await b(page, 'Previous photo').click()
  await b(page, 'View draft').click()
  await expect(text).toHaveValue('draft not in export')
  await b(page, 'Keep draft').click()
  await b(page, 'Review counts').click()
  await expect(title).toHaveValue('Partial review')
  await expect(save).toBeDisabled()
  await b(page, 'View draft').click()
  await b(page, 'Discard this draft').click()
  await expect(save).toBeEnabled()
  expect(posts.filter((x) => x === 'predict')).toHaveLength(2)
  expect(posts).not.toContain('reports')
  expect(errors).toEqual([])
})

test('a deferred correction survives queueing a different photo and rescanning', async ({ page }) => {
  const { posts, errors } = await setup(page, originals)
  await page.route('**/api/photos/suggest-head', (r) => r.fulfill({ json: suggest }))
  await estimator(page).selectOption('manual')
  await review(page, 4).click()
  await expect(page.getByText('Scan complete')).toBeVisible()
  await b(page, 'Adjust head in photo 2').click()
  const box = b(page, 'Head box top left')
  await box.press('Shift+ArrowRight')
  const edited = await box.getAttribute('style')
  expect(edited).toBeTruthy()
  await b(page, 'Confirm shelf and head').click()
  await accept(page, 2).click()
  await accept(page, 1).click()
  await b(page, 'Queue 1 guide').click()
  await expect(page.getByText('1 photo ready for review')).toBeVisible()
  await b(page, 'Back to photos').click()
  await b(page, 'Next photo').click()
  await expect(box).toHaveAttribute('style', edited!)
  await review(page, 3).click()
  await expect(page.getByText('Scan complete')).toBeVisible()
  await expect(accept(page, 2)).toContainText('Your box')
  await expect(accept(page, 2)).toHaveAttribute('aria-pressed', 'false')
  expect(posts.filter((x) => x === 'suggest-head')).toHaveLength(6)
  expect(errors).toEqual([])
})

test('a rejected picture can be drawn manually and a service outage pauses for retry', async ({
  page,
}) => {
  const { errors } = await setup(page, originals)
  let seen = 0
  const order: string[] = []
  await page.route('**/api/photos/suggest-head', (r) => {
    order.push(r.request().postDataJSON().image)
    if (++seen === 2)
      return r.fulfill({
        status: 422,
        json: { detail: 'The local detector could not read this photo. Draw the box by hand.' },
      })
    if (seen === 3) return r.fulfill({ status: 503, json: { detail: 'Local worker busy.' } })
    return r.fulfill({ json: suggest })
  })
  await review(page, 4).click()
  await expect(page.getByRole('alert')).toContainText('Local worker busy.')
  await expect(b(page, 'Mark head in photo 2')).toBeVisible()
  await expect(accept(page, 2)).toHaveCount(0)
  await accept(page, 1).click()
  await b(page, 'Resume scan').click()
  await expect(page.getByText('Scan complete')).toBeVisible()
  await expect(accept(page, 1)).toHaveAttribute('aria-pressed', 'true')
  await expect(accept(page, 4)).toBeVisible()
  await b(page, 'Mark head in photo 2').click()
  await b(page, 'Head box top left').press('ArrowRight')
  await b(page, 'Confirm shelf and head').click()
  await expect(accept(page, 2)).toHaveAttribute('aria-pressed', 'true')
  await accept(page, 2).click()
  await expect(accept(page, 2)).toContainText('Your box')
  expect(order).toHaveLength(5)
  expect(new Set(order).size).toBe(4)
  expect(order[2]).toEqual(order[3])
  expect(errors).toEqual([])
})

test('a partial group reopens the counted image for pose and saves aggregate data only', async ({
  page,
  request,
}) => {
  const { errors, posts } = await setup(page, originals.slice(0, 2))
  await page.route('**/api/photos/suggest-head', (route) => route.fulfill({ json: suggest }))
  let normalized = ''
  await page.route('**/api/photos/guide', (route) => {
    normalized = route.request().postDataJSON().image
    return route.continue()
  })
  await estimator(page).selectOption('manual')
  await review(page, 2).click()
  await accept(page, 2).click()
  await b(page, 'Queue 1 guide').click()
  const zip = unzipSync(await grab(page, 'Download guides ZIP'))
  expect(Object.keys(zip).sort()).toEqual(['README.txt', 'p002/guide.png', 'p002/task.txt'])
  const check = strFromU8(zip['p002/task.txt']).match(/"check" to "([a-f0-9]{16})"/)![1]
  await page.getByLabel('Batch replies').fill(JSON.stringify({ check, choice: 'A1.head' }))
  await b(page, 'Check replies').click()
  await b(page, 'Import 1 answer').click()
  const spatial = page.getByRole('dialog', { name: '3D shelf' })
  const reveal = b(page, 'View counts in 3D')
  await reveal.click()
  const picture = spatial.getByAltText('Survey photo and marked shelf')
  await expect(picture).toBeVisible()
  expect(
    await picture.evaluate(
      (img, bytes) => img.getAttribute('src') === 'data:image/jpeg;base64,' + bytes,
      normalized,
    ),
  ).toBe(true)
  await expect(b(page, 'Shelf GLB')).toBeDisabled()
  await spatial.getByLabel('Width (m)').fill('1.44')
  await spatial.getByLabel('Height (m)').fill('0.76')
  await expect(spatial).toContainText('From marks · No pose')
  await expect(spatial.locator('.sp-texture canvas')).toHaveCount(1)
  await b(page, 'Hide map').click()
  await expect(spatial.locator('.sp-texture canvas')).toHaveCount(0)
  await b(page, 'Show map').click()
  await expect(b(page, 'Camera JSON')).toHaveCount(0)
  await expect(spatial).toContainText('1 of 1 photo · 100.0%')
  let requests = 0
  await page.route('**/api/pose.wasm', (r) => (++requests <= 2 ? r.abort('failed') : r.continue()))
  const lens = spatial.getByRole('checkbox')
  await lens.check()
  await spatial.getByLabel('Focal x (px)').fill('1653.33')
  await spatial.getByLabel('Focal y (px)').fill('1653.33')
  await expect(spatial).toContainText('Camera pose is unavailable')
  await lens.uncheck()
  await lens.check()
  await expect.poll(() => requests).toBe(2)
  await b(page, 'Retry camera solver').click()
  await expect(spatial).toContainText('Reprojection RMS')
  await expect(spatial).not.toContainText('Camera pose is unavailable')
  expect(requests).toBe(3)
  const viewport = page.viewportSize()!
  for (const [width, height] of [
    [568, 320],
    [667, 375],
    [736, 414],
    [786, 320],
    [844, 390],
  ]) {
    await page.setViewportSize({ width, height })
    expect(
      await spatial.evaluate((d) => {
        const img = d.querySelector('.sp-image img')!
        img.scrollIntoView({ block: 'center', behavior: 'instant' })
        const top = Math.max(
          d.getBoundingClientRect().top,
          d.querySelector('.dialog-head')!.getBoundingClientRect().bottom,
        )
        const bottom = Math.min(
          d.getBoundingClientRect().bottom,
          d.querySelector('.dialog-footer')!.getBoundingClientRect().top,
        )
        const marks = Array.from(d.querySelectorAll('.sp-image circle'), (c) =>
          c.getBoundingClientRect(),
        )
        return marks.length === 8 && marks.every((c) => c.top >= top && c.bottom <= bottom)
      }),
      width + ' x ' + height,
    ).toBe(true)
  }
  await page.setViewportSize(viewport)
  const camera = JSON.parse((await grab(page, 'Camera JSON')).toString())
  expect(camera).toMatchObject({
    schema: 'sightline-camera/2',
    synthetic: null,
    frame: { width_px: 1280, height_px: 720 },
  })
  expect(JSON.stringify(camera)).not.toMatch(/Private|A1|token|photo-|guide|jpeg/i)
  const glb = await grab(page, 'Shelf GLB')
  const model = JSON.parse(glb.toString('utf8', 20, 20 + glb.readUInt32LE(12)))
  expect(model.scenes[0].extras).toMatchObject({
    schema: 'sightline-photo-shelf/1',
    selected: 2,
    skipped: 1,
    photos: 1,
    on_shelf: 1,
    off: 0,
    unknown: 0,
    method: 'Manual import (unverified)',
    synthetic: null,
  })
  expect(model.nodes[0].extras).toMatchObject({
    id: 'A1',
    name: 'Private test',
    count: 1,
    share_of_photos: 1,
  })
  expect(JSON.stringify(model)).not.toMatch(
    /Private-photo|camera_to_shelf|duration_ms|jpeg|check|token|[.]jpg/,
  )
  await page.keyboard.press('Escape')
  await expect(reveal).toBeFocused()
  await page.getByLabel('Survey name').fill('Group review · spatial')
  const pending = page.waitForResponse(
    (r) => r.url().endsWith('/api/photos/reports') && r.request().method() === 'POST',
  )
  await b(page, 'Save survey').click()
  const saved = await (await pending).json()
  try {
    expect(saved.report.photos).toBe(1)
    await expect(page.getByText(/^Saved to Library/)).toBeVisible()
    await reveal.click()
    await expect(spatial).toContainText('No attached photo')
    await expect(spatial.locator('img')).toHaveCount(0)
    await expect(spatial.getByLabel('Width (m)')).toHaveValue('')
    await expect(b(page, 'Camera JSON')).toHaveCount(0)
    expect(posts).toEqual(['suggest-head', 'suggest-head', 'guide', 'guide', 'predict', 'reports'])
    expect(errors).toEqual([])
  } finally {
    await request.delete('/api/photos/reports/' + saved.id, { headers: { 'X-Sightline': '1' } })
  }
})

test('full 100-photo review requires individual approvals and retains every unknown', async ({
  page,
}) => {
  test.setTimeout(150000)
  await page.setViewportSize({ width: 1280, height: 720 })
  const data = await page.evaluate(() => {
    const canvas = document.createElement('canvas')
    canvas.width = 320
    canvas.height = 180
    const ctx = canvas.getContext('2d')!
    return Array.from({ length: 100 }, (_, i) => {
      ctx.fillStyle = '#f9fbfd'
      ctx.fillRect(0, 0, 320, 180)
      ctx.fillStyle = '#072238'
      ctx.fillRect(28, 46, 45, 50)
      ctx.fillStyle = '#02647b'
      ctx.fillRect(128 + 16 * (i % 10), 28 + 12 * Math.floor(i / 10), 13, 10)
      return canvas.toDataURL('image/png').split(',')[1]
    })
  })
  const files = data.map((pixels, index) => ({
    name: 'operator-' + (index + 1) + '.png',
    mimeType: 'image/png',
    buffer: Buffer.from(pixels, 'base64'),
  }))
  const { posts, errors } = await setup(page, files)
  const known = new Set<string>()
  await page.route('**/api/photos/suggest-head', (route) => {
    const body = route.request().postDataJSON()
    known.add(body.image)
    return route.fulfill({ json: suggest })
  })
  let i = 0
  await page.route('**/api/photos/predict', (route) => {
    const body = route.request().postDataJSON()
    expect(known.delete(body.image)).toBe(true)
    expect(body.method).toEqual('gaze')
    expect(body.layout.head).toEqual(suggest.head)
    i++
    return route.fulfill({
      json: {
        method: 'gaze',
        model: 'Gaze-LLE',
        version: 'v1',
        token: 'test-' + i,
        zone: i % 10 === 0 ? 'unknown' : i % 5 === 0 ? 'off' : 'A1',
        reason: 'fixture',
        point: null,
        score: null,
        cost_usd: null,
        elapsed_ms: 1,
      },
    })
  })
  await review(page, 100).click()
  await expect(page.getByText('100 of 100 scanned')).toBeVisible({ timeout: 60000 })
  await expect(b(page, 'Run 0 photos locally')).toBeDisabled()
  await expect(page.locator('.head-approve[aria-pressed="false"]')).toHaveCount(100)
  expect(known.size).toEqual(100)
  for (let n = 1; n <= 100; n++) await accept(page, n).click()
  expect(i).toEqual(0)
  await b(page, 'Run 100 photos locally').click()
  await expect(b(page, 'Counts JSON')).toBeEnabled({ timeout: 60000 })
  const raw = await grab(page, 'Counts JSON')
  const result = JSON.parse(raw.toString())
  expect(result).toMatchObject({
    photos: 100,
    on_shelf: 80,
    off: 10,
    unknown: 10,
    selection: { selected: 100, pending: 0, duplicate: 0, different_size: 0, unreadable: 0 },
  })
  expect(raw.toString()).not.toMatch(/operator-|data:image|test-\d|\.png|"digest"/)
  expect(known.size).toEqual(0)
  expect(posts).toEqual([...Array(100).fill('suggest-head'), ...Array(100).fill('predict')])
  expect(errors).toEqual([])
})

async function pairedBatch(page: Page) {
  const { posts, errors } = await setup(page, originals, 'manual')
  await page.route('**/api/photos/suggest-head', (route) => route.fulfill({ json: suggest }))
  const guides: {
    image: string
    layout: { head: number[]; names: Record<string, string> }
    permission: boolean
  }[] = []
  await page.route('**/api/photos/guide', (route) => {
    guides.push(route.request().postDataJSON())
    return route.continue()
  })
  await review(page, 4).click()
  await expect(page.getByText('Scan complete')).toBeVisible()
  for (const n of [1, 3, 4]) await accept(page, n).click()
  await b(page, 'Adjust head in photo 2').click()
  await b(page, 'Head box top left').press('ArrowRight')
  await b(page, 'Confirm shelf and head').click()
  await b(page, 'Queue 4 guides').click()
  const archive = unzipSync(await grab(page, 'Download guides ZIP'))
  expect(guides).toHaveLength(8)
  expect(guides.slice(0, 4)).toEqual(guides.slice(4))
  expect(guides[1].layout.head[0]).toBeGreaterThan(suggest.head[0])
  const choices = ['unknown.unclear', 'off', 'B2.head', 'A2.head']
  async function send(order: number[]) {
    const entries = order.map((i) => {
      const instructions = strFromU8(archive['p00' + (i + 1) + '/task.txt'])
      return JSON.stringify({
        check: instructions.match(/"check" to "([a-f0-9]{16})"/)![1],
        choice: choices[i],
      })
    })
    await page.getByLabel('Batch replies').fill(entries.join('\n'))
    await b(page, 'Check replies').click()
    await b(page, 'Import ' + order.length + (order.length === 1 ? ' answer' : ' answers')).click()
    await expect(page.getByRole('dialog', { name: 'Camera check results' })).toBeVisible()
  }
  return { posts, errors, guides, send }
}

test('paired check reuses only confirmed marks and keeps imports unchanged across retries', async ({
  page,
}) => {
  const { posts, errors, guides, send } = await pairedBatch(page)
  const calls: number[] = []
  const inFlight = gate(),
    finish = gate()
  const local = ['A1', 'A1', 'B2', 'unknown']
  await page.route('**/api/photos/predict', async (route) => {
    const body = route.request().postDataJSON()
    if (body.method === 'manual') return route.continue()
    const index = guides.findIndex((g) => g.image === body.image)
    expect(index).toBeGreaterThanOrEqual(0)
    expect(body).toEqual({ ...guides[index], method: 'gaze', consent: false, answer: '' })
    calls.push(index)
    if (calls.length === 1) {
      inFlight.resolve()
      await finish.wait
    }
    if (calls.length === 2)
      return route.fulfill({ status: 503, json: { detail: 'Temporarily unavailable' } })
    return route.fulfill({
      json: {
        method: 'gaze',
        model: 'Gaze-LLE',
        version: calls.length === 3 ? 'Changed' : 'Expected',
        zone: local[index],
        cost_usd: null,
        elapsed_ms: 1,
        reason: 'Private reason',
        point: null,
        score: null,
        token: 'private-token-' + index,
      },
    })
  })
  await send([2, 1, 0])
  const first = await grab(page, 'Check JSON')
  const region = page.getByRole('region', { name: 'Local comparison' })
  const run = (count: number) =>
    b(page, 'Run Gaze-LLE on ' + count + ' imported ' + (count === 1 ? 'photo' : 'photos'))
  expect(calls).toEqual([])
  await run(3).click()
  await inFlight.wait
  await expect(b(page, 'Back to photos')).toBeDisabled()
  await page.keyboard.press('Escape')
  await expect(region).toContainText('Stopping after this photo')
  finish.resolve()
  await expect(run(2)).toBeEnabled()
  const partial = JSON.parse((await grab(page, 'Paired JSON')).toString())
  expect(partial).toMatchObject({
    selected: 4,
    missing_manual: 1,
    missing_local: 2,
    completed: 1,
    joint: [{ target: 'A1', manual: 'unknown', local: 'A1', count: 1 }],
  })
  expect(calls).toEqual([0])
  await run(2).click()
  await expect(region).toContainText('Photo 2')
  await expect(region).toContainText('Retry to continue')
  await run(2).click()
  await expect(region).toContainText('The estimator has changed')
  expect(JSON.parse((await grab(page, 'Paired JSON')).toString())).toEqual(partial)
  await run(2).click()
  await expect(region).toContainText('3 of 4 paired')
  expect(calls).toEqual([0, 1, 1, 1, 2])
  expect((await grab(page, 'Check JSON')).equals(first)).toBe(true)
  await b(page, 'Back to photos').click()
  await b(page, 'Open batch · 1').click()
  await send([3])
  const all = await grab(page, 'Check JSON')
  await run(1).click()
  await expect(region).toContainText('4 of 4 paired')
  const final = await grab(page, 'Paired JSON')
  expect(JSON.parse(final.toString())).toMatchObject({
    selected: 4,
    missing_manual: 0,
    missing_local: 0,
    completed: 4,
    scorable: 4,
    diagnostics: {
      extraConsultations: 3,
      wrongRemoved: 1,
      correctLost: 1,
      sharedWrong: 1,
      sharedWrongShelf: 1,
    },
    policies: {
      local: { correct: 1, wrong: 2, withheld: 1 },
      fill: { correct: 2, wrong: 2, withheld: 0, consulted: 1 },
      check: { correct: 1, wrong: 1, withheld: 2, consulted: 4 },
      manual: { correct: 2, wrong: 1, withheld: 1, consulted: 4 },
    },
  })
  expect(final.toString()).not.toMatch(
    /private|token|jpeg|base64|corners|point|head|filename|reason|elapsed|check_id/i,
  )
  await region.getByText('Where did the mistakes occur?').click()
  for (const width of [1024, 568, 390, 320]) {
    await page.setViewportSize({ width, height: 765 })
    await fits(page)
  }
  await region.getByRole('button', { name: /mistake withheld/ }).click()
  await expect(page.getByLabel('Matching photo', { exact: true })).toContainText('Photo 2')
  await b(page, 'Imported').click()
  await expect(page.locator('.photo-trace h3')).toContainText('Outside bay')
  await b(page, 'Back to check').click()
  await b(page, 'Rows').click()
  await expect(
    region.locator('.pair-impact').getByText('shared shelf errors', { exact: false }).locator('b'),
  ).toHaveText('0')
  expect((await grab(page, 'Paired JSON')).equals(final)).toBe(true)
  await region.getByRole('button', { name: /mistake withheld/ }).click()
  await expect(page.getByRole('dialog')).toContainText('Mistakes withheld · row')
  await b(page, 'Back to check').click()
  await expect(b(page, 'Rows')).toHaveAttribute('aria-pressed', 'true')
  expect((await grab(page, 'Check JSON')).equals(all)).toBe(true)
  expect(calls).toEqual([0, 1, 1, 1, 2, 3])
  expect(posts.filter((x) => x === 'suggest-head')).toHaveLength(4)
  expect(posts.filter((x) => x === 'predict')).toHaveLength(10)
  expect(posts).not.toContain('reports')
  expect(errors).toEqual([])
})

test('paired check skips a stale file, cancels a stalled call and resumes remaining photos', async ({
  page,
}) => {
  const { posts, errors, guides, send } = await pairedBatch(page)
  await send([3, 2, 1, 0])
  const before = await grab(page, 'Check JSON')
  const region = page.getByRole('region', { name: 'Local comparison' })
  // Mimic the original file becoming unreadable exactly once after import.
  await page.evaluate((second) => {
    const read = File.prototype.slice
    File.prototype.slice = function (...args) {
      if (this.name === second) {
        File.prototype.slice = read
        throw new DOMException('File no longer available', 'NotReadableError')
      }
      return read.apply(this, args)
    }
  }, originals[1].name)
  const calls: number[] = []
  const blocked = gate(),
    unblock = gate(),
    released = gate()
  await page.route('**/api/photos/predict', async (route) => {
    const data = route.request().postDataJSON()
    const index = guides.findIndex((g) => g.image === data.image)
    expect(index).toBeGreaterThanOrEqual(0)
    expect(data).toEqual({ ...guides[index], method: 'gaze', answer: '', consent: false })
    calls.push(index)
    const slow = calls.length === 2
    if (slow) {
      blocked.resolve()
      await unblock.wait
    }
    const response = {
      method: 'gaze',
      model: 'Gaze-LLE',
      version: 'Same model',
      zone: slow ? 'B2' : 'off',
      token: 'private result',
      cost_usd: null,
      elapsed_ms: 1,
      reason: 'Private reason',
      point: null,
      score: null,
    }
    try {
      await route.fulfill({ json: response })
    } finally {
      if (slow) released.resolve()
    }
  })
  await b(page, 'Run Gaze-LLE on 4 imported photos').click()
  await blocked.wait
  expect(calls).toEqual([0, 2])
  await b(page, 'Stop after this photo').click()
  await b(page, 'Cancel current photo').click()
  await expect(region).toContainText('Stopped waiting for Photo 3')
  await expect(region).toContainText('Still unpaired · Photo 2')
  await expect(b(page, 'Back to photos')).toBeEnabled()
  const interim = JSON.parse((await grab(page, 'Paired JSON')).toString())
  expect(interim).toMatchObject({ missing_manual: 0, missing_local: 3, completed: 1 })
  await b(page, 'Run Gaze-LLE on 3 imported photos').click()
  await expect(region).toContainText('4 of 4 paired')
  unblock.resolve()
  await released.wait
  await expect(region).not.toContainText('Still unpaired')
  await expect(region).not.toContainText('Stopped waiting')
  const final = JSON.parse((await grab(page, 'Paired JSON')).toString())
  expect(final.completed).toBe(4)
  expect(final.joint.every((row: { local: string }) => row.local === 'off')).toBe(true)
  expect((await grab(page, 'Check JSON')).equals(before)).toBe(true)
  expect(calls).toEqual([0, 2, 1, 2, 3])
  expect(posts.filter((x) => x === 'predict')).toHaveLength(9)
  expect(errors).toEqual([])
})

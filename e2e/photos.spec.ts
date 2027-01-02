import { expect, test, type Page, type Locator } from '@playwright/test'
import type { SavedPhotoReport } from '../ui/photo'
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
async function unobscured(element: Locator) {
  await expect(element).toBeInViewport()
  await expect
    .poll(() =>
      element.evaluate((e) => {
        const bounds = e.getBoundingClientRect()
        const dialog = e.closest('dialog')!
        return (
          bounds.top >= dialog.querySelector('.dialog-head')!.getBoundingClientRect().bottom - 1 &&
          bounds.bottom <= dialog.querySelector('.dialog-footer')!.getBoundingClientRect().top + 1
        )
      }),
    )
    .toBe(true)
}
async function photo(page: Page, id: number, w = 640) {
  const body = await page.evaluate(
    ([n, width]) => {
      const canvas = document.createElement('canvas')
      canvas.width = width
      canvas.height = 360
      const c = canvas.getContext('2d')!
      c.fillStyle = '#708297'
      c.fillRect(0, 0, width, 360)
      c.fillStyle = '#e0c59b'
      c.fillRect(230, 35, 360, 274)
      c.fillStyle = '#1a4f69'
      c.fillRect(70, 80 + n * 9, 80, 66)
      return canvas.toDataURL('image/png').split(',')[1]
    },
    [id, w],
  )
  return {
    name: 'Private_sample_' + id + '.png',
    mimeType: 'image/png',
    buffer: Buffer.from(body, 'base64'),
  }
}
test('local head suggestions are optional, editable and never carry over upload approval', async ({
  page,
}) => {
  const posts: string[] = []
  await page.route('**/api/openai/connection', (route) =>
    route.fulfill({ json: { source: 'session', revision: 9 } }),
  )
  let release!: () => void
  const gate = new Promise<void>((resolve) => {
    release = resolve
  })
  await page.route('**/api/catalog', async (route) => {
    const response = await route.fetch()
    await route.fulfill({
      response,
      json: { ...(await response.json()), detector: true, gaze: true, astra: true },
    })
  })
  await page.route('**/api/photos/suggest-head', async (route) => {
    const body = route.request().postDataJSON()
    expect(Object.keys(body).sort()).toEqual(['image', 'layout', 'permission'])
    expect(body.permission).toBe(true)
    await gate
    const json =
      posts.length === 2
        ? { head: null, status: 'multiple' }
        : { head: [0.08, 0.28, 0.21, 0.6], status: 'suggested' }
    await route.fulfill({ json })
  })
  page.on('request', (r) => {
    if (r.method() === 'POST') posts.push(new URL(r.url()).pathname)
  })
  await page.goto('/#/photos')
  await button(page, 'New photo survey').click()
  await page.getByLabel('Choose photos').setInputFiles([await photo(page, 1), await photo(page, 2)])
  await page.getByRole('checkbox', { name: /permission to use/ }).check()
  await button(page, 'Set up survey').click()
  await button(page, 'Mark shopper').click()
  const method = page.getByRole('combobox', { name: 'Estimator', exact: true })
  await method.selectOption('astra')
  const head = button(page, 'Head box top left')
  const confirm = page.getByRole('checkbox', { name: /checked this shelf/ })
  const pay = page.getByRole('checkbox', { name: /authorize one billed/ })
  const send = button(page, 'Send to Astra')
  const suggest = button(page, 'Suggest head locally')
  const undo = button(page, 'Undo suggestion')
  await head.press('ArrowRight')
  const marked = await head.getAttribute('style')
  expect(marked).toBeTruthy()
  await confirm.check()
  await pay.check()
  await expect(send).toBeEnabled()
  expect(posts).toEqual([])
  await suggest.click()
  await expect(button(page, 'Next photo')).toBeDisabled()
  await expect(send).toBeDisabled()
  await expect(method).toBeDisabled()
  release()
  await expect(page.getByAltText('Inside the suggested head box')).toBeVisible()
  await expect(confirm).not.toBeChecked()
  await expect(pay).not.toBeChecked()
  await expect(pay).toBeDisabled()
  await expect(head).not.toHaveAttribute('style', marked!)
  await confirm.check()
  await pay.check()
  await undo.click()
  await expect(head).toHaveAttribute('style', marked!)
  await expect(pay).not.toBeChecked()
  await expect(confirm).not.toBeChecked()
  await suggest.click()
  await expect(page.getByText(/Several heads detected/)).toBeVisible()
  await expect(head).toHaveAttribute('style', marked!)
  await expect(undo).toHaveCount(0)
  await suggest.click()
  await expect(undo).toBeVisible()
  await head.press('ArrowDown')
  await expect(undo).toHaveCount(0)
  await expect(page.getByText(/Several heads detected/)).toHaveCount(0)
  await expect(send).toBeDisabled()
  await button(page, 'Next photo').click()
  await button(page, 'Mark shopper').click()
  await expect(page.getByAltText('Inside the default head box')).toBeVisible()
  expect(posts).toEqual(Array(3).fill('/api/photos/suggest-head'))
})
test('count stills once per photo and persist only anonymous totals', async ({ page, request }) => {
  let id = ''
  try {
    await page.setViewportSize({ width: 390, height: 730 })
    await page.goto('/#/library')
    await page.getByRole('banner').getByRole('button', { name: 'New analysis' }).click()
    await button(page, 'Photo survey').click()
    const consent = page.getByRole('checkbox', { name: /permission to use/ })
    const field = page.getByLabel('Choose photos')
    const first = await photo(page, 0)
    const second = await photo(page, 1)
    const skew = await photo(page, 2, 660)
    let posts = 0
    page.on('request', (r) => {
      if (r.url().includes('/api/photos/') && r.method() === 'POST') posts++
    })
    await field.setInputFiles([first])
    await consent.check()
    await field.setInputFiles([first, second, first, skew])
    await expect(consent).not.toBeChecked()
    await expect(button(page, 'Set up survey')).toBeDisabled()
    await consent.check()
    await button(page, 'Set up survey').click()
    await page.getByPlaceholder('Zone A1').fill('Corn flakes')
    await page.keyboard.press('Escape')
    await expect(page.getByRole('dialog')).toContainText('Discard this survey?')
    await button(page, 'Keep editing').click()
    await expect(page.getByPlaceholder('Zone A1')).toHaveValue('Corn flakes')
    await button(page, 'Mark shopper').click()
    const method = page.getByRole('combobox', { name: 'Estimator', exact: true })
    await method.selectOption('astra')
    await expect(button(page, 'Send to Astra')).toBeDisabled()
    await method.selectOption('manual')
    expect(posts).toBe(0)
    const check = page.getByRole('checkbox', { name: /checked this shelf/ })
    const read = async () => {
      await check.check()
      await button(page, 'Prepare guide').click()
      await unobscured(page.getByRole('link', { name: 'Download marked photo' }))
      const prompt = await page.getByLabel('Photo prompt').inputValue()
      expect(prompt).not.toMatch(/Corn flakes|Private_sample/)
      const key = prompt.match(/"check" to "([0-9a-f]{16})"/)?.[1]
      expect(key).toHaveLength(16)
      return key
    }
    const firstKey = await read()
    const answer = page.getByLabel('Photo answer')
    await answer.fill(JSON.stringify({ check: firstKey, choice: 'A1.head' }))
    await button(page, 'Import answer').click()
    await expect(page.locator('.photo-outcome')).toContainText('Corn flakes')
    await button(page, 'Next unanalysed').click()
    await expect(button(page, 'Shelf corners')).toBeDisabled()
    await expect(method).toBeDisabled()
    const nextKey = await read()
    expect(nextKey).not.toBe(firstKey)
    await answer.fill(JSON.stringify({ check: firstKey, choice: 'unknown.blocked' }))
    await button(page, 'Import answer').click()
    await unobscured(page.getByRole('dialog').getByRole('alert'))
    const draft = await answer.inputValue()
    await button(page, 'Previous photo').click()
    await button(page, 'Next photo').click()
    await expect(page.getByRole('dialog')).toContainText('draft answer')
    expect(await read()).toBe(nextKey)
    await expect(answer).toHaveValue(draft)
    await answer.fill(JSON.stringify({ check: nextKey, choice: 'unknown.blocked' }))
    await button(page, 'Import answer').click()
    await expect(page.locator('.photo-outcome')).toContainText('Unknown')
    await button(page, 'Next unanalysed').click()
    await expect(page.getByText(/photo already has an estimate/)).toBeVisible()
    await button(page, 'Next photo').click()
    await expect(page.getByText(/Use a new survey for a different frame/)).toBeVisible()
    await expect(button(page, 'Next unanalysed')).toHaveCount(0)
    await expect(button(page, 'Review counts')).toHaveClass(/primary/)
    await button(page, 'Close dialog').click()
    await button(page, 'Keep editing').click()
    await button(page, 'Review counts').click()
    await expect(page.getByRole('dialog')).toContainText('Only 2 of 4')
    await expect(page.locator('.photo-map')).toContainText('50.0%')
    const ranking = page.locator('.ranking')
    await expect(ranking).toContainText('Unknowns could erase the lead')
    await ranking.locator('summary').click()
    await page.getByLabel('Give unknowns to another zone').selectOption('B2')
    await expect(ranking).toContainText('it would tie A1')
    await expect(page.locator('.photo-map')).toContainText('50.0%')
    await page.getByLabel('Survey name').fill('Cereal trial')
    await button(page, 'Save survey').click()
    await unobscured(page.getByRole('dialog').getByText(/^Saved to Library\./))
    const rows = await (await request.get('/api/photos/reports')).json()
    const [saved] = rows
    id = saved.id
    expect(saved.report).toMatchObject({ method: 'manual', photos: 2, on_shelf: 1, off: 0, unknown: 1 })
    expect(saved.report.zones[0]).toEqual({ id: 'A1', name: 'Corn flakes', count: 1 })
    expect(saved.report.selection).toEqual({
      selected: 4,
      duplicate: 1,
      different_size: 1,
      unreadable: 0,
      pending: 0,
    })
    expect(JSON.stringify(saved)).not.toMatch(/Private_sample|duration|token|head|digest|image|check/)
    const event = page.waitForEvent('download')
    await button(page, 'Counts JSON').click()
    const dl = await event
    const body = await (await dl.createReadStream()).toArray()
    expect(JSON.parse(Buffer.concat(body).toString())).toEqual(saved.report)
    await button(page, 'Done').click()
    await page.getByRole('searchbox').fill('cereal')
    await expect(page.getByText('No matching results')).toBeHidden()
    await page.getByText('Cereal trial', { exact: true }).click()
    await expect(page.getByRole('dialog')).toContainText('2 photos')
    await button(page, 'Delete survey').click()
    await button(page, 'Delete survey').click()
    await expect(page.getByText('Cereal trial')).toHaveCount(0)
    await expect(page.getByText('No matching results')).toBeVisible()
    expect(await (await request.get('/api/photos/reports')).json()).toEqual([])
    id = ''
  } finally {
    if (id) await request.delete('/api/photos/reports/' + id, { headers: { 'X-Sightline': '1' } })
  }
})
test('retry a photo save after losing the committed response', async ({ page, request }) => {
  const reports = '/api/photos/reports'
  const attempts: string[] = []
  const receipts: SavedPhotoReport[] = []
  const save = button(page, 'Save survey')
  const title = page.getByLabel('Survey name')
  const dialog = page.getByRole('dialog')
  const prepare = async () => {
    await button(page, 'New photo survey').click()
    await page.getByLabel('Choose photos').setInputFiles([await photo(page, 0)])
    await page.getByRole('checkbox', { name: /permission to use/ }).check()
    await button(page, 'Set up survey').click()
    await button(page, 'Mark shopper').click()
    await page.getByRole('combobox', { name: 'Estimator', exact: true }).selectOption('manual')
    await page.getByRole('checkbox', { name: /checked this shelf/ }).check()
    await button(page, 'Prepare guide').click()
    const prompt = await page.getByLabel('Photo prompt').inputValue()
    const check = prompt.match(/"check" to "([0-9a-f]{16})"/)?.[1]
    await page.getByLabel('Photo answer').fill(JSON.stringify({ check, choice: 'A1.head' }))
    await button(page, 'Import answer').click()
    await button(page, 'Review counts').click()
  }
  await page.route('**' + reports, async (route) => {
    if (route.request().method() !== 'POST') return route.continue()
    attempts.push(route.request().postDataJSON().save_id)
    if (attempts.length === 1) return route.abort() // Before the server saw the draft name.
    const response = await route.fetch()
    expect(response.status()).toBe(201)
    receipts.push(await response.json())
    if (attempts.length === 2) return route.abort() // After SQLite committed the corrected name.
    await route.fulfill({ response })
  })
  try {
    await page.goto('/#/photos')
    await prepare()
    await title.fill('Draft')
    await save.click()
    await expect(dialog.getByRole('alert')).toBeVisible()
    await title.fill('Apples')
    await save.click()
    await expect(save).toBeEnabled()
    await expect(dialog.getByRole('alert')).toBeVisible()
    expect(attempts[0]).not.toBe(attempts[1])
    expect(receipts).toHaveLength(1)
    expect(receipts[0].id).toBe(attempts[1])

    await save.click()
    await expect(dialog).toContainText('Saved to Library')
    expect(attempts[2]).toBe(attempts[1])
    expect(receipts[1]).toEqual(receipts[0])
    expect(await (await request.get(reports)).json()).toEqual([receipts[0]])
    const download = page.waitForEvent('download')
    await button(page, 'Counts JSON').click()
    const bytes = await (await (await download).createReadStream()).toArray()
    expect(Buffer.concat(bytes).toString()).toBe(JSON.stringify(receipts[0].report, null, 2))
    expect(receipts[0].report).not.toHaveProperty('save_id')

    await button(page, 'Done').click()
    await prepare()
    await title.fill('Apples')
    await save.click()
    await expect(dialog).toContainText('Saved to Library')
    expect(receipts[2].id).not.toBe(receipts[0].id)
    expect(receipts[2].report).toEqual(receipts[0].report)
    expect(await (await request.get(reports)).json()).toHaveLength(2)
  } finally {
    for (const id of new Set(receipts.map((r) => r.id)))
      await request.delete(reports + '/' + id, { headers: { 'X-Sightline': '1' } })
  }
})
test('reuse a saved shelf but recheck the head, timing and product locations', async ({
  page,
  request,
}) => {
  const ids: string[] = []
  const dialog = page.getByRole('dialog')
  const start = page.getByLabel('Start time')
  const end = page.getByLabel('End time')
  const layout = page.getByLabel('Layout name')
  const view = page.getByLabel('Shelf and camera')
  const details = page.getByRole('checkbox', { name: /Include shelf setup/ })
  const method = page.getByRole('combobox', { name: 'Estimator', exact: true })
  const mark = button(page, 'Mark shopper')
  const product = (i: number) => page.getByPlaceholder('Zone A' + i)
  const given = ['Early shelf', 'Later shelf']
  const open = async (n: number) => {
    await page.goto('/#/library')
    await page.getByRole('banner').getByRole('button', { name: 'New analysis' }).click()
    await button(page, 'Photo survey').click()
    await page.getByLabel('Choose photos').setInputFiles([await photo(page, n)])
    await page.getByRole('checkbox', { name: /permission to use/ }).check()
    await button(page, 'Set up survey').click()
    await expect(mark).toBeEnabled()
  }
  const record = async (n: number) => {
    await mark.press('Enter')
    await expect(button(page, 'Shopper')).toBeFocused()
    const head = button(page, 'Head box top left')
    if (n === 0) {
      await method.selectOption('manual')
      await head.press('ArrowDown')
    } else {
      await expect(method).toHaveValue('manual')
      await expect(head).toHaveCSS('top', /px$/)
      expect(await head.evaluate((e) => e.style.top)).toBe('19%')
    }
    await page.getByRole('checkbox', { name: /checked this shelf/ }).check()
    await button(page, 'Prepare guide').click()
    const check = (await page.getByLabel('Photo prompt').inputValue()).match(
      /"check" to "([0-9a-f]{16})"/,
    )?.[1]
    expect(check).toHaveLength(16)
    await page.getByLabel('Photo answer').fill(JSON.stringify({ check, choice: 'A1.head' }))
    await button(page, 'Import answer').click()
    await button(page, 'Review counts').click()
    if (n === 0) {
      await expect(details).not.toBeChecked()
      await details.check()
      await view.fill('Bay 18 north')
    } else {
      await expect(details).toBeChecked()
      await expect(view).toHaveValue('Bay 18 north')
      await expect(layout).toHaveValue('Layout 1')
      await layout.fill('Layout 0')
      await expect(dialog).toContainText('The products changed')
      await expect(button(page, 'Save survey')).toBeDisabled()
    }
    await expect(start).toHaveValue('')
    await expect(end).toHaveValue('')
    await layout.fill('Layout ' + n)
    await page.getByLabel('Survey name').fill(given[n])
    await start.fill('2026-10-10T0' + (n + 7) + ':00')
    await end.fill('2026-10-10T07:00')
    await expect(button(page, 'Save survey')).toBeDisabled()
    await expect(dialog.getByRole('button', { name: 'Counts JSON' })).toBeDisabled()
    await end.fill('2026-10-10T0' + (n + 8) + ':00')
    const posted = page.waitForResponse(
      (r) => r.url().endsWith('/api/photos/reports') && r.request().method() === 'POST',
    )
    await button(page, 'Save survey').click()
    const receipt = await posted
    expect(receipt.status()).toBe(201)
    const row = await receipt.json()
    ids.push(row.id)
    expect(row.report.period).toMatchObject({
      view: 'Bay 18 north',
      width: 640,
      height: 360,
      display: 'Layout ' + n,
    })
    expect(row.report.period.corners[0][0]).toBeCloseTo(0.364)
    expect(JSON.stringify(row)).not.toMatch(/Private_sample|token|head|digest|image|check/)
    await button(page, 'Done').click()
    await expect(dialog).toHaveCount(0)
    await page.reload()
    await expect(page.getByText(given[n], { exact: true })).toBeVisible()
  }
  try {
    await open(1)
    await button(page, 'Top left').press('ArrowRight')
    await page.getByRole('combobox', { name: 'Rows' }).selectOption('1')
    await page.getByRole('combobox', { name: 'Columns' }).selectOption('2')
    await product(1).fill('Apple')
    await product(2).fill('Walnut')
    await record(0)
    await open(2)
    await page.getByText('Reuse a survey grid').click()
    await page.getByLabel('Grid saved survey').selectOption(ids[0])
    await expect(dialog).toContainText('Loaded Bay 18 north')
    await expect(product(1)).toHaveValue('Apple')
    await expect(product(2)).toHaveValue('Walnut')
    await expect(page.getByPlaceholder('Zone B1')).toHaveCount(0)
    await product(2).fill('Apple')
    await product(1).fill('Walnut')
    await expect(dialog).toContainText('The products changed')
    await expect(layout).toHaveValue('Layout 0')
    await layout.fill('Layout 1')
    await expect(dialog).not.toContainText('The products changed')
    await record(1)
    await page.getByText(given[1], { exact: true }).click()
    await dialog.getByRole('link', { name: 'Compare surveys' }).click()
    await expect(page).toHaveURL(new RegExp('compare\\?from=' + ids[1]))
    await expect(page.locator('.periods')).toContainText('Layout 1')
    await page.getByLabel('Survey 2 saved survey').selectOption(ids[0])
    await expect(page.locator('.delta-panel')).toHaveCount(0)
    await page.getByRole('checkbox', { name: /I checked the framing/ }).check()
    await expect(page.locator('.delta-panel')).toContainText('Layout 0 (1) → Layout 1 (1)')
    await button(page, 'By product').click()
    const apple = page.locator('.delta-chart button').filter({ hasText: 'Apple' })
    await expect(apple).toContainText('A1 → A2')
    await expect(apple).toContainText('−100.0 pp')
  } finally {
    for (const id of ids)
      await request.delete('/api/photos/reports/' + id, { headers: { 'X-Sightline': '1' } })
  }
})

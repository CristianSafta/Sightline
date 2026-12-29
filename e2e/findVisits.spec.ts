import { expect, test } from '@playwright/test'
import type { SavedPhotoReport } from '../ui/photo'

const endpoint = '/api/photos/history'
const headers = { 'X-Sightline': '1' }
const view = 'Café · East'
const stamp = (day: number) => '2026-06-0' + day + 'T09:00'

test('find saved counts by view, local time and estimator, then compare two pages', async ({
  page,
  request,
}) => {
  const saved: SavedPhotoReport[] = []
  async function post(path: string, data: unknown) {
    const result = await request.post('/api/photos/' + path, { headers, data })
    expect(result.ok()).toBeTruthy()
    return result.json()
  }
  const layout = {
    rows: 1,
    cols: 1,
    corners: [
      [0.4, 0],
      [1, 0],
      [1, 1],
      [0.4, 1],
    ],
    head: [0.05, 0.1, 0.25, 0.4],
    names: { A1: 'Tea' },
  }
  const other = 'Z'.repeat(60)
  try {
    // Exercise real local receipts and SQLite storage with synthetic, distinct test images.
    for (let i = 0; i < 9; i++) {
      const image = await page.evaluate((i) => {
        const canvas = document.createElement('canvas')
        canvas.width = 240
        canvas.height = 160
        const ctx = canvas.getContext('2d')!
        ctx.fillStyle = 'rgb(' + (50 + i * 20) + ',90,110)'
        ctx.fillRect(0, 0, 240, 160)
        return canvas.toDataURL('image/jpeg').split(',')[1]
      }, i)
      const photo = { image, layout, permission: true }
      const { prompt } = await post('guide', photo)
      const check = prompt.match(/"check" to "([a-f0-9]{16})"/)[1]
      const answer = JSON.stringify({ check, choice: i === 1 ? 'off' : 'A1.head' })
      const { token } = await post('predict', { ...photo, method: 'manual', consent: false, answer })
      const period = i
        ? {
            view: i === 8 ? other : view,
            display: 'Layout ' + i,
            start: stamp(i),
            end: stamp(i).replace('09:00', '09:15'),
          }
        : undefined
      const title = i === 8 ? 'T'.repeat(80) : 'Visit ' + i
      saved.push(await post('reports', { title, layout, tokens: [token], period }))
    }
    const library = (await (await request.get('/api/photos/reports')).json()) as SavedPhotoReport[]
    const dated = library.filter((r) => r.report.period).length
    const posts: unknown[] = []
    page.on('request', (r) => {
      if (r.method() === 'POST') {
        posts.push({ path: r.url().slice(new URL(r.url()).origin.length), data: r.postDataJSON() })
      }
    })
    await page.goto('/#/photos/compare?from=' + saved[7].id)
    await expect(page.locator('.periods')).toContainText('Layout 7')
    const open = page.getByRole('button', { name: 'Find saved surveys' })
    const dialog = page.getByRole('dialog', { name: 'Find saved surveys' })
    const rows = dialog.getByRole('group', { name: 'Matching surveys' }).getByRole('button')
    const action = (name: string) => dialog.getByRole('button', { name, exact: true })
    const apply = action('Use 2 surveys')
    const search = action('Search')
    const shelf = dialog.getByRole('combobox', { name: 'Shelf and camera' })
    const from = dialog.getByLabel('Start time')
    const to = dialog.getByLabel('End time')
    const sized = () => expect.poll(() => dialog.evaluate((d) => d.scrollWidth - d.clientWidth)).toBe(0)
    expect(posts).toEqual([])
    await open.press('Enter')
    await expect(dialog).toContainText(dated + ' of ' + dated + ' dated surveys')
    await expect(dialog).toContainText(library.length - dated + ' undated excluded')
    await expect(rows).toHaveCount(6)
    expect(posts).toEqual([{ path: endpoint, data: { limit: 6, offset: 0 } }])
    await expect(apply).toBeDisabled()
    await page.setViewportSize({ width: 320, height: 620 })
    await shelf.selectOption(other)
    await search.click()
    await expect(rows).toHaveCount(1)
    await sized()
    await rows.first().press('Enter')
    await expect(dialog).toContainText('same shelf and camera name')
    await expect(apply).toBeDisabled()
    await sized()
    await action('Remove pick 2').click()
    await shelf.selectOption(view)
    const estimator = dialog.getByRole('combobox', { name: 'Estimator' })
    await estimator.selectOption({ label: saved[1].report.model + ' · ' + saved[1].report.version })
    await from.fill(stamp(1))
    await to.fill(stamp(1))
    await expect(search).toBeDisabled()
    await expect(rows).toHaveCount(0)
    await to.fill(stamp(1).replace('09:00', '09:14'))
    await search.press('Enter')
    await expect(dialog).toContainText('No surveys match')
    await to.fill(stamp(1).replace('09:00', '09:15'))
    await search.press('Enter')
    await expect(rows).toHaveCount(1)
    await expect(rows.first()).toContainText('Visit 1')
    const { method, model, version } = saved[1].report
    expect(posts.at(-1)).toEqual({
      path: endpoint,
      data: {
        limit: 6,
        offset: 0,
        method,
        model,
        version,
        view,
        start: stamp(1),
        end: '2026-06-01T09:15',
      },
    })
    await action('Reset').click()
    await expect(rows).toHaveCount(6)
    await expect(from).toHaveValue('')
    await expect(to).toHaveValue('')
    await expect(estimator).toHaveValue('')
    await expect(shelf).toHaveValue('')
    await shelf.selectOption(view)
    await search.click()
    await expect(rows.first()).toContainText('Visit 7')
    await expect(rows.first()).toHaveAttribute('aria-pressed', 'true')
    await action('Next').press('Enter')
    await expect(rows).toHaveCount(1)
    await expect(rows.first()).toContainText('Visit 1')
    expect(posts.at(-1)).toEqual({ path: endpoint, data: { limit: 6, offset: 6, view } })
    await page.keyboard.press('Tab')
    await expect(rows.first()).toBeFocused()
    await rows.first().press('Space')
    await expect(apply).toBeEnabled()
    await action('Previous').click()
    await expect(rows).toHaveCount(6)
    await sized()
    await page.setViewportSize({ width: 1320, height: 900 })
    await apply.click()
    const check = page.getByRole('checkbox', { name: /I checked the framing/ })
    await expect(check).not.toBeChecked()
    await check.check()
    await expect(page.locator('.delta-panel')).toContainText('Layout 1 (1) → Layout 7 (1)')
    await open.click()
    await expect(apply).toBeEnabled()
    await action('Remove pick 2').click()
    await page.setViewportSize({ width: 780, height: 610 })
    await shelf.selectOption(view)
    await search.click()
    await expect(rows).toHaveCount(6)
    for (let i = 0; i < 4; i++) {
      await page.keyboard.press('Tab')
      const row = rows.nth(i)
      await expect(row).toBeFocused()
      await expect
        .poll(() =>
          row.evaluate((e) => {
            const r = e.getBoundingClientRect()
            return e.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2))
          }),
        )
        .toBe(true)
    }
    await page.keyboard.press('Enter')
    await apply.click()
    await expect(check).not.toBeChecked()
    await expect(page.locator('.periods')).toContainText('Layout 4')
    expect(JSON.stringify(posts)).not.toMatch(/"image"|"token"|"head"|"layout"|"title"|"answer"/)
    expect(await (await request.get('/api/photos/reports')).json()).toEqual(library)
  } finally {
    for (const row of saved) await request.delete('/api/photos/reports/' + row.id, { headers })
  }
})

test('stale searches cannot overwrite newer results and a failed local read can retry', async ({
  page,
}) => {
  let release!: () => void
  const gate = new Promise<void>((resolve) => {
    release = resolve
  })
  let count = 0
  await page.route('**' + endpoint, async (route) => {
    if (++count === 1) {
      await gate
      return route.fulfill({ status: 503, json: { detail: 'Stale error' } })
    }
    if (count === 2) return route.fulfill({ status: 503, json: { detail: 'Read failed' } })
    if (count === 3)
      return route.fulfill({
        json: {
          dated: 1,
          undated: 0,
          matched: 1,
          views: [],
          estimators: [],
          items: [{ id: 'broken', title: 'Corrupt total', report: { photos: 1, on_shelf: 2 } }],
        },
      })
    await route.continue()
  })
  await page.goto('/#/photos/compare')
  await page.getByRole('button', { name: 'My surveys' }).click()
  const open = page.getByRole('button', { name: 'Find saved surveys' })
  const dialog = page.getByRole('dialog', { name: 'Find saved surveys' })
  try {
    const cancelled = page.waitForEvent('requestfailed', (r) => r.url().endsWith(endpoint))
    await open.click()
    await expect.poll(() => count).toBe(1)
    await dialog.getByRole('button', { name: 'Reset', exact: true }).click()
    await expect(dialog.getByRole('alert')).toContainText('Read failed')
    await dialog.getByRole('button', { name: 'Search', exact: true }).click()
    await expect(dialog.getByRole('alert')).toContainText('Check the fields and totals')
    await expect(dialog.getByRole('group', { name: 'Matching surveys' })).toHaveCount(0)
    await dialog.getByRole('button', { name: 'Search', exact: true }).click()
    await expect(dialog).toContainText('dated surveys')
    release()
    await cancelled
    await expect(dialog.getByRole('alert')).toHaveCount(0)
    await page.keyboard.press('Escape')
    await expect(open).toBeFocused()
  } finally {
    release()
  }
})

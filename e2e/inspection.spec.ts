import { test, expect, type Page } from '@playwright/test'
import { pathToFileURL } from 'node:url'
import { resolve } from 'node:path'

const offline = process.env.SIGHTLINE_TEST_HTML
const start = (offline ? pathToFileURL(resolve(offline)).href : '/') + '#/actions?study='
const button = (p: Page, name: string) => p.getByRole('button', { name, exact: true })
const box = (p: Page) => p.locator('.inspection-decision')
const state = async (p: Page, status: string) => {
  await expect(box(p)).toHaveAttribute('data-status', status)
  await expect(p.locator('.inspection-counts b').last()).toHaveText(status === 'verified' ? '1' : '0')
  await expect(p.locator('.inspection-canvas img').first()).toHaveJSProperty('complete', true)
  await expect.poll(() => p.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBe(0)
}
async function save(p: Page) {
  const pending = p.waitForEvent('download')
  await button(p, 'Save JSON').click()
  const file = await pending
  return Buffer.concat(await (await file.createReadStream()).toArray())
}
const click = async (p: Page, name: string) => button(p, name).click()

test('one visit, eight histories, photo binding and withheld results', async ({ page: p, baseURL }) => {
  if (offline) await p.context().setOffline(true)
  const problems: string[] = []
  p.on('pageerror', (e) => problems.push(e.message))
  p.on('request', (r) => {
    if (!/^https?:/.test(r.url())) return
    if (offline || !baseURL || new URL(r.url()).origin !== new URL(baseURL).origin)
      problems.push(r.url())
    if (r.method() === 'POST' && !r.url().includes('/api/inspections/'))
      problems.push('Unexpected write')
  })
  await p.goto(start + 'transfer')
  await p.getByRole('link', { name: 'Review a visit', exact: true }).click()
  const scenario = p.getByLabel('Inspection scenario')
  const choose = async (id: string) => {
    await scenario.selectOption(id)
  }
  const get = async () => {
    await click(p, 'Get shelf photo')
  }
  await state(p, 'pending')
  await scenario.focus()
  await p.keyboard.press('ArrowDown')
  await state(p, 'withdraw')
  await expect(scenario).toBeFocused()
  await p.keyboard.press('ArrowDown')
  await expect(scenario).toHaveValue('clear')
  await choose('recheck')
  await state(p, 'pending')
  const prior = await save(p)
  const history = JSON.parse(prior.toString())
  expect(history.incident.initial.map((r: { frame: number }) => r.frame)).toEqual([0, 132])
  expect(history.incident.fixture).toEqual('Cooler 04')
  expect(history.simulated).toBe(true)
  await button(p, 'Get shelf photo').dblclick({ delay: 90 })
  await state(p, 'review-photo')
  await expect(p.locator('.inspection-picture figcaption')).toContainText('Astra answer hidden')
  await expect(p.locator('.inspection-picture img')).toHaveJSProperty('naturalWidth', 720)
  const beforeChoice = await save(p)
  expect(beforeChoice.toString()).not.toMatch(/front-[ab]|side-[ab]|blocked/i)
  expect(JSON.parse(beforeChoice.toString()).history.at(-1).observed).toBeNull()
  await p.setViewportSize({ width: 320, height: 640 })
  await click(p, '09:00')
  await expect(button(p, '09:00')).toBeFocused()
  await expect(button(p, 'Slot B')).toHaveCount(0)
  await click(p, 'Return to current evidence')
  await expect(p.locator('.inspection-main')).toBeFocused()
  await expect(p.locator('.inspection-picture img')).toBeInViewport({ ratio: 0.95 })
  await p.setViewportSize({ width: 1366, height: 768 })
  await button(p, 'Slot B').dblclick({ delay: 90 })
  await state(p, 'confirmed')
  await click(p, 'Simulate a reported move')
  await state(p, 'reported')
  await expect(p.locator('.inspection-counts b').first()).toHaveText('Yes')
  await button(p, 'Check the result').dblclick({ delay: 90 })
  await state(p, 'verify-photo')
  await click(p, 'Slot A')
  await state(p, 'verified')
  const alternate = button(p, 'What if the plan changed?')
  await expect(alternate).toBeInViewport({ ratio: 0.98 })
  const bytes = await save(p)
  const report = JSON.parse(bytes.toString())
  expect(report.verifiedCorrections).toBe(1)
  expect(report.steps).toEqual(['inspect', 'slot-b', 'report', 'check', 'slot-a'])
  expect(report.history.map((r: { at: number }) => r.at)).toEqual([10, 11, 11, 15, 20, 20])
  expect(report.history[1].observed).toBeNull()
  expect(report.history[2].observed.B).toBe('berry')
  expect(new Set(report.history.map((r: { photoSha256: string }) => r.photoSha256)).size).toBe(3)
  expect(bytes.toString()).not.toMatch(/base64|data:image|[a-z]:\\\\|sessionId|[a-z]:\/\//i)
  await alternate.click()
  await expect(scenario).toHaveValue('revised')
  await state(p, 'withdraw')
  await expect(button(p, 'Get shelf photo')).toHaveCount(0)
  await click(p, 'Withdraw the visit')
  await state(p, 'withdrawn')
  await expect(p.locator('.inspection-plans dd')).toHaveText(['Rev 7 · A only', 'Rev 8 · A or B'])
  await p.getByRole('link', { name: 'Compare alert rules' }).click()
  await expect(p).toHaveURL(/#\/actions\?study=alerts$/)
  await expect(box(p)).toHaveCount(0)
  await p.goBack()
  await state(p, 'withdrawn')
  await p.setViewportSize({ width: 390, height: 844 })
  await choose('sign')
  await get()
  await click(p, 'Can’t tell')
  await state(p, 'need-view')
  await expect(p.locator('.inspection-picture figcaption')).toContainText('Astra · unknown')
  await click(p, 'Try another angle')
  await click(p, 'Slot B')
  await click(p, 'Simulate a reported move')
  await click(p, 'Check the result')
  await click(p, 'Slot A')
  await state(p, 'verified')
  await expect(p.locator('.inspection-scans button')).toHaveCount(4)
  await choose('clear')
  await get()
  await click(p, 'Slot A')
  await state(p, 'already-clear')
  await p.setViewportSize({ width: 320, height: 830 })
  for (const id of ['late', 'remaining']) {
    await choose(id)
    await get()
    await click(p, 'Slot B')
    await click(p, 'Simulate a reported move')
    await click(p, 'Check the result')
    if (id === 'late') {
      await state(p, 'superseded')
      await expect(button(p, 'Slot A')).toHaveCount(0)
    } else {
      await click(p, 'Slot B')
      await state(p, 'not-fixed')
    }
  }
  await choose('location')
  await get()
  await state(p, 'wrong-fixture')
  await expect(p.locator('.inspection-picture header')).toContainText('Cooler 09')
  await expect(box(p)).toContainText('Cooler 04')
  await choose('schedule')
  await state(p, 'plan-hold')
  await choose('recheck')
  await state(p, 'verified')
  await click(p, 'Start again')
  await click(p, 'Restart case')
  await state(p, 'pending')
  await get()
  await click(p, 'Slot A')
  await state(p, 'disagree')
  await click(p, 'Try another angle')
  await click(p, 'Can’t tell')
  await state(p, 'need-view')
  await pageReload()
  async function pageReload() {
    await p.reload()
    await expect(scenario).toHaveValue('recheck')
  }
  if (offline) {
    await state(p, 'pending')
    const file = p.getByLabel('Practice file')
    const resume = (data: Buffer) =>
      file.setInputFiles({ name: 'visit.json', mimeType: 'application/json', buffer: data })
    await resume(
      Buffer.from(bytes.toString().replace('"verifiedCorrections": 1', '"verifiedCorrections": 8')),
    )
    await expect(p.getByRole('alert')).toContainText('unmodified')
    await state(p, 'pending')
    await resume(bytes)
    await click(p, 'Resume case')
    await state(p, 'verified')
    expect((await save(p)).equals(bytes)).toBe(true)
  } else {
    await state(p, 'need-view')
    await choose('sign')
    await state(p, 'verified')
    await expect(button(p, 'Resume')).toHaveCount(0)
  }
  expect(problems).toEqual([])
})

test('does not show choices for a mismatched image or silently overwrite another review', async ({
  page: p,
  context,
}) => {
  test.skip(!!offline, 'Installed SQLite journal and image routes')
  await p.goto(start + 'inspection&scenario=recheck')
  if (await button(p, 'Start again').isEnabled()) {
    await click(p, 'Start again')
    await click(p, 'Restart case')
  }
  await state(p, 'pending')
  const other = await context.newPage()
  await other.goto(start + 'inspection&scenario=recheck')
  await state(other, 'pending')
  await p.route('**/api/interactions/front-b.webp', (route) =>
    route.fulfill({ status: 200, contentType: 'image/webp', body: 'wrong' }),
  )
  await click(p, 'Get shelf photo')
  await expect(p.getByRole('alert')).toContainText('does not match')
  await expect(button(p, 'Slot A')).toBeDisabled()
  await p.unroute('**/api/interactions/front-b.webp')
  await click(p, 'Retry image')
  await expect(button(p, 'Slot B')).toBeEnabled()
  await click(other, 'Get shelf photo')
  await click(other, 'Slot B')
  await state(other, 'confirmed')
  await click(p, 'Slot A')
  await expect(p.getByRole('alert')).toContainText('Another tab')
  await expect(button(p, 'Slot B')).toBeDisabled()
  await click(p, 'Reload saved steps')
  await state(p, 'confirmed')
  await other.close()
  await click(p, 'Simulate a reported move')
  await click(p, 'Check the result')
  await state(p, 'verify-photo')
  // A valid final photo cannot stand in for a missing earlier inspection on reload.
  await p.route('**/api/interactions/front-b.webp', (route) =>
    route.fulfill({ status: 200, contentType: 'image/webp', body: 'wrong' }),
  )
  await p.reload()
  await expect(p.getByRole('alert')).toContainText('09:11')
  await expect(button(p, 'Slot A')).toBeDisabled()
  await expect(button(p, 'Save JSON')).toBeDisabled()
  await p.unroute('**/api/interactions/front-b.webp')
  await click(p, 'Retry image')
  await click(p, 'Slot A')
  await state(p, 'verified')
  await p.route('**/api/interactions/front-b.webp', (route) => route.fulfill({ status: 404 }))
  await p.reload()
  await expect(p.getByRole('alert')).toContainText('09:11')
  await expect(p.locator('.inspection-counts b').last()).toHaveText('—')
  await expect(button(p, 'What if the plan changed?')).toHaveCount(0)
  await expect(button(p, 'Save JSON')).toBeDisabled()
  await p.unroute('**/api/interactions/front-b.webp')
  await click(p, 'Retry image')
  await state(p, 'verified')
})

test('repeated desktop clicks cannot choose a slot or report a fix', async ({ page: p }) => {
  if (offline) await p.context().setOffline(true)
  await p.setViewportSize({ width: 1366, height: 768 })
  await p.goto(start + 'inspection&guide=1')
  await expect(box(p)).toBeVisible()
  if (await button(p, 'Start again').isEnabled()) {
    await click(p, 'Start over')
    await click(p, 'Restart case')
  }
  await state(p, 'pending')
  const repeat = async (first: string, next: string, outcome: string) => {
    const control = button(p, first)
    await expect(control).toBeEnabled()
    await expect(control).toBeInViewport({ ratio: 0.98 })
    const a = (await control.boundingBox())!
    const x = a.x + a.width / 2
    const y = a.y + a.height / 2
    // Separate clicks can each have detail=1 when the first button disappears.
    await p.mouse.click(x, y)
    await expect(button(p, next)).toBeEnabled()
    await expect(p.locator('.inspection-choices button:hover')).toHaveCount(0)
    const b = (await p.locator('.inspection-choices').boundingBox())!
    expect(a.y + a.height <= b.y || b.y + b.height <= a.y).toBe(true)
    await p.mouse.click(x, y)
    await state(p, outcome)
  }
  await repeat('Get shelf photo', 'Slot B', 'review-photo')
  await repeat('Slot B', 'Simulate a reported move', 'confirmed')
  await repeat('Simulate a reported move', 'Check the result', 'reported')
  await repeat('Check the result', 'Slot A', 'verify-photo')
  await button(p, 'Slot A').press('Enter')
  await state(p, 'verified')
})

test.describe('Guided visit', () => {
  test.use({ hasTouch: true, viewport: { width: 320, height: 640 } })
  test('shows the evidence and choices, keeps the current attempt and confirms a restart', async ({
    page: p,
  }) => {
    if (offline) await p.context().setOffline(true)
    await p.goto(start + 'inspection&guide=1')
    const stage = p.locator('.inspection-main')
    await expect(stage).toBeFocused()
    if (await button(p, 'Start again').isEnabled()) {
      await click(p, 'Start over')
      await click(p, 'Restart case')
    }
    await state(p, 'pending')
    const visible = async (name: string) => {
      await expect(p.locator('.inspection-canvas img').first()).toBeInViewport({ ratio: 0.98 })
      await expect(button(p, name)).toBeInViewport({ ratio: 0.98 })
    }
    await visible('Get shelf photo')
    await click(p, 'Get shelf photo')
    await state(p, 'review-photo')
    await visible('Slot B')
    await click(p, 'Slot B')
    await state(p, 'confirmed')
    await visible('Simulate a reported move')
    // The report button and the next action overlap in this viewport. A second
    // tap here must not silently request another photo.
    const report = (await button(p, 'Simulate a reported move').boundingBox())!
    const x = report.x + report.width / 2
    const y = report.y + 12
    await p.touchscreen.tap(x, y)
    await p.touchscreen.tap(x, y)
    await state(p, 'reported')
    await visible('Check the result')
    await expect(p.locator('.inspection-counts')).toBeInViewport({ ratio: 0.98 })
    await p.getByRole('link', { name: 'Compare two cameras' }).click()
    await expect(stage).toHaveCount(0)
    await p.goBack()
    await expect(stage).toBeFocused()
    await state(p, 'reported')
    await visible('Start over')
    await click(p, 'Start over')
    await click(p, 'Cancel')
    await expect(button(p, 'Start over')).toBeFocused()
    await state(p, 'reported')
    await button(p, 'Check the result').press('Enter')
    await state(p, 'verify-photo')
    await visible('Slot A')
    await click(p, 'Slot A')
    await state(p, 'verified')
    await visible('What if the plan changed?')
    await expect(p.locator('.inspection-counts')).toBeInViewport({ ratio: 0.98 })
    await expect(button(p, 'Start over')).toHaveCount(0)
    await p.getByRole('link', { name: 'Compare two cameras' }).click()
    await expect(stage).toHaveCount(0)
    await p.goBack()
    await state(p, 'verified')
    await click(p, 'Start over')
    await click(p, 'Restart case')
    await state(p, 'pending')
    await expect(button(p, 'Start over')).toHaveCount(0)
    await expect(stage).toBeFocused()
    await visible('Get shelf photo')
    await p.setViewportSize({ width: 568, height: 320 })
    await click(p, 'Get shelf photo')
    await state(p, 'review-photo')
    await visible('Slot B')
    await p.setViewportSize({ width: 768, height: 820 })
    await click(p, 'Slot B')
    await state(p, 'confirmed')
    await visible('Simulate a reported move')
  })
})

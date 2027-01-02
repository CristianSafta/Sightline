import { expect, test } from '@playwright/test'
import { readFileSync } from 'node:fs'

const results = JSON.parse(readFileSync('docs/shopbench-phase2.json', 'utf8'))
const revision = JSON.parse(readFileSync('docs/shopbench-reach.json', 'utf8'))

test('shared controls wait for both reach videos on a slow connection', async ({ page }) => {
  let resume!: () => void
  const second = new Promise<void>((resolve) => (resume = resolve))
  await page.route('**/shopbench-stop-revised.mp4', async (route) => {
    await second
    await route.continue()
  })
  await page.goto('/#/experiments?study=reach', { waitUntil: 'domcontentloaded' })
  const films = page.locator('.sl-reach-revision video')
  const frames = () =>
    films.evaluateAll((items) =>
      items.map((item) => Math.floor((item as HTMLVideoElement).currentTime * 12)),
    )
  const group = page.getByRole('group', { name: 'Compare reach videos' })
  try {
    await expect.poll(frames).toEqual([34, 0])
    await expect(group.locator('button:disabled')).toHaveCount(3)
  } finally {
    resume()
  }
  await expect.poll(frames).toEqual([34, 34])
  await group.getByRole('button', { name: /Original claim/ }).click()
  await expect.poll(frames).toEqual([28, 28])
})

test('revised motion uses matched, saved results and both films even without the bundle', async ({
  page,
}) => {
  const writes: string[] = []
  page.on('request', (req) => {
    if (!['GET', 'HEAD'].includes(req.method())) writes.push(req.url())
  })
  await page.goto('/#/experiments?study=reach')
  const panel = page.locator('.sl-shop-astra')
  await expect(panel.getByRole('button', { name: 'Revised reaches' })).toHaveAttribute(
    'aria-pressed',
    'true',
  )
  const films = panel.locator('video')
  await expect(films).toHaveCount(2)
  const at = async (f: number) =>
    expect
      .poll(() =>
        films.evaluateAll((items) =>
          items.map((n) => Math.floor((n as HTMLVideoElement).currentTime * 12)),
        ),
      )
      .toEqual([f, f])
  await at(34)
  await panel.getByRole('button', { name: /Original claim/ }).click()
  await at(28)
  await panel.getByRole('button', { name: /Closest approach/ }).click()
  await at(34)
  await panel.getByRole('button', { name: 'Replay both' }).click()
  await expect
    .poll(() =>
      films.evaluateAll((items) =>
        items.every((n) => (n as HTMLVideoElement).currentTime > 0.1 && !(n as HTMLVideoElement).paused),
      ),
    )
    .toBeTruthy()
  const toggle = panel.getByRole('group', { name: 'Revised reach workflow' })
  for (const [mode, label] of [
    ['astra-video', 'Adaptive'],
    ['astra-video-dense', 'Every frame'],
    ['astra-stills', 'Stills'],
  ]) {
    const row = revision.methods[mode]
    await toggle.getByRole('button', { name: label, exact: true }).click()
    await expect(panel.getByRole('row', { name: /Timed attempts/ }).getByRole('cell')).toHaveText(
      [row.original, row.corrected].map((s) => s.timed_attempts + ' / ' + s.attempts),
    )
    await expect(
      panel.getByRole('row', { name: /Timed with correct drink/ }).getByRole('cell'),
    ).toHaveText([row.original, row.corrected].map((s) => s.matched + ' / ' + s.attempts))
  }
  await panel.getByRole('button', { name: '12 shared visits' }).click()
  const pairs = panel
    .getByRole('row', { name: /Strict pairs/ })
    .getByRole('cell')
    .last()
  for (const [label, score] of [
    ['Adaptive', '6 / 6'],
    ['Every frame', '5 / 6'],
    ['Stills', '4 / 6'],
  ]) {
    await toggle.getByRole('button', { name: label, exact: true }).click()
    await expect(pairs).toHaveText(score)
  }
  await panel.getByRole('button', { name: 'All reruns per workflow' }).click()
  const gaze = panel.getByRole('table', { name: 'Local gaze' })
  await expect(gaze).toContainText('275 / 893')
  await panel.getByRole('button', { name: 'Approach', exact: true }).click()
  await expect(gaze).toContainText('97 / 812')
  await panel.getByRole('button', { name: 'All 144 visits' }).click()
  await expect(gaze).toContainText('11140 / 16198')
  await panel.getByRole('button', { name: '12 per visit' }).click()
  await expect(gaze).toContainText('421 / 1564')
  await panel.getByRole('button', { name: 'Stop window' }).click()
  await expect(gaze).toContainText('22 / 75')
  await page.setViewportSize({ width: 320, height: 820 })
  expect(await panel.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBeTruthy()
  expect(writes).toEqual([])
})

test('Astra comparisons use matched visits and saved results without submissions', async ({ page }) => {
  const writes: string[] = []
  page.on('request', (req) => {
    if (!['GET', 'HEAD'].includes(req.method())) writes.push(req.url())
  })
  await page.goto('/#/experiments')
  const study = page.locator('.sl-shop-astra')
  const nav = study.getByRole('group', { name: 'Astra benchmark' })
  const tab = (name: string) => nav.getByRole('button', { name, exact: true }).click()
  const outcomes = study.getByRole('row', { name: /Ordered outcomes/ }).getByRole('cell')
  const stats = results.comparisons.stills.methods
  await expect(study).toContainText(results.readings + ' saved readings')
  const sequence = study.getByRole('table', { name: 'Full sequence' })
  await expect(sequence).toContainText('87 / 88')
  await expect(sequence).toContainText('60 / 75')
  await expect(sequence).toContainText('23 / 24')
  await study.getByRole('button', { name: '24 shared visits' }).click()
  await expect(sequence).toContainText('24 / 24')
  await expect(sequence).toContainText('18 / 24')
  await study.getByRole('button', { name: 'Quick return' }).click()
  await expect(study).toContainText('Reported at 3.50 s')
  await tab('Stills vs video')
  await expect(outcomes).toHaveText(
    [stats['astra-video'], stats['astra-stills']].map((s) => s.actions.exact_outcomes + ' / ' + s.clips),
  )
  await study.getByRole('button', { name: '48 paired clips' }).click()
  await expect(outcomes.first()).toContainText('/ 48')
  await tab('Every frame')
  await expect(outcomes.first()).toContainText('/ 24')
  await tab('Gaze and reach')
  await study.getByRole('button', { name: 'Other drink' }).click()
  await expect(study.getByRole('table', { name: 'Gaze source' })).toContainText(
    '/ ' + results.methods['astra-video'].joint.switch.n,
  )
  await study
    .getByRole('group', { name: 'Astra action reader' })
    .getByRole('button', { name: 'Stills' })
    .click()
  await expect(study.getByRole('table', { name: 'Gaze hits' })).toContainText('Inferred')
  await tab('Case review')
  await expect(study.locator('video')).toHaveCount(0)
  await expect(study).toContainText('pink bottle with berry graphic')
  await study.getByRole('combobox').selectOption('363ee29e2060')
  await expect(study).toContainText('pink drink can')
  await expect(study).toContainText('Ordered outcome correct')
  await study.getByRole('button', { name: 'False touch', exact: true }).click()
  await expect(study).toContainText('The 3D motion stops short')
  await expect(study.getByRole('list', { name: 'Astra action times' })).toContainText('Unmatched')
  await tab('Cost and scoring')
  await expect(study).toContainText('$' + results.cost.toFixed(2))
  await page.setViewportSize({ width: 320, height: 810 })
  for (const name of [
    'Inspection scoring',
    'Stills vs video',
    'Every frame',
    'Gaze and reach',
    'Case review',
    'Cost and scoring',
  ]) {
    await tab(name)
    expect(await study.evaluate((e) => e.scrollWidth <= e.clientWidth + 1)).toBeTruthy()
  }
  expect(writes).toEqual([])
})

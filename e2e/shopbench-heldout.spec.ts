import { expect, test } from '@playwright/test'
import { readFileSync } from 'node:fs'

const results = JSON.parse(readFileSync('docs/shopbench-heldout.json', 'utf8'))

test('held-out study uses saved counts and separates definitions from official scores', async ({
  page,
}) => {
  const writes: string[] = []
  page.on('request', (r) => {
    if (!['GET', 'HEAD'].includes(r.method())) writes.push(r.url())
  })
  await page.goto('/#/experiments')
  const card = page.locator('.sl-heldout')
  const table = card.getByRole('table', { name: 'Local gaze accuracy' })
  const expected = (r: { hits: number; eligible: number }) =>
    r.hits.toLocaleString('en-US') + ' / ' + r.eligible.toLocaleString('en-US')
  await expect(table).toContainText(expected(results.test.page))
  await card.getByLabel('Held-out scenes').selectOption('look_crosses')
  await expect(table).toContainText(expected(results.tags.look_crosses.gazelle))
  const view = card.getByLabel('Local gaze comparison')
  await view.selectOption('distinct_openings')
  await expect(table).toContainText(expected(results.distinct_openings.gazelle))
  await view.selectOption('development')
  await expect(table).toContainText(expected(results.development.page))
  await view.selectOption('test')
  await expect(table).toContainText(expected(results.test.page))
  await card.locator('summary').click()
  await expect(card.locator('details')).toContainText('from 18 to 55 of 88')
  await page.setViewportSize({ width: 320, height: 800 })
  expect(await card.evaluate((el) => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1)
  expect(writes).toEqual([])
})

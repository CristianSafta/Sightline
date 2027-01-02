import { expect, test, type Page } from '@playwright/test'
import type { Study, Catalog } from '../ui/api'
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
test('a failed refresh keeps review edits, and completion cannot replace an open report', async ({
  page,
  request,
}) => {
  const catalog: Catalog = await (await request.get('/api/catalog')).json()
  const initial: Study = await (await request.get('/api/studies/demo')).json()
  const [ready] = initial.runs
  const later = { ...ready, id: 'newer' }
  const loading = { ...later, status: 'running' as const, result: null, progress: 14 }
  let interrupt = false,
    complete = false
  let catalogRequests = 0
  await page.route('**/api/runs/active', (route) => {
    if (interrupt) return route.fulfill({ status: 503, json: { detail: 'Polling interrupted' } })
    return route.fulfill({ json: complete ? [] : [{ id: loading.id, status: 'running', progress: 67 }] })
  })
  await page.route('**/api/catalog', (route) => {
    catalogRequests++
    return route.fulfill({
      json: {
        ...catalog,
        studies: catalog.studies.map((s) =>
          s.id === 'demo' ? { ...s, runs: [complete ? later : loading, ready] } : s,
        ),
      },
    })
  })
  await page.route('**/api/studies/demo', (route) =>
    route.fulfill({
      json: {
        ...initial,
        reference_kind: 'review',
        reference: initial.windows.map(() => null),
        runs: [complete ? later : loading, ready],
      },
    }),
  )
  const packets: string[] = []
  page.on('request', (r) => {
    if (r.url().includes('/summary/')) packets.push(r.url().split('/').at(-1)!)
  })
  await page.goto('/#/study/demo')
  await button(page, 'Review labels').click()
  await page.keyboard.press('2')
  const draft = page.getByText('1 of 6 labelled')
  await expect(draft).toBeVisible()
  const beforePolling = catalogRequests
  interrupt = true
  await expect(page.getByText('Retry connection')).toBeVisible()
  await expect(draft).toBeVisible()
  interrupt = false
  await expect(page.getByText('Retry connection')).toHaveCount(0)
  await expect(page.locator('.job.running')).toContainText('67%')
  expect(catalogRequests).toBe(beforePolling)
  await expect(draft).toBeVisible()
  await page.keyboard.press('z')
  await expect(page.getByText('0 of 6 labelled')).toBeVisible()
  await button(page, 'Close dialog').click()
  await button(page, 'Export analysis').click()
  await button(page, 'Shelf report').click()
  await expect(button(page, 'Totals JSON')).toBeVisible()
  complete = true
  await expect(page.locator('.job.running')).toHaveCount(0)
  await expect(button(page, 'Totals JSON')).toBeVisible()
  expect(packets).toEqual([ready.id])
})

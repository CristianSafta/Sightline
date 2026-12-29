import { expect, test, type Page } from '@playwright/test'
import type { Study } from '../ui/api'

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const reviewHash = '#/study/demo?at=750'

async function openReview(page: Page) {
  const demo: Study = await (await page.request.get('/api/studies/demo')).json()
  const study: Study = {
    ...demo,
    runs: [],
    reference_kind: 'review',
    reference: demo.windows.map(() => null),
  }
  await page.route('**/api/studies/demo', (route) => route.fulfill({ json: study }))
  const dialogs: string[] = []
  page.on('dialog', async (dialog) => {
    dialogs.push(dialog.type())
    await dialog.dismiss()
  })
  await page.goto('/#/library')
  await expect(page.getByRole('heading', { name: 'Study library' })).toBeVisible()
  await page.evaluate((hash) => {
    window.location.hash = hash
  }, reviewHash)
  await button(page, 'Review labels').click()
  const advance = page.getByRole('checkbox', { name: 'Advance after each label' })
  await advance.uncheck()
  await page.keyboard.press('o')
  await expect(page.getByText('1 of 6 labelled')).toBeVisible()
  return { study, dialogs, advance, url: page.url() }
}

test('Back keeps the draft, focus and history until the reviewer discards', async ({ page }) => {
  const { advance, dialogs, url } = await openReview(page)
  await page.goBack()
  await expect(button(page, 'Keep editing')).toBeFocused()
  await expect(page).toHaveURL(url)
  await button(page, 'Keep editing').click()
  await expect(advance).toBeFocused()
  await expect(advance).not.toBeChecked()
  await expect(page.getByText('1 of 6 labelled')).toBeVisible()
  await page.goBack()
  await expect(button(page, 'Keep editing')).toBeFocused()
  await expect(page).toHaveURL(url)
  await button(page, 'Discard').click()
  await expect(page.getByRole('heading', { name: 'Study library' })).toBeVisible()
  await page.goForward()
  await expect(page).toHaveURL(url)
  await button(page, 'Review labels').click()
  await expect(page.getByText('0 of 6 labelled')).toBeVisible()
  expect(dialogs).toEqual([])
})

test('without the Navigation API, cancelled Back still preserves the previous route', async ({
  page,
}) => {
  await page.addInitScript(() => Object.defineProperty(window, 'navigation', { value: undefined }))
  const { dialogs, url } = await openReview(page)
  await page.goBack()
  await expect(button(page, 'Keep editing')).toBeFocused()
  await expect(page).toHaveURL(url)
  await button(page, 'Keep editing').click()
  await page.goBack()
  await expect(page).toHaveURL(url)
  await button(page, 'Discard').click()
  await expect(page.getByRole('heading', { name: 'Study library' })).toBeVisible()
  expect(dialogs).toEqual([])
})

test('hash changes share the close prompt, and Undo removes both guards', async ({ page }) => {
  const { dialogs, url } = await openReview(page)
  await button(page, 'Save labels').focus()
  await page.evaluate(() => {
    window.location.hash = '/study/demo?at=1500'
  })
  await expect(button(page, 'Keep editing')).toBeFocused()
  await expect(page).toHaveURL(url)
  await page.keyboard.press('Escape')
  await expect(button(page, 'Save labels')).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(button(page, 'Keep editing')).toBeFocused()
  await button(page, 'Keep editing').click()
  await expect(button(page, 'Save labels')).toBeFocused()
  await page.keyboard.press('z')
  await expect(page.getByText('0 of 6 labelled')).toBeVisible()
  await page.goBack()
  await expect(page.getByRole('heading', { name: 'Study library' })).toBeVisible()
  await page.reload()
  expect(dialogs).toEqual([])
})

test('failed saves still warn on reload and tab close, successful saves clear the warning', async ({
  page,
}) => {
  const { study, dialogs, url } = await openReview(page)
  let attempts = 0
  await page.route('**/api/studies/demo/reference', (route) => {
    const { values } = route.request().postDataJSON()
    if (++attempts === 1)
      return route.fulfill({ status: 503, json: { detail: 'Retry the review save' } })
    study.reference = values
    study.revision++
    return route.fulfill({ json: study })
  })
  await button(page, 'Save labels').click()
  await expect(page.getByText('Retry the review save')).toBeVisible()
  await page.evaluate(() => window.location.reload())
  await expect.poll(() => dialogs).toEqual(['beforeunload'])
  await expect(page.getByText('1 of 6 labelled')).toBeVisible()
  await page.close({ runBeforeUnload: true })
  await expect.poll(() => dialogs).toEqual(['beforeunload', 'beforeunload'])
  await expect(page).toHaveURL(url)
  await button(page, 'Save labels').click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await page.reload()
  await button(page, 'Review labels').click()
  await expect(page.getByText('1 of 6 labelled')).toBeVisible()
  expect(study.reference.filter(Boolean)).toEqual(['off'])
  expect(dialogs).toEqual(['beforeunload', 'beforeunload'])
})

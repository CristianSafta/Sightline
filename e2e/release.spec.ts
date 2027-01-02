import { expect, test } from '@playwright/test'

for (const action of ['seek', 'play'] as const) {
  test(`an early ${action} takes precedence over the report link's sample`, async ({ page }) => {
    let resume!: () => void
    const held = new Promise<void>((resolve) => (resume = resolve))
    await page.route('**/api/encounters/example/video.mp4', async (route) => {
      await held
      await route.continue()
    })
    await page.goto('/#/report/example?sample=1', { waitUntil: 'domcontentloaded' })
    const video = page.getByLabel('Shopper video', { exact: true })
    const third = page.getByRole('button', { name: /^Sample 3 at/ })
    try {
      await expect(video).toHaveJSProperty('readyState', 0)
      if (action === 'seek') await third.click()
      else await page.getByRole('button', { name: 'Play video', exact: true }).click()
    } finally {
      resume()
    }
    if (action === 'seek') {
      await expect(third).toHaveAttribute('aria-pressed', 'true')
      await expect(video).toHaveJSProperty('paused', true)
    } else {
      await expect
        .poll(() => video.evaluate((v: HTMLVideoElement) => !v.paused && v.currentTime > 0.25))
        .toBe(true)
    }
  })
}

test('opening Analyze again during startup keeps the in-flight request', async ({ page }) => {
  let ready!: () => void
  const release = new Promise<void>((resolve) => (ready = resolve))
  let calls = 0
  await page.route('**/api/capabilities', async (route) => {
    calls++
    await release
    await route.continue()
  })
  await page.goto('/')
  await expect.poll(() => calls).toBe(1)
  await page.getByRole('link', { name: 'Analyze', exact: true }).click()
  await expect(page).toHaveURL(/#\/analyze$/)
  ready()
  await expect(page.getByRole('heading', { name: 'Analyze a shopper video' })).toBeVisible()
  expect(calls).toBe(1)
})

test('the dashboard loads without study history or research bundles', async ({ page }) => {
  const paths: string[] = []
  page.on('request', (r) => paths.push(new URL(r.url()).pathname))
  await page.goto('/#/analyze')
  await expect(page.getByRole('heading', { name: 'Analyze a shopper video' })).toBeVisible()
  expect(paths).toContain('/api/capabilities')
  expect(paths).not.toContain('/api/catalog')
  expect(paths.some((p) => /\/assets\/(Experiments|Workspace|Shopper|Actions)-/.test(p))).toBe(false)
  await page.getByRole('link', { name: 'Experiments', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Experiments', exact: true })).toBeVisible()
  expect(paths.some((p) => p.startsWith('/assets/Experiments-'))).toBe(true)
  expect(paths).not.toContain('/api/catalog')
  await page.getByText('More experiments and research tools', { exact: true }).click()
  await page.getByRole('link', { name: 'Study library' }).click()
  await expect(page.getByRole('button', { name: 'Research tools' })).toBeVisible()
  await expect.poll(() => paths.includes('/api/catalog')).toBe(true)
})

test('a missing deferred view leaves navigation usable and never reloads automatically', async ({
  page,
}) => {
  await page.route('**/assets/Experiments-*.js', (route) => route.fulfill({ status: 404, body: '' }))
  await page.goto('/#/experiments')
  await expect(page.getByRole('button', { name: 'Reload Sightline' })).toBeVisible()
  await page.getByRole('link', { name: 'Analyze', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Analyze a shopper video' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Reload Sightline' })).toHaveCount(0)
})

test('Workspace sends only the approved connection revision and asks again after a conflict', async ({
  page,
}) => {
  let revision = 41
  const requests: unknown[] = []
  await page.route('**/api/catalog', async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...(await response.json()), astra: true } })
  })
  await page.route('**/api/openai/connection', (route) =>
    route.fulfill({ json: { source: 'session', revision } }),
  )
  await page.route('**/api/studies/demo/runs', (route) => {
    requests.push(route.request().postDataJSON())
    return route.fulfill({ status: 409, json: { detail: 'Approval expired' } })
  })
  await page.goto('/#/study/demo')
  await page.getByRole('button', { name: 'Run model' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByRole('button', { name: /GPT-6.3 Astra/ }).click()
  const approve = dialog.getByRole('checkbox', { name: /approve billing/ })
  const send = dialog.getByRole('button', { name: 'Send to Astra' })
  await expect(send).toBeDisabled()
  await approve.check()
  await expect(send).toBeEnabled()
  revision++
  await send.click()
  await expect(dialog).toContainText('Approval expired')
  await expect(approve).not.toBeChecked()
  await expect(send).toBeDisabled()
  expect(requests).toEqual([{ method: 'astra', consent: true, revision: 41 }])
  await approve.check()
  await send.click()
  await expect(dialog).toContainText('Approval expired')
  expect(requests).toEqual([41, 42].map((revision) => ({ method: 'astra', consent: true, revision })))
})

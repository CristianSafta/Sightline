import { expect, test } from '@playwright/test'
import { existsSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'

test('local experiments show decisions and separate controlled examples without a video bundle', async ({
  page,
}) => {
  const writes: string[] = []
  page.on('request', (r) => {
    if (!['GET', 'HEAD'].includes(r.method())) writes.push(r.url())
  })
  await page.goto('/#/experiments')
  const study = page.locator('.sl-benchmark')
  const click = (name: string) => study.getByRole('button', { name, exact: true }).click()
  await expect(study).toContainText('144 shopping videos')
  await expect(study.getByRole('link')).toHaveCount(0)
  await expect(study.getByRole('table', { name: 'Distinct opening frames' })).toContainText('0 / 120')
  await expect(study.locator('figcaption')).toContainText('Called offscreen')
  await click('Grips apple')
  await expect(study.locator('figcaption')).toContainText('Hit')
  await click('Grips orange')
  await expect(study.locator('figcaption')).toContainText('Miss')
  await click('PaGE')
  await expect(study.locator('.sl-arm')).toContainText('47 times')
  await study.locator('summary').click()
  await expect(study.getByRole('table', { name: 'Controlled opening hits' })).toContainText('104 scenes')
  await click('Gaze and reach')
  await expect(study).toContainText('37 / 60')
  await click('Every frame')
  await expect(study.getByRole('table')).toContainText('1183 / 2079')
  await expect(study.getByRole('table')).toContainText('25 / 50')
  await click('Frame selection')
  await study.getByRole('combobox', { name: 'Evidence' }).selectOption('repeated')
  await expect(study.locator('.sl-bench-bars')).toContainText('10 / 12')
  await click('Product tracking')
  await expect(study.getByRole('table', { name: 'Product review with five frames' })).toContainText(
    '42 / 48',
  )
  await expect(study.locator('video')).toHaveCount(0)
  await click('Whole clip')
  await expect(study.getByRole('table')).toContainText('68.8%')
  await click('Every frame')
  await expect(study.getByRole('table')).toContainText('69.7%')
  await expect(study.getByRole('table')).toContainText('31.3%')
  await expect(study.getByRole('table')).not.toContainText('Image center')
  await click('12 per clip')
  await study.getByRole('combobox').selectOption('multi_action')
  await expect(study.getByRole('table')).toContainText('71.8%')
  await page.setViewportSize({ width: 320, height: 800 })
  for (const name of [
    'First look',
    'Gaze and reach',
    'Whole clip',
    'Frame selection',
    'Product tracking',
  ]) {
    await click(name)
    if (name === 'Gaze and reach' || name === 'Whole clip') await click('Every frame')
    expect(await study.evaluate((e) => e.scrollWidth <= e.clientWidth + 1)).toBeTruthy()
  }
  expect(writes).toEqual([])
})

test('the optional frame inspector shows the selected evidence and the gaps between picks', async ({
  page,
}) => {
  const ids = ['0c83643175da', 'eb1d9ae0c3eb']
  const path = (id: string) => resolve('demo/shopbench/videos/' + id + '.mp4')
  test.skip(!ids.every((id) => existsSync(path(id))), 'ShopBench videos supplied separately')
  await page.route('**/api/capabilities', async (r) => {
    const response = await r.fetch()
    await r.fulfill({ json: { ...(await response.json()), shopbench: true } })
  })
  // Match the byte ranges served by the app's FileResponse so the decoder
  // can seek to the selected frame before the whole clip has downloaded.
  for (const id of ids) {
    const movie = readFileSync(path(id))
    await page.route('**/api/shopbench/videos/' + id + '.mp4', async (r) => {
      const range = /^bytes=(\d+)-(\d*)$/.exec(r.request().headers().range || '')
      const start = range ? Number(range[1]) : 0
      const end = Math.min(range?.[2] ? Number(range[2]) + 1 : movie.length, movie.length)
      await r.fulfill({
        status: range ? 206 : 200,
        contentType: 'video/mp4',
        headers: {
          'Accept-Ranges': 'bytes',
          ...(range ? { 'Content-Range': `bytes ${start}-${end - 1}/${movie.length}` } : {}),
        },
        body: movie.subarray(start, end),
      })
    })
  }
  await page.goto('/#/experiments')
  const study = page.locator('.sl-benchmark')
  const click = (name: string) => study.getByRole('button', { name, exact: true }).click()
  const frame = async (n: number) => {
    await expect(study.locator('.sl-clip-caption')).toContainText('Frame ' + n + ' ·')
    await expect
      .poll(() =>
        study
          .locator('video')
          .evaluate((v: HTMLVideoElement) =>
            v.seeking || v.readyState < 2 ? -1 : Math.floor(v.currentTime * 12),
          ),
      )
      .toBe(n)
  }
  await click('Frame selection')
  await frame(37)
  await expect(study.locator('.sl-clip-caption')).toContainText('Grip')
  await study.getByRole('combobox', { name: 'Selection', exact: true }).selectOption('even5')
  await click('4.08 s')
  await frame(49)
  await expect(study.locator('.sl-clip-caption')).toContainText('Clear of shelf')
  await study.getByRole('combobox', { name: 'Visit', exact: true }).selectOption(ids[1])
  await frame(0)
  await click('Next picture')
  await frame(1)
  await study.getByRole('combobox', { name: 'Selection', exact: true }).selectOption('even12')
  await expect(study.locator('.sl-clip-picks button')).toHaveCount(12)
  await study.locator('.sl-clip-picks button').last().click()
  await frame(79)
  await click('Product tracking')
  await frame(45)
  await expect(study.locator('.sl-clip-caption')).toContainText('Clear of shelf')
  await expect(study.getByRole('link', { name: 'Play this visit' })).toHaveAttribute(
    'href',
    '/api/shopbench/index.html?split=dev#' + ids[1],
  )
})

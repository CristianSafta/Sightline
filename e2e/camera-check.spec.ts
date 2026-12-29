import { expect, test, type Page, type Request } from '@playwright/test'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { strFromU8, unzipSync } from 'fflate'

const offline = process.env.SIGHTLINE_TEST_HTML
const cases = [
  { target: 'A1', choice: 'A1.head' },
  { target: 'B1', choice: 'unknown.unclear' },
  { target: 'unknown', choice: 'B1.eyes' },
  { target: 'off', choice: 'B1.head' },
  { target: 'off', choice: 'off' },
]
const privateText = /Private-camera-|Sentinel tea|Sentinel cocoa|\btargets?["']?\s*[:=]/i
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })

async function photos(page: Page) {
  const images = await page.evaluate((count) => {
    const canvas = document.createElement('canvas')
    canvas.width = 320
    canvas.height = 180
    const ctx = canvas.getContext('2d')!
    return Array.from({ length: count }, (_, i) => {
      ctx.fillStyle = '#365579'
      ctx.fillRect(0, 0, 320, 180)
      ctx.fillStyle = '#fcfcfc'
      ctx.fillRect(110, 12, 198, 150)
      ctx.fillStyle = '#01bcbc'
      ctx.fillRect(32, 34, 48, 43)
      ctx.fillStyle = '#2541bc'
      ctx.fillRect(120 + i * 24, 50, 10, 90)
      return canvas.toDataURL('image/png').split(',')[1]
    })
  }, cases.length)
  return images.map((data, i) => ({
    name: 'Private-camera-' + (i + 1) + '.png',
    mimeType: 'image/png',
    buffer: Buffer.from(data, 'base64'),
  }))
}

async function fitsDialog(page: Page) {
  const overflow = await page
    .getByRole('dialog')
    .evaluate((d) =>
      Math.max(
        ...[
          document.documentElement,
          d,
          ...d.querySelectorAll('.dialog-head,.dialog-body,.dialog-footer,.camera-rates,.batch-step'),
        ].map((e) => e.scrollWidth - e.clientWidth),
      ),
    )
  expect(overflow).toBeLessThanOrEqual(1)
}

async function download(page: Page, name: string) {
  const pending = page.waitForEvent('download')
  await button(page, name).click()
  const file = await pending
  return Buffer.concat(await (await file.createReadStream()).toArray())
}

async function lockTargets(page: Page, paste: boolean) {
  const dialog = page.getByRole('dialog', { name: 'Known targets' })
  const method = page.getByRole('combobox', { name: 'Estimator', exact: true })
  const target = (i: number) => page.getByLabel('Target for photo ' + (i + 1), { exact: true })
  const lock = button(page, 'Lock targets')
  await button(page, 'Enter targets').click()
  await expect(dialog).toBeVisible()
  if (offline) await expect(method).toHaveCount(0)
  else await method.selectOption('manual')
  await expect(target(0)).toHaveValue('')
  await target(0).selectOption('A1')
  await expect(lock).toBeDisabled()
  for (const i of cases.keys()) await target(i).selectOption('unknown')
  await expect(lock).toBeDisabled()
  if (paste) {
    await dialog.getByText('Paste target codes in photo order').click()
    const codes = dialog.getByRole('textbox')
    await codes.fill('a1, b1\nUNKNOWN off OFF')
    await button(page, 'Apply codes').click()
    await expect(codes).toHaveValue('')
    // A malformed replacement must leave the valid key intact and block locking.
    await codes.fill('off A2 B1 off A1')
    await expect(lock).toBeDisabled()
    await button(page, 'Apply codes').click()
    await expect(dialog.getByRole('alert')).toContainText('photo 2')
    await codes.clear()
  } else {
    // A changed grid invalidates even codes that exist in both layouts.
    await button(page, 'Back to shelf').click()
    const columns = page.getByRole('combobox', { name: 'Columns' })
    await columns.selectOption('2')
    await columns.selectOption('1')
    await button(page, 'Enter targets').click()
    for (const [i, item] of cases.entries()) {
      await expect(target(i)).toHaveValue('')
      await target(i).selectOption(item.target)
    }
  }
  for (const [i, item] of cases.entries()) await expect(target(i)).toHaveValue(item.target)
  await fitsDialog(page)
  await lock.click()
  await expect(button(page, 'Shelf corners')).toBeDisabled()
  if (!offline) {
    await expect(method).toHaveValue('manual')
    await expect(method).toBeDisabled()
  }
}

function readGuides(zip: Buffer) {
  const files = unzipSync(zip)
  const folders = cases.map((_, i) => 'p' + String(i + 1).padStart(3, '0'))
  expect(Object.keys(files).sort()).toEqual(
    ['README.txt', ...folders.flatMap((f) => [f + '/guide.png', f + '/task.txt'])].sort(),
  )
  expect(strFromU8(files['README.txt'])).not.toMatch(privateText)
  const prompts = new Set<string>()
  const replies = folders.map((folder, i) => {
    const text = strFromU8(files[folder + '/task.txt'])
    expect(text).not.toMatch(privateText)
    expect(text).toContain(cases[i].choice)
    const matches = [...text.matchAll(/^Set "check" to "([a-f0-9]{16})"\./gm)]
    expect(matches).toHaveLength(1)
    const check = matches[0][1]
    prompts.add(text.replace(check, ''))
    expect(files[folder + '/guide.png'].slice(0, 4)).toEqual(new Uint8Array([137, 80, 78, 71]))
    return { check, choice: cases[i].choice }
  })
  // Different intended targets must never change the instructions the reader sees.
  expect(prompts.size).toBe(1)
  expect(new Set(replies.map((r) => r.check)).size).toBe(cases.length)
  return replies.reverse()
}

async function importReplies(page: Page, replies: ReturnType<typeof readGuides>) {
  await page.getByLabel('Open replies').setInputFiles({
    name: 'answers.jsonl',
    mimeType: 'application/x-ndjson',
    buffer: Buffer.from(replies.map((r) => JSON.stringify(r)).join('\n')),
  })
  const n = replies.length
  await button(page, 'Import ' + n + (n === 1 ? ' answer' : ' answers')).click()
  const dialog = page.getByRole('dialog', { name: 'Camera check results' })
  await expect(dialog).toBeVisible()
  await expect(dialog.getByRole('region', { name: 'Local comparison' })).toHaveCount(0)
  await expect(
    dialog.getByRole('button', { name: /Save survey|Counts JSON|Compare surveys/ }),
  ).toHaveCount(0)
  await expect(dialog.getByRole('link', { name: /Compare surveys/ })).toHaveCount(0)
  await expect(dialog.getByLabel('Survey name')).toHaveCount(0)
  await fitsDialog(page)
}

async function checkExport(page: Page, pending: 0 | 1) {
  const file = await download(page, 'Check JSON')
  // The first import leaves only photo 1 (the correct A1 call) pending.
  const a1 = 1 - pending
  expect(file.toString()).not.toMatch(privateText)
  expect(JSON.parse(file.toString())).toEqual({
    schema: 'sightline-camera-check-v1',
    source: 'operator',
    rows: 2,
    cols: 1,
    method: 'manual',
    model: 'Manual import (unverified)',
    version: offline ? 'browser-v1 / photo-grid-v1' : 'photo-grid-v1',
    selection: { selected: 5, pending, duplicate: 0, different_size: 0, unreadable: 0 },
    score: {
      total: 5,
      pending,
      unscorable: 1,
      scorable: 3 + a1,
      correct: 1 + a1,
      wrong: 1,
      withheld: 1,
      falseShelf: 1,
      shelf: { scorable: 1 + a1, correct: a1, wrong: 0, withheld: 1 },
      outside: { scorable: 2, correct: 1, wrong: 1, withheld: 0 },
      zones: [
        { id: 'A1', intended: a1, predicted: a1, matched: a1, withheld: 0 },
        { id: 'B1', intended: 1, predicted: 1, matched: 0, withheld: 1 },
        { id: 'off', intended: 2, predicted: 1, matched: 1, withheld: 0 },
      ],
      matrix: {
        A1: { A1: a1, B1: 0, off: 0, unknown: 0 },
        B1: { A1: 0, B1: 0, off: 0, unknown: 1 },
        off: { A1: 0, B1: 1, off: 1, unknown: 0 },
      },
    },
  })
  return file
}

function checkRequests(posts: Request[], replies: ReturnType<typeof readGuides>) {
  const predictions = []
  let guides = 0
  for (const request of posts) {
    const body = request.postDataJSON()
    expect(request.postData()).not.toMatch(privateText)
    const { names = {}, ...geometry } = body.layout
    expect(names).toEqual({})
    expect(geometry).toEqual({ rows: 2, cols: 1, head: expect.any(Array), corners: expect.any(Array) })
    const guide = request.url().endsWith('/guide')
    expect(body).toEqual({
      image: expect.any(String),
      layout: body.layout,
      permission: true,
      ...(guide ? {} : { method: 'manual', consent: false, answer: expect.any(String) }),
    })
    if (guide) guides++
    else predictions.push(JSON.parse(body.answer))
  }
  if (offline) expect(posts).toEqual([])
  else {
    expect(guides).toBeGreaterThanOrEqual(cases.length)
    expect(predictions).toHaveLength(cases.length)
    expect(predictions).toEqual(expect.arrayContaining(replies))
  }
}

for (const width of [360, 1320]) {
  test(
    'camera check keeps targets local and scores reversed replies at ' + width + 'px',
    async ({ page, baseURL }) => {
      await page.setViewportSize({ width, height: width === 360 ? 740 : 900 })
      const posts: Request[] = []
      const problems: string[] = []
      page.on('pageerror', (e) => problems.push(e.message))
      // Stop any unexpected write, live inference or external request before it leaves the browser.
      await page.route(/^https?:/, (route) => {
        const r = route.request()
        const url = new URL(r.url())
        if (!offline && url.origin === baseURL) {
          if (r.method() === 'GET') return route.continue()
          if (
            r.method() === 'POST' &&
            !url.search &&
            (url.pathname === '/api/photos/guide' ||
              (url.pathname === '/api/photos/predict' &&
                r.postDataJSON().method === 'manual' &&
                r.postDataJSON().consent === false))
          ) {
            posts.push(r)
            return route.continue()
          }
        }
        problems.push(r.method() + ' ' + r.url())
        return route.abort()
      })
      if (offline) await page.context().setOffline(true)
      await page.goto((offline ? pathToFileURL(resolve(offline)).href : '/') + '#/photos')
      const b = (name: string) => button(page, name)
      const dialog = page.getByRole('dialog')
      await b('New photo survey').click()
      await page.getByLabel('Choose photos').setInputFiles(await photos(page))
      const mode = page.getByRole('checkbox', { name: 'Check this camera', exact: true })
      await expect(mode).not.toBeChecked()
      await mode.check()
      await expect(b('Set up check')).toBeDisabled()
      await page.getByRole('checkbox', { name: /permission to use/ }).check()
      await b('Set up check').click()
      await page.getByRole('combobox', { name: 'Rows' }).selectOption('2')
      await page.getByRole('combobox', { name: 'Columns' }).selectOption('1')
      await page.getByPlaceholder('Zone A1').fill('Sentinel tea')
      await page.getByPlaceholder('Zone B1').fill('Sentinel cocoa')
      await lockTargets(page, width === 360)
      expect(posts).toHaveLength(0)

      const current = page.getByLabel('Current photo', { exact: true })
      const approve = page.getByRole('checkbox', { name: /checked this shelf/ })
      for (const i of cases.keys()) {
        await expect(current).toHaveValue(String(i))
        await expect(approve).not.toBeChecked()
        await expect(b('Add to batch')).toBeDisabled()
        await approve.check()
        await b('Add to batch').click()
      }
      await b('Open batch · 5').click()
      const replies = readGuides(await download(page, 'Download guides ZIP'))
      await fitsDialog(page)
      // Only the false shelf call for photo 4 has arrived. One outside photo
      // and the unscored transition are still waiting, along with A1 and B1.
      await importReplies(page, replies.slice(1, 2))
      const coverage = dialog.getByRole('region', { name: 'Selection coverage' })
      await expect(dialog).toContainText('Scored 1 of 4 photos with known targets')
      await expect(coverage).toContainText('1 / 1 completed')
      await expect(coverage).toContainText('1 / 2 selected')
      await expect(coverage.getByText('No known target', { exact: true })).toBeVisible()
      const supplemental = await download(page, 'Coverage JSON')
      expect(supplemental.toString()).not.toMatch(privateText)
      const partial = JSON.parse((await download(page, 'Check JSON')).toString())
      expect(JSON.parse(supplemental.toString())).toEqual({
        schema: 'sightline-camera-coverage-v1',
        score: partial.score,
        selected_known: 4,
        selected_by_target: { A1: 1, B1: 1, off: 2, unknown: 1 },
        pending_by_target: { A1: 1, B1: 1, off: 1, unknown: 1 },
      })
      await b('Back to photos').click()
      await b('Open batch · 4').click()
      await importReplies(page, [replies[0], ...replies.slice(2, 4)])
      await expect(dialog).toContainText('1 pending')
      await expect(dialog).toContainText('1 photo had no scorable target')
      await checkExport(page, 1)
      await b('Back to photos').click()
      await b('Open batch · 1').click()
      await importReplies(page, replies.slice(4))
      await expect(coverage).toHaveCount(0)
      await expect(b('Coverage JSON')).toHaveCount(0)
      await expect(dialog).not.toContainText('1 pending')
      await expect(dialog.locator('.camera-rates')).toContainText(/False shelf calls\s*1 \/ 2/)
      // One intended and one assigned B1 look, but they come from different photos.
      // The B1 estimate for the unscored transition must not appear in either list.
      for (const [column, result, target] of [
        ['Intended', 'Photo 2 · Unknown', 'B1 · Sentinel cocoa'],
        ['Assigned', 'Photo 4 · B1 · Sentinel cocoa', 'Outside bay'],
      ]) {
        await b(column + ' · B1 · Sentinel cocoa · 1').click()
        await expect(dialog.getByAltText('Survey photo')).toBeVisible()
        await expect(dialog).toContainText(result)
        await expect(dialog).toContainText('Intended target · ' + target)
        await expect(b('View in survey')).toHaveCount(0)
        await fitsDialog(page)
        await b('Back to check').click()
      }
      const summary = await checkExport(page, 0)
      await b('Back to photos').click()
      await current.selectOption('4')
      await expect(dialog.locator('.photo-outcome')).toContainText('Outside bay')
      await expect(b('Remove estimate')).toHaveCount(0)
      await expect(b('Review counts')).toHaveCount(0)
      await expect(b('Enter targets')).toHaveCount(0)
      await fitsDialog(page)
      await b('Close dialog').click()
      await b('Discard check').click()
      await expect(dialog).toHaveCount(0)
      await page.getByLabel('Counts JSON file').setInputFiles({
        name: 'check.json',
        mimeType: 'application/json',
        buffer: summary,
      })
      await expect(dialog.getByRole('alert')).toContainText('fields and totals')
      await expect(dialog.locator('.photo-map')).toHaveCount(0)
      await b('Done').click()
      expect(problems).toEqual([])
      checkRequests(posts, replies)
    },
  )
}

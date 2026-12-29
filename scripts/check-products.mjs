/** Inspect the real RGB views, decisions, navigation and data downloads offline. */
import { chromium, expect } from '@playwright/test'
import assert from 'node:assert/strict'
import { existsSync, mkdirSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
const path = pathToFileURL(resolve(process.argv[2] ?? 'release/Sightline.html')).href
const output = process.argv[3] ?? '.local/products-qa'
mkdirSync(output, { recursive: true })
const read = (file) => JSON.parse(readFileSync('docs/' + file + '.json', 'utf8'))
const report = read('aisle-results')
const media = read('aisle-media')
const channel =
  process.env.PLAYWRIGHT_CHANNEL ??
  (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined)
const browser = await chromium.launch({ channel })
try {
  const page = await browser.newPage({
    offline: true,
    reducedMotion: 'reduce',
    viewport: { width: 1366, height: 900 },
  })
  page.setDefaultTimeout(10000)
  const issues = []
  page.on('pageerror', (err) => issues.push(err.message))
  page.on('request', (req) => {
    if (/^https?:/.test(req.url())) issues.push(req.url())
  })
  const button = (name) => page.getByRole('button', { name, exact: true })
  const link = (name) => page.getByRole('link', { name, exact: true })
  const number = page.getByLabel('Product picture')
  const reader = page.getByLabel('Local product reader')
  const truth = page.locator('.product-truth')
  const record = page.locator('.product-reading').first()
  const snap = async (name) => {
    expect(await page.evaluate(() => innerWidth === document.documentElement.scrollWidth)).toBeTruthy()
    await page.screenshot({ path: resolve(output, name + '.png'), fullPage: true })
  }
  const get = async (name) => {
    const [out] = await Promise.all([page.waitForEvent('download'), button(name).click()])
    return JSON.parse(readFileSync(await out.path(), 'utf8'))
  }
  await page.goto(path + '#/actions?study=transfer')
  await link('Compare products').click()
  await expect(number).toHaveValue('38')
  await expect(truth).toContainText('Strawberry')
  await expect(record).toContainText('99/100')
  await expect(record).toContainText('Shortlisted')
  await expect(page.locator('.product-ranking button[aria-current]')).toHaveCount(1)
  const input = page.locator('.product-frame img')
  await expect(input).toHaveJSProperty('naturalWidth', 89)
  await snap('products')
  assert.deepEqual(await get('Shelf results'), {
    study: report,
    media,
    followUp: read('aisle-encoder-results'),
  })
  await reader.selectOption('siglip2')
  await expect(page.locator('.product-shortlist').last()).toContainText('6/12 correct')
  await page
    .getByRole('group', { name: 'SigLIP 2 Large suggestions' })
    .getByRole('button', { name: /^Picture 20 / })
    .click()
  await expect(number).toHaveValue('20')
  await expect(truth).toContainText('Blackcurrant')
  await expect(page.locator('.product-gallery')).toBeInViewport()
  await button('The answer flips').click()
  await expect(record).toContainText('False match')
  await button('Centred').click()
  await expect(record).toContainText('Unclear')
  await expect(record).toContainText('55/100')
  await page.reload()
  await expect(number).toHaveValue('25')
  await expect(reader).toHaveValue('siglip2')
  await expect(button('Centred')).toHaveAttribute('aria-pressed', 'true')
  await button('Test yourself').click()
  await expect(number).toHaveValue('26')
  await expect(
    page.locator('.product-summary,.product-window,.product-reading,.product-truth'),
  ).toHaveCount(0)
  await expect(page.locator('.product-pictures img')).toHaveCount(5)
  await button('A').click()
  await expect(truth).toContainText('You chose A')
  await expect(truth).toContainText('Listed as A')
  await button('Next practice case').click()
  await expect(truth).toHaveCount(0)
  await button('Neither').click()
  await expect(truth).toContainText('You chose Neither')
  await button('Shifted').click()
  await expect(truth).toHaveCount(0)
  await button('End practice').click()
  await expect(truth).toBeVisible()
  await reader.selectOption('plain')
  const verifyPixels = async (only) => {
    const observed = await page.locator('.product-pictures').evaluate(async (root) => {
      const imgs = [...root.querySelectorAll('img')]
      await Promise.all(imgs.map((i) => i.decode()))
      const rect = (q) => root.querySelector(q)?.getBoundingClientRect()
      const canvas = rect('.product-frame')
      const box = rect('.product-window') ?? canvas
      const img = rect('.product-frame img')
      const unit = imgs[0].naturalWidth / img.width
      return {
        widths: imgs.map((i) => i.naturalWidth),
        x: Math.round((box.left - img.left) * unit),
        w: Math.round(box.width * unit),
        h: Math.round(box.height * unit),
        spill: document.documentElement.scrollWidth - innerWidth,
      }
    })
    const i = Number(await number.inputValue()) - 1
    const c = report.order.plan.cases[i]
    const chosen = (await button('Shifted').getAttribute('aria-pressed')) === 'true'
    assert.deepEqual(
      observed,
      {
        widths: [
          c.box[2] + 2 * media[i].margin,
          ...c.options.flatMap((k) => report.order.plan.references[k].map((x) => x.box[2])),
        ],
        x: media[i].margin + (chosen ? c.dx : 0),
        w: c.box[2],
        h: c.box[3],
        spill: 0,
      },
      'Bad displayed crop for ' + (i + 1) + ' / cropped=' + only,
    )
    await expect(page.locator('.product-window')).toHaveCount(only ? 0 : 1)
  }
  for (const width of [1366, 820, 390, 320]) {
    await page.setViewportSize({ width, height: 900 })
    for (const i of width === 1366 ? report.rows.map((r) => r.index + 1) : [15, 20, 25, 35, 38, 45]) {
      await number.selectOption(String(i))
      await verifyPixels(false)
      await button('Crop only').click()
      await verifyPixels(true)
      await button('Centred').click()
      await verifyPixels(true)
      await button('Show context').click()
      await verifyPixels(false)
      await button('Shifted').click()
    }
    await button('Raspberry or strawberry?').click()
    await expect(page.locator('.product-frame')).toBeInViewport()
    await snap('products-' + width)
    await button('Phone · 96').click()
    await expect(number).toHaveValue('88')
    await expect(record).toContainText('97/100')
    await expect(link('See original photo on GitHub')).toHaveAttribute(
      'href',
      /Medium-Fat-Milk_019.jpg$/,
    )
    await snap('phone-' + width)
    await button('Blurred carton').click()
    await expect(number).toHaveValue('61')
    await expect(record).toContainText('Unclear')
    await button('Shelf · 48').click()
  }
  await button('Phone · 96').click()
  assert.deepEqual(await get('Phone results'), {
    study: read('cartons-results'),
    textControl: read('carton-ocr-results'),
  })
  await number.selectOption('96')
  await button('Next product').click()
  await expect(number).toHaveValue('1')
  await button('Previous product').click()
  await expect(number).toHaveValue('96')
  await link('Find a real can').click()
  await link('Compare products').click()
  await expect(number).toHaveValue('38')
  expect(issues).toEqual([])
  console.log(
    'PASS: 96 shelf windows with and without context, four widths, shortlist, blind answers, deep links, phone decisions, all downloads and zero network requests.',
  )
} finally {
  await browser.close()
}

import { test, expect, type Page } from '@playwright/test'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { readFileSync } from 'node:fs'

const offline = process.env.SIGHTLINE_TEST_HTML
const base = (offline ? pathToFileURL(resolve(offline)).href : '/') + '#/shopper'
const url = base + '?view=evidence&study=shelf'
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
test.beforeEach(async ({ page }) => {
  test.setTimeout(90000)
  if (offline) await page.context().setOffline(true)
})

test('The same blue slot stays visible while an item leaves', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto(base)
  await page.locator('a.sh-real-store').click()
  await expect(page).toHaveURL(/#\/shopper\?view=evidence&study=shelf$/)
  const code = page.locator('.sr-code b')
  const scale = page.locator('.sr-load strong')
  const clock = page.locator('.sr-stamp')
  await expect(code).toHaveText('NY')
  await expect(clock).toHaveText(['8.0 s', '11.9 s'])
  await expect(scale).toHaveText('−111.1 g')
  await expect(page.locator('.sr-levels b')).toHaveText(['1191.5 g', '1080.4 g'])
  await button(page, 'Show the middle pictures').press('Enter')
  await expect(button(page, 'All five')).toBeFocused()
  await expect(code).toHaveText('OY')
  await expect(clock).toHaveText('10.0 s')
  await expect(page.locator('.sr-rail small')).toHaveText([
    '8.0 s',
    '9.1 s',
    '9.6 s',
    '10.0 s',
    '11.9 s',
  ])
  await button(page, 'Picture 3 at 9.6 s').press('Space')
  await expect(clock).toHaveText('9.6 s')
  await expect(page.locator('.sr-main img')).toHaveAttribute('alt', /over the lip/)
  await page.getByText('Check the measurements', { exact: true }).click()
  await expect(page.locator('.sr-plates span')).toHaveCount(12)
  await expect(page.locator('.sr-plates span[data-slot="true"]')).toContainText('−111.1 g')
  await button(page, 'Earlier interval').click()
  await expect(clock).toHaveText('4.0 s')
  await expect(code).toHaveText('NY')
  await expect(scale).toHaveText('−0.2 g')
  await button(page, 'First and last').click()
  await expect(clock).toHaveText(['2.0 s', '5.9 s'])
  await expect(code).toHaveText('NY')
  await button(page, 'Visit').click()
  await expect(clock).toHaveText(['8.0 s', '11.9 s'])
  await expect(scale).toHaveText('−111.1 g')
  await page.locator('.sr-method summary').click()
  await expect(page.locator('.sr-method pre')).toContainText('Reply with just the two letters')
  const done = page.waitForEvent('download')
  await button(page, 'Study data').click()
  const file = await done
  expect(file.suggestedFilename()).toBe('Sightline-shelf-scale.json')
  expect(JSON.parse(readFileSync(await file.path(), 'utf8'))).toEqual(
    JSON.parse(readFileSync('docs/shelf-scale.json', 'utf8')),
  )
  expect(errors).toEqual([])
})

test('Studies and both choices fit the replay on phone and desktop', async ({ page }) => {
  await page.goto(url)
  await expect(page.locator('.sr-code b')).toHaveText('NY')
  await page.locator('.sr-method summary').click()
  await page.locator('.sr-load summary').click()
  for (const mode of ['First and last', 'All five']) {
    await button(page, mode).click()
    for (const width of [1280, 1190, 1101, 1050, 860, 746, 680, 480, 390, 320]) {
      await page.setViewportSize({ width, height: 860 })
      const fits = await page.evaluate(async () => {
        await document.fonts.ready
        const tabs = document.querySelector('.ec-tabs')!.getBoundingClientRect()
        return {
          page: document.documentElement.scrollWidth <= innerWidth,
          tabs: Array.from(document.querySelectorAll('.ec-tabs a')).every(
            (a) =>
              a.getBoundingClientRect().bottom <= tabs.bottom + 1 && a.scrollWidth <= a.clientWidth + 1,
          ),
          title: document.querySelector('.sr-heading')!.getBoundingClientRect().top >= tabs.bottom,
          choices: Array.from(document.querySelectorAll('.sr-study .sh-choices button')).every(
            (b) => b.scrollWidth <= b.clientWidth + 1,
          ),
        }
      })
      expect(fits, mode + ' at ' + width).toEqual({ page: true, tabs: true, title: true, choices: true })
    }
  }
})

test('A damaged middle picture blocks both answers until the five files verify', async ({ page }) => {
  await page.addInitScript((size) => {
    const original = Blob.prototype.arrayBuffer
    Blob.prototype.arrayBuffer = async function () {
      const data = await original.call(this)
      if (this.size === size && !document.documentElement.hasAttribute('data-retry')) {
        new Uint8Array(data)[32] ^= 1
      }
      return data
    }
  }, readFileSync('demo/shelf-scale/snack-09600.png').length)
  await page.goto(url)
  await expect(page.locator('.sr-status[role=alert]')).toContainText('could not be verified')
  await expect(page.locator('.sr-result, .sr-film')).toHaveCount(0)
  await page.evaluate(() => document.documentElement.setAttribute('data-retry', ''))
  await button(page, 'Retry pictures').click()
  await expect(page.locator('.sr-code b')).toHaveText('NY')
  await button(page, 'All five').click()
  await expect(page.locator('.sr-code b')).toHaveText('OY')
})

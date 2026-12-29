import { expect, test } from '@playwright/test'

test('blind reads return focus to the question and show the next photo on a small screen', async ({
  page,
  request,
}) => {
  await page.setViewportSize({ width: 320, height: 568 })
  const { layout } = await (await request.get('/api/studies/demo')).json()
  const estimate = { zone: 'A1', reason: 'Synthetic fixture' }
  const photos = Array.from({ length: 12 }, (_, i) => ({
    sid: 'demo',
    title: 'Fixture',
    ms: i * 200,
    head: layout.head,
    asset: '/api/media/scene/frame.webp?sample=' + i,
    reference: 'A1',
    photo: estimate,
    gaze: estimate,
    video: estimate,
  }))
  await page.route('**/api/photo-study', (route) => route.fulfill({ json: { layout, photos } }))
  await page.goto('/#/photos/blind')
  const guess = page.getByRole('button', { name: /A1 · Apples/ })
  await guess.press('Enter')
  await expect(page.getByRole('heading', { name: 'Compare estimates' })).toBeFocused()
  await page.keyboard.press('Tab')
  await expect(page.getByRole('button', { name: /Astra · photo/ })).toBeFocused()
  await page.getByRole('button', { name: 'Next photo' }).press('Enter')
  const question = page.getByRole('heading', { name: 'Where is the shopper looking?' })
  await expect(question).toBeFocused()
  await expect(question).toBeInViewport()
  await expect(page.getByRole('img', { name: /Synthetic shopper/ })).toBeInViewport({ ratio: 0.99 })
  await expect(page.getByRole('button', { name: 'Open photo 3' })).toHaveAttribute(
    'aria-pressed',
    'true',
  )
  await page.keyboard.press('Tab')
  await expect(guess).toBeFocused()
  await page.getByRole('button', { name: 'Reveal without guessing' }).click()
  await page.getByRole('button', { name: 'Next photo' }).click()
  await expect(question).toBeFocused()
  await expect(page.getByRole('img', { name: /Synthetic shopper/ })).toBeInViewport({ ratio: 0.99 })
})

test('paired timeline has one tab stop and supports the navigation keys', async ({ page }) => {
  await page.goto('/#/swap')
  const track = page.getByRole('toolbar', { name: 'Paired samples' })
  const samples = track.getByRole('button')
  await expect(track.locator('[tabindex="0"]')).toHaveCount(1)
  await page.getByRole('button', { name: 'Next change' }).focus()
  await page.keyboard.press('Tab')
  await expect(samples.first()).toBeFocused()
  await page.keyboard.press('ArrowRight')
  await expect(samples.nth(1)).toBeFocused()
  await expect(samples.nth(1)).toHaveAttribute('aria-current', 'time')
  await expect(page.locator('.pair-state')).toHaveText('Transition')
  await page.keyboard.press('Tab')
  await expect(track.locator(':focus')).toHaveCount(0)
  await page.keyboard.press('Shift+Tab')
  await expect(samples.nth(1)).toBeFocused()
  await page.keyboard.press('End')
  await expect(samples.last()).toBeFocused()
  await page.keyboard.press('ArrowRight')
  await expect(samples.last()).toBeFocused()
  await page.keyboard.press('Home')
  await expect(samples.first()).toBeFocused()
  await page.keyboard.press('ArrowLeft')
  await expect(samples.first()).toBeFocused()
})

test('the diagnostics table can be explored horizontally with the keyboard', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 568 })
  await page.goto('/#/benchmark')
  await page.getByRole('button', { name: 'Gaze-LLE diagnostics' }).click()
  const grid = page.getByRole('combobox', { name: 'Grid size' })
  await grid.selectOption({ label: '4 × 4 grid' })
  const matrix = page.getByRole('region', { name: 'Where the model gets confused' })
  await expect(matrix.getByRole('rowheader', { name: 'A1' })).toBeVisible()
  await expect(matrix.getByRole('cell', { name: /^0 of \d+ images$/ }).first()).toBeVisible()
  await grid.focus()
  await page.keyboard.press('Tab')
  await expect(matrix).toBeFocused()
  await page.keyboard.press('ArrowRight')
  await expect.poll(() => matrix.evaluate((el) => el.scrollLeft)).toBeGreaterThan(0)
  await page.keyboard.press('ArrowDown')
  await expect.poll(() => matrix.evaluate((el) => el.scrollTop)).toBeGreaterThan(0)
  await page.keyboard.press('Tab')
  const slider = page.getByRole('slider', { name: 'Evidence threshold' })
  await expect(slider).toBeFocused()
  await slider.fill('5')
  await expect(slider).toHaveAttribute('aria-valuetext', '0.4')
})

test('shelf bias labels have readable contrast at every method setting', async ({ page }) => {
  await page.goto('/#/benchmark')
  await page.getByRole('button', { name: 'Shelf bias' }).click()
  const method = page.getByRole('combobox', { name: 'Estimation method' })
  const tiles = page.locator('.bias-cells button')
  await expect(tiles).toHaveCount(12)
  for (const choice of ['astra', 'gaze', 'cascade', 'agreement']) {
    await method.selectOption(choice)
    const minimum = await tiles.evaluateAll((buttons) => {
      function luminance(color: string) {
        const [r, g, b, opacity = 1] = color.match(/[\d.]+/g)!.map(Number)
        const linear = (channel: number) => {
          const v = (channel / 255) * opacity + (1 - opacity)
          return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4
        }
        return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)
      }
      return Math.min(
        ...buttons.map((button) => {
          const ink = luminance(getComputedStyle(button.querySelector('span')!).color)
          const fill = luminance(getComputedStyle(button).backgroundColor)
          return (Math.max(ink, fill) + 0.05) / (Math.min(ink, fill) + 0.05)
        }),
      )
    })
    expect(minimum, choice).toBeGreaterThanOrEqual(4.5)
  }
})

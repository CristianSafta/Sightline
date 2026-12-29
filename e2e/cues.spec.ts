/** Synthetic, throwaway fixtures only. No pilot export or model calls are made. */
import { expect, test } from '@playwright/test'
import { readFileSync } from 'node:fs'
const headers = { 'X-Sightline': '1' }
const targets = ['B2', 'off', 'B2', 'B3', 'A1', 'off', 'B2', 'B1']
function review(n: number, override = {}) {
  const reference = targets.flatMap((t) => ['unknown', t, t, t, t])
  reference[1] = 'unknown'
  reference[n] = 'unknown'
  return {
    name: 'local-only-' + n + '.json',
    mimeType: 'application/json',
    buffer: Buffer.from(
      JSON.stringify({
        schema: 'sightline-cues/1',
        cohort: 'held-out',
        participant: 'p05',
        condition: 'occlusion',
        order: 2,
        seed: 261225,
        rows: 2,
        cols: 3,
        duration_ms: 20000,
        step_ms: 500,
        targets,
        cue_ms: targets.map((_, i) => 2500 * i),
        hold_ms: targets.map((_, i) => 2500 * i + 515),
        end_ms: 20010,
        reviewed: true,
        reference,
        ...override,
      }),
    ),
  }
}

test('preview two local cue files, exclude disagreements, confirm and save only labels and aggregate checks', async ({
  page,
  request,
}) => {
  const upload = await request.post('/api/uploads', {
    headers,
    multipart: {
      file: { name: 'synthetic.mp4', mimeType: 'video/mp4', buffer: readFileSync('demo/scene.mp4') },
    },
  })
  expect(upload.status()).toBe(201)
  const media = await upload.json()
  expect(media.duration_ms).toBe(20000)
  const data = {
    title: 'Cue review browser fixture',
    media_id: media.id,
    layout: {
      rows: 2,
      cols: 3,
      names: { A1: 'Apple' },
      head: [0.1, 0.1, 0.3, 0.35],
      corners: [
        [0.4, 0],
        [1, 0],
        [1, 1],
        [0.4, 1],
      ],
    },
  }
  const study = await request.post('/api/studies', { headers, data })
  expect(study.status()).toBe(201)
  const key = (await study.json()).id
  const path = '/api/studies/' + key
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  const dialog = page.getByRole('dialog')
  try {
    await page.goto('/#/study/' + key)
    await button('Review labels').click()
    const file = page.getByLabel('Cue review files')
    await file.setInputFiles(review(3, { end_ms: 20126 }))
    await expect(dialog.getByRole('alert')).toContainText('125 ms')
    await file.setInputFiles([review(3), review(7, { end_ms: 20011 })])
    await expect(dialog.getByRole('alert')).toContainText('same timed attempt')
    await file.setInputFiles([review(3), review(7)])
    await expect(dialog).toContainText('Held out · p05 · Clip 2 · occlusion')
    await expect(dialog).toContainText('29 of 32 hold windows')
    await expect(dialog).toContainText('Two reviews agreed on 30 of 32 holds')
    await expect(dialog).toContainText('The review could not confirm this hold')
    await expect(dialog.getByRole('button', { name: /Inspect disputed interval/ })).toHaveCount(2)
    await expect(button('Save labels')).toBeDisabled()
    await page.keyboard.press('1')
    await expect(dialog).toContainText('Sample 4 / 40')
    await expect(dialog.locator('.choices button:not([disabled])')).toHaveCount(1)
    for (const width of [320, 375, 580, 715, 810, 1024, 1280]) {
      await page.setViewportSize({ width, height: 820 })
      expect(await dialog.evaluate((d) => d.scrollWidth - d.clientWidth)).toBeLessThanOrEqual(1)
    }
    await button('Remove preview').click()
    await expect(dialog).toContainText('0 of 40 labelled')
    await expect(button('Load timed review')).toBeFocused()
    await file.setInputFiles([review(3), review(7)])
    const agree = dialog.getByRole('checkbox', { name: /I checked this clip/ })
    await agree.check()
    await expect(button('Save labels')).toBeEnabled()
    await button('Previous interval').click()
    await button('Set unknown').click()
    await expect(agree).not.toBeChecked()
    await expect(dialog).toContainText('28 of 32 hold windows')
    await button('Undo').click()
    await expect(dialog).toContainText('29 of 32 hold windows')
    await agree.check()
    expect((await (await request.get(path)).json()).revision).toBe(0)
    await button('Save labels').click()
    await expect(dialog).toHaveCount(0)
    const saved = await (await request.get(path)).json()
    expect(saved.revision).toBe(1)
    expect(saved.cue_review).toMatchObject({
      reviews: 2,
      disputed: 2,
      agreed_held: 29,
      agreed_unknown: 1,
      scorable: 29,
    })
    expect(saved.reference.filter((v: string) => v === 'unknown')).toHaveLength(11)
    expect(JSON.stringify(saved)).not.toMatch(/participant|cue_ms|hold_ms|local-only|targets|seed/)
    await button('Review labels').click()
    await expect(dialog).toContainText('Timed review')
    await expect(button('Load timed review')).toHaveCount(0)
    await page.keyboard.press('1')
    await expect(dialog).toContainText('Labels have changed since import')
    await page.keyboard.press('Escape')
    await button('Discard').click()
  } finally {
    await page.goto('about:blank')
    await request.delete(path, { headers })
  }
})

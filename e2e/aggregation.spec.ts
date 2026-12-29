import { expect, test, type Page } from '@playwright/test'

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })

test('reuse one shelf, combine separate recordings and keep the totals', async ({ page, request }) => {
  const headers = { 'X-Sightline': '1' }
  const ids: string[] = []
  let savedId = ''
  await page.goto('/#/study/demo')
  await expect(page.getByText('Attention by zone')).toBeVisible()
  try {
    for (const [i, media] of ['scene', 'rotation'].entries()) {
      await button(page, 'New analysis').click()
      const buffer = await (await request.get('/api/media/' + media + '/video.mp4')).body()
      await page
        .locator('input[type=file]')
        .setInputFiles({ name: 'Shelf_' + i + '.mp4', mimeType: 'video/mp4', buffer })
      await page.getByRole('checkbox', { name: /permission to use/ }).check()
      await button(page, 'Prepare clip').click()
      await expect(page.getByLabel('Study title')).toHaveValue('Shelf ' + i)
      if (i === 0) {
        await page.getByPlaceholder('Zone A1').fill('Mango')
        await button(page, 'Top left').press('ArrowRight')
      } else {
        await page.getByLabel(/Reuse shelf grid/).selectOption({ label: 'Shelf 0 · 2 × 3' })
        await expect(page.getByPlaceholder('Zone A1')).toHaveValue('Mango')
      }
      await button(page, 'Mark shopper').click()
      if (i === 1) await button(page, 'Head box top left').press('ArrowDown')
      await page.getByRole('checkbox', { name: /checked the shelf/ }).check()
      await button(page, 'Save and choose model').click()
      await expect(page.getByText('Run analysis')).toBeVisible()
      const sid = page.url().split('/').pop()!
      ids.push(sid)
      await page.getByText('Import JSON', { exact: true }).click()
      await page.getByText('View prompt').click()
      const check = (await page.getByLabel('Handoff prompt').inputValue()).match(
        /"check" to "([a-f0-9]{16})"/,
      )?.[1]
      expect(check).toHaveLength(16)
      await page.getByLabel('Paste JSON answer').fill(
        JSON.stringify({
          check,
          samples: {
            250: 'A1.head',
            750: 'A1.eyes',
            1250: 'A2.eyes',
            1750: 'unknown.moving',
            2250: 'off',
            2750: i === 1 ? 'off' : 'A3.eyes',
          },
        }),
      )
      await button(page, 'Validate and import').click()
      await expect(page.getByText('Attention by zone')).toBeVisible()
    }
    await button(page, 'Export analysis').click()
    await button(page, 'Shelf report').click()
    const modal = page.getByRole('dialog')
    await modal.getByRole('checkbox', { name: /Shelf 0/ }).check()
    await expect(modal).toContainText('2 clips · 6.00s')
    await expect(button(page, 'Totals JSON')).toBeDisabled()
    const attest = modal.getByRole('checkbox', { name: /different time periods/ })
    await attest.check()
    const title = modal.getByRole('textbox', { name: 'Report name' })
    await title.fill('Combined shelf')
    const attempts: { save_id: string; reviewed: string; runs: string[] }[] = []
    const update = async (revision: number, label: string) => {
      const result = await request.put('/api/studies/' + ids[0] + '/reference', {
        headers,
        data: { revision, values: [label, ...Array(5).fill(null)] },
      })
      expect(result.status()).toBe(200)
    }
    // Another reviewer labels a sample after the operator saw the preview.
    await update(0, 'A1')
    await page.route('**/api/reports', async (route) => {
      if (route.request().method() !== 'POST') return route.continue()
      attempts.push(route.request().postDataJSON())
      const response = await route.fetch()
      if (attempts.length === 2) {
        expect(response.status()).toBe(201)
        savedId = (await response.json()).id
        return route.abort() // The database committed but the receipt did not arrive.
      }
      return route.fulfill({ response })
    })
    const save = button(page, 'Save report')
    await save.click()
    await expect(modal.getByRole('alert')).toContainText('report changed')
    await expect(save).toBeDisabled()
    await expect(button(page, 'Totals JSON')).toBeDisabled()
    expect(await (await request.get('/api/reports')).json()).toEqual([])
    await button(page, 'Refresh totals').click()
    await expect(modal).toContainText('1 of 1 scorable samples answered, 1 correct')
    await expect(title).toHaveValue('Combined shelf')
    await expect(attest).not.toBeChecked()
    await expect(save).toBeDisabled()
    await attest.check()
    await save.click()
    await expect(modal.getByRole('alert')).toContainText('Save unconfirmed')
    expect(savedId).toBeTruthy()
    await update(1, 'off')
    await save.click()
    await expect(modal).toContainText('Saved to')
    expect(attempts).toHaveLength(3)
    expect(attempts[1]).toEqual(attempts[2])
    expect(attempts[0].reviewed).not.toBe(attempts[1].reviewed)
    expect(attempts[0].save_id).not.toBe(attempts[1].save_id)
    const rows = await (await request.get('/api/reports')).json()
    expect(rows).toHaveLength(1)
    const [saved] = rows
    expect(saved.id).toEqual(savedId)
    expect(saved.id).toEqual(attempts[1].save_id)
    const download = page.waitForEvent('download')
    await button(page, 'Totals JSON').click()
    const data = Buffer.concat(await (await (await download).createReadStream()).toArray()).toString()
    expect(data).toBe(JSON.stringify(saved.report, null, 2))
    expect(data).not.toMatch(/save_id|reviewed|runs/)
    expect(saved.report).toMatchObject({
      correct: 1,
      scored: 1,
      duration_ms: 6000,
      unknown_ms: 1000,
      on_shelf_ms: 3500,
      off_ms: 1500,
      source: 'manual',
    })
    expect(saved.report.zones[0]).toMatchObject({ clips: 2, duration_ms: 2000, name: 'Mango' })
    for (const sid of ids) expect(JSON.stringify(saved.report)).not.toContain(sid)
    for (const sid of ids)
      expect((await request.delete('/api/studies/' + sid, { headers })).ok()).toBe(true)
    ids.length = 0
    await page.goto('/#/library')
    await page.reload()
    await page.getByText('Combined shelf').click()
    await expect(modal).toContainText('2 clips · 6.00s')
    await expect(modal.getByRole('row', { name: /Mango/ })).toContainText('2 / 2')
  } finally {
    if (savedId) await request.delete('/api/reports/' + savedId, { headers })
    for (const sid of ids) await request.delete('/api/studies/' + sid, { headers })
  }
})

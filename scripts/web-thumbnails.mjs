/** Derive small strip previews from the synthetic originals during a site build.
 * Never pass a preview through the guide path or include an operator's files.
 */
import { chromium } from '@playwright/test'
import { existsSync } from 'node:fs'
import assert from 'node:assert/strict'

const photos = JSON.parse((await process.stdin.toArray()).join(''))
assert.equal(photos.length, 12)
const browser = await chromium.launch({
  channel:
    process.env.PLAYWRIGHT_CHANNEL ??
    (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined),
})
try {
  const context = await browser.newContext({ offline: true })
  const page = await context.newPage()
  const thumbs = await page.evaluate(async (photos) => {
    const canvas = document.createElement('canvas')
    canvas.width = 240
    canvas.height = 135
    const c = canvas.getContext('2d', { alpha: false })
    c.imageSmoothingQuality = 'high'
    const previews = []
    for (const data of photos) {
      const image = new Image()
      image.src = 'data:image/jpeg;base64,' + data
      await image.decode()
      if (image.naturalWidth * 9 !== image.naturalHeight * 16)
        throw Error('Unexpected sample aspect ratio')
      c.drawImage(image, 0, 0, 240, 135)
      previews.push(canvas.toDataURL('image/webp', 0.77))
    }
    return previews
  }, photos)
  assert.ok(thumbs.every((t) => t.startsWith('data:image/webp;base64,')))
  process.stdout.write(JSON.stringify(thumbs.map((t) => t.split(',')[1])))
} finally {
  await browser.close()
}

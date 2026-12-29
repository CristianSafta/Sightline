/** Execute the same photo entry point as the React app on local fixture files. */
import { chromium } from '@playwright/test'
import { build } from 'vite'
import { existsSync, readFileSync, writeFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import { resolve } from 'node:path'
import assert from 'node:assert/strict'
const base = resolve(process.argv[2])
const channel =
  process.env.PLAYWRIGHT_CHANNEL ??
  (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined)
const bundle = await build({
  configFile: false,
  logLevel: 'error',
  build: {
    lib: { entry: resolve('ui/photo.ts'), name: 'PhotoModule', formats: ['iife'] },
    write: false,
  },
})
const script = (Array.isArray(bundle) ? bundle : [bundle])[0].output.find(
  (o) => o.type === 'chunk' && o.isEntry,
)
const html = resolve(base, 'test.html')
writeFileSync(html, '<!DOCTYPE html><title>Photo normalization</title>')
const browser = await chromium.launch({ channel })
try {
  const page = await browser.newPage({ offline: true })
  await page.goto(pathToFileURL(html).href)
  await page.addScriptTag({ content: script.code })
  for (let i = 1; i <= 60; i++) {
    const source = readFileSync(resolve(base, i + '.src')).toString('base64')
    const data = await page.evaluate(async (text) => {
      const raw = Uint8Array.from(atob(text), (ch) => ch.charCodeAt(0))
      const type = raw[0] === 137 ? 'image/png' : 'image/jpeg'
      return PhotoModule.prepareShot(new File([raw], 'input', { type }))
    }, source)
    assert.deepEqual([data.width, data.height], [1280, 720])
    writeFileSync(resolve(base, i + '.jpg'), Buffer.from(data.image, 'base64'))
  }
  writeFileSync(resolve(base, 'version.txt'), browser.version())
} finally {
  await browser.close()
}

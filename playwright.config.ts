import { defineConfig } from '@playwright/test'
import { existsSync } from 'node:fs'
const python =
  process.env.SIGHTLINE_TEST_PYTHON ??
  (process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python')
const port = Number(process.env.SIGHTLINE_TEST_PORT ?? 18918)
if (!Number.isInteger(port) || port < 1024 || port > 65535) throw Error('Invalid local test port')
const baseURL = 'http://127.0.0.1:' + port
const channel =
  process.env.PLAYWRIGHT_CHANNEL ??
  (existsSync('C:/Program Files/Google/Chrome/Application/chrome.exe') ? 'chrome' : undefined)
export default defineConfig({
  testDir: 'e2e',
  workers: 1,
  timeout: 90000,
  expect: { timeout: 15000 },
  use: {
    baseURL,
    channel,
    viewport: { width: 1320, height: 900 },
    trace: 'off',
    actionTimeout: 12000,
    screenshot: 'only-on-failure',
  },
  reporter: 'list',
  webServer: {
    command: '"' + python + '" -m e2e.server',
    url: baseURL + '/api/catalog',
    reuseExistingServer: false,
    timeout: 90000,
  },
})

import { readFileSync } from 'node:fs'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
export default defineConfig({
  plugins: [
    react(),
    {
      name: 'sightline-inline-icon',
      // Chromium can re-request the favicon on each history change. Private
      // file selection and comparison should never need even an icon request.
      transformIndexHtml(html) {
        const image = readFileSync(new URL('./public/mark.svg', import.meta.url)).toString('base64')
        return html.replace('href="/mark.svg"', 'href="data:image/svg+xml;base64,' + image + '"')
      },
    },
  ],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': 'http://127.0.0.1:8765',
      '/qr/': 'http://127.0.0.1:8765',
      '/shopbench-stop-': 'http://127.0.0.1:8765',
    },
  },
  // FastAPI serves the five sample movies from demo/encounters in both dev and release.
  // Keep the CSS cascade stable when navigating between dynamically loaded views.
  build: { outDir: 'dist', sourcemap: false, manifest: 'assets.json', cssCodeSplit: false },
})

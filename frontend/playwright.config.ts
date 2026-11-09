import { defineConfig } from '@playwright/test'
export default defineConfig({
  testDir: './tests', testIgnore: ['**/unit/**', '**/integration/**', '**/live/**'], fullyParallel: false, workers: 1,
  use: { baseURL: 'http://127.0.0.1:5178', headless: true, channel: process.env.PW_CHANNEL || undefined, viewport: { width: 1280, height: 900 } },
  webServer: { command: 'npm run dev -- --host 127.0.0.1 --port 5178 --strictPort', url: 'http://127.0.0.1:5178', reuseExistingServer: false },
})

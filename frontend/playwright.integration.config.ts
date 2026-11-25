import { defineConfig } from '@playwright/test'
export default defineConfig({
  testDir: './tests/live', workers: 1,
  use: { headless: true, channel: process.env.PW_CHANNEL || undefined, viewport: { width: 1280, height: 900 } },
  webServer: [
    { command: 'npm run dev -- --host 127.0.0.1 --port 5177 --strictPort', url: 'http://127.0.0.1:5177', reuseExistingServer: false },
    { command: 'npm run dev:sample -- --host 127.0.0.1 --port 5179 --strictPort', url: 'http://127.0.0.1:5179', reuseExistingServer: false },
  ],
  projects: [
    { name: 'real-http-and-db', testMatch: '**/real.spec.ts', use: { baseURL: 'http://127.0.0.1:5177' } },
    { name: 'explicit-sample', testMatch: '**/sample.spec.ts', use: { baseURL: 'http://127.0.0.1:5179' } },
  ],
})

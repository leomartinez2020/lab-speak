import process from 'node:process'
import { defineConfig, devices } from '@playwright/test'

// E2E_BASE_URL=https://lab-speak.web.app runs the live smoke spec against a deployment.
const liveUrl = process.env.E2E_BASE_URL
const port = 4173

export default defineConfig({
  testDir: './e2e',
  testIgnore: liveUrl ? undefined : ['**/live.spec.ts'],
  timeout: 30_000,
  expect: { timeout: 5_000 },
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  workers: process.env.CI ? 1 : undefined,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: liveUrl ?? `http://localhost:${port}`,
    trace: 'on-first-retry',
    launchOptions: { args: ['--autoplay-policy=no-user-gesture-required'] },
  },
  projects: [
    { name: 'desktop-chromium', use: { ...devices['Desktop Chrome'] } },
    { name: 'mobile-chromium', use: { ...devices['Pixel 7'] } },
  ],
  // The production build, served by `vite preview`; the API is mocked per test.
  webServer: liveUrl
    ? undefined
    : {
        command: `npm run build-only && npm run preview -- --port ${port} --strictPort`,
        url: `http://localhost:${port}`,
        reuseExistingServer: !process.env.CI,
        timeout: 120_000,
      },
})

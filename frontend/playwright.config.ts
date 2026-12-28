import { defineConfig, devices } from '@playwright/test'

const PORT = Number(process.env.E2E_PORT ?? 8099)
const database = process.env.E2E_DATABASE_URL
if (!database) {
  // It gets its own variable because everything in this database is deleted first.
  throw new Error('Set E2E_DATABASE_URL to an empty PostgreSQL database for the browser tests.')
}
const address = `http://localhost:${PORT}`
/** The complete story runs in every browser, the rest only in Chromium. */
const everywhere = /path\.spec/

export default defineConfig({
  testDir: 'e2e',
  outputDir: 'test-results',
  // One database for all tests, so they run one after another.
  workers: 1,
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  timeout: 90_000,
  expect: { timeout: 15_000 },
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: { baseURL: address, locale: 'en-GB', trace: 'retain-on-failure', reducedMotion: 'reduce' },
  projects: [
    { name: 'accounts', testMatch: /accounts\.setup/ },
    {
      name: 'desktop',
      use: { ...devices['Desktop Chrome'] },
      dependencies: ['accounts'],
    },
    {
      name: 'phone',
      use: { ...devices['Pixel 7'] },
      dependencies: ['accounts'],
      testMatch: [everywhere, /pages\.spec/, /tickets\.spec/],
    },
    {
      name: 'firefox',
      use: { ...devices['Desktop Firefox'] },
      dependencies: ['accounts'],
      testMatch: everywhere,
    },
    {
      name: 'webkit',
      use: { ...devices['iPhone 15'] },
      dependencies: ['accounts'],
      testMatch: everywhere,
    },
  ],
  webServer: {
    command: `uv run python manage.py seed_demo --reset && uv run python manage.py serve --port ${PORT}`,
    cwd: '../backend',
    url: `${address}/api/session/`,
    timeout: 300_000,
    reuseExistingServer: false,
    env: { DATABASE_URL: database, KITROOM_DEBUG: '1', KITROOM_PUBLIC_URL: address },
  },
})

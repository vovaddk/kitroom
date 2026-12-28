import { devices, type PlaywrightTestConfig } from '@playwright/test'

import tests from './playwright.config'

/** `npm run pictures` makes the pictures of the README. It checks nothing. */
const config: PlaywrightTestConfig = {
  ...tests,
  projects: [
    { name: 'accounts', testMatch: /accounts\.setup/ },
    {
      name: 'pictures',
      testMatch: /pictures\.ts/,
      dependencies: ['accounts'],
      use: { ...devices['Desktop Chrome'], viewport: { width: 1280, height: 800 } },
    },
  ],
}
export default config

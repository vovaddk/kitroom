import AxeBuilder from '@axe-core/playwright'
import type { Page } from '@playwright/test'

import { expect, type Role, send, test } from './kit'

type List = { results: { id: number }[] }
/** All pages with real content. Numbers are looked up, because the demo data may change. */
async function addresses(page: Page, role: Role): Promise<string[]> {
  const first = async (path: string) => (await send<List>(page, path)).results[0]?.id
  const ticket = await first('/api/tickets/')
  const mine = ['/kit', '/tickets', `/tickets/${ticket}`, '/tickets/new', '/scan', '/settings', '/nothing']
  if (role === 'employee') return mine
  const asset = await first('/api/assets/?state=issued')
  const all = [
    '/', ...mine.slice(1),
    '/equipment', `/equipment/${asset}`, `/equipment/labels?ids=${asset}`,
    '/handovers', '/people', `/people/${await first('/api/people/?role=employee')}`,
    '/leaving', `/leaving/${await first('/api/offboardings/')}`,
    '/stocktakes', `/stocktakes/${await first('/api/stocktakes/')}`,
    `/stocktakes/${await first('/api/stocktakes/?status=closed')}/act`, '/reports',
  ] // prettier-ignore
  if (role === 'auditor') return all.filter((path) => path !== '/tickets/new')
  return [...all, '/equipment/new', `/equipment/${asset}/edit`, '/equipment/import', '/handovers/new']
}

async function settled(page: Page) {
  await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1)
  await page.waitForLoadState('networkidle')
  await expect(page.getByText('Loading…')).toHaveCount(0)
}

async function check(page: Page, path: string) {
  const { violations } = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'])
    .analyze()
  const found = violations.map((one) => `${one.id}: ${one.nodes.map((node) => node.target).join(' | ')}`)
  expect.soft(found, `axe on ${path}`).toEqual([])
  const extra = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )
  expect.soft(extra, `${path} is wider than the screen`).toBeLessThanOrEqual(0)
}

const looks = [
  { role: 'manager', language: 'en', colorScheme: 'light' },
  { role: 'manager', language: 'uk', colorScheme: 'dark' },
  { role: 'employee', language: 'uk', colorScheme: 'light' },
  { role: 'auditor', language: 'en', colorScheme: 'dark' },
] as const

for (const { role, language, colorScheme } of looks) {
  test(`pages of the ${role}, ${language}, ${colorScheme}`, async ({ as }) => {
    test.setTimeout(300_000)
    const page = await as(role)
    await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' })
    const paths = await addresses(page, role)
    // Only the answer about the person is changed, so the account stays as it was for other tests.
    await page.route('**/api/session/', async (route) => {
      const answer = await route.fetch()
      const body = (await answer.json()) as { person: { language: string } }
      body.person.language = language
      await route.fulfill({ response: answer, json: body })
    })
    for (const path of paths) {
      await page.goto(path)
      await settled(page)
      await expect(page.locator('html')).toHaveAttribute('lang', language)
      await check(page, path)
    }
  })
}

test('dialogs and the sign-in page have no axe findings', async ({ as }) => {
  const guest = await as(null)
  await guest.goto('/login')
  await settled(guest)
  await check(guest, '/login')
  await guest.goto('/join#wrong')
  await expect(guest.getByRole('heading', { name: 'This link does not work' })).toBeVisible()
  await check(guest, '/join')

  const page = await as('manager')
  for (const [path, button] of [
    ['/people', 'Add a person'],
    ['/leaving', 'A person is leaving'],
    ['/stocktakes', 'Start a count'],
    ['/equipment/new', 'New model'],
  ] as const) {
    await page.goto(path)
    await page.getByRole('button', { name: button }).click()
    await expect(page.getByRole('dialog')).toBeVisible()
    await check(page, `${path}, dialog`)
  }
})

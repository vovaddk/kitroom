import { devices, type Page } from '@playwright/test'

import { expect, newAsset, personId, send, stateOf, test } from './kit'

const folder = '../docs/pictures'
async function shoot(page: Page, name: string) {
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await page.waitForLoadState('networkidle')
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur())
  await page.screenshot({ path: `${folder}/${name}.png` })
}

test('pictures', async ({ as, browser }) => {
  const it = await as('manager')
  await it.goto('/')
  await shoot(it, 'desk')
  await it.goto('/equipment')
  await shoot(it, 'equipment')

  const issued = await send<{ results: { id: number }[] }>(it, '/api/assets/?state=issued')
  await it.emulateMedia({ colorScheme: 'dark' })
  await it.goto(`/equipment/${issued.results[2]?.id}`)
  await shoot(it, 'asset-dark')
  await it.emulateMedia({ colorScheme: 'light' })

  const tickets = await send<{ results: { id: number }[] }>(it, '/api/tickets/?open=true&kind=problem')
  await it.goto(`/tickets/${tickets.results[0]?.id}`)
  await shoot(it, 'request')
  const leaving = await send<{ results: { id: number }[] }>(it, '/api/offboardings/')
  await it.goto(`/leaving/${leaving.results[0]?.id}`)
  await shoot(it, 'leaving')
  const counts = await send<{ results: { id: number }[] }>(it, '/api/stocktakes/?status=closed')
  await it.goto(`/stocktakes/${counts.results[0]?.id}/act`)
  await shoot(it, 'stocktake-act')
  await it.goto('/reports')
  await shoot(it, 'reports')

  // Something waits for a signature, on a phone and in Ukrainian.
  const asset = await newAsset(it, 'NB-0999')
  const holder = await personId(it, 'employee@halda.example')
  await send(it, '/api/assignments/', { holder, assets: [asset.id] })
  const context = await browser.newContext({
    ...devices['Pixel 7'],
    deviceScaleFactor: 2,
    storageState: stateOf('employee'),
  })
  const phone = await context.newPage()
  await phone.route('**/api/session/', async (route) => {
    const answer = await route.fetch()
    const body = (await answer.json()) as { person: { language: string } }
    body.person.language = 'uk'
    await route.fulfill({ response: answer, json: body })
  })
  await phone.goto('/kit')
  await shoot(phone, 'phone-sign')
  await phone.goto('/tickets/new')
  await shoot(phone, 'phone-request')
  await context.close()
})

import { readFile } from 'node:fs/promises'

import { expect, issued, newAsset, PASSWORD, personId, send, storeroom, test, unique } from './kit'

test('a leaving person cannot be finished before everything is back, then loses access', async ({ as }) => {
  const manager = await as('manager')
  const name = unique('Leaver')
  const email = `${name.toLowerCase()}@halda.example`
  await manager.goto('/people')
  await manager.getByRole('button', { name: 'Add a person' }).click()
  await manager.getByLabel('Full name').fill(name)
  await manager.getByRole('dialog').getByLabel('E-mail').fill(email)
  await manager.getByRole('button', { name: 'Save' }).click()
  await expect(manager.getByRole('heading', { name })).toBeVisible()
  const person = await personId(manager, email)

  // The person never sets a password, so IT closes the return without a signature.
  const asset = await newAsset(manager)
  await send(manager, '/api/assignments/', { holder: person, assets: [asset.id] })
  await manager.reload()
  await manager.getByRole('button', { name: 'The person is leaving' }).click()
  await manager.getByRole('dialog').getByRole('button', { name: 'A person is leaving' }).click()

  await expect(manager.getByText('1 item left')).toBeVisible()
  const finish = manager.getByRole('button', { name: 'Finish and end access' })
  await expect(finish).toBeDisabled()
  await manager.getByRole('button', { name: 'Cancel the hand-over' }).click()
  await manager.getByRole('dialog').getByLabel('Reason').fill('They never came for it.')
  await manager.getByRole('dialog').getByRole('button', { name: 'Cancel the hand-over' }).click()
  await expect(manager.getByText('Everything returned')).toBeVisible()
  await finish.click()
  await manager.getByRole('dialog').getByRole('button', { name: 'Finish and end access' }).click()
  await expect(manager.getByText('Finished. Access is ended.')).toBeVisible()
  await manager.goto(`/people/${person}`)
  await expect(manager.getByText('Access ended').first()).toBeVisible()
})

test.describe('for good', () => {
  // This cannot be tried twice in one database: afterwards the account is gone.
  test.describe.configure({ retries: 0 })

  test('ending access throws the person out of an open page', async ({ as }) => {
    const manager = await as('manager')
    const guest = await as(null)
    await guest.goto('/login')
    await guest.getByLabel('E-mail').fill('sofia.duarte@halda.example')
    await guest.getByLabel('Password').fill(PASSWORD)
    await guest.getByRole('button', { name: 'Sign in' }).click()
    await expect(guest.getByRole('heading', { name: 'Desk' })).toBeVisible()

    const id = await personId(manager, 'sofia.duarte@halda.example')
    await manager.goto(`/people/${id}`)
    await manager.getByRole('button', { name: 'End access' }).click()
    await expect(manager.getByRole('dialog')).toContainText('every open session on every device')
    await manager.getByRole('dialog').getByLabel('Reason').fill('Lost laptop')
    await manager.getByRole('dialog').getByRole('button', { name: 'End access' }).click()
    await expect(manager.getByText('Access is ended.')).toBeVisible()

    await guest.getByRole('navigation').getByRole('link', { name: 'Equipment' }).click()
    await expect(guest.getByRole('heading', { name: 'Sign in' })).toBeVisible()
  })
})

test('a stocktake finds what is missing and what does not belong', async ({ as }) => {
  const manager = await as('manager')
  const place = unique('Shelf')
  const sites = await send<{ id: number; name: string }[]>(manager, '/api/sites/')
  const site = sites.find((one) => one.name === 'Kyiv')?.id
  const shelf = await send<{ id: number }>(manager, '/api/locations/', { site, name: place })
  const [here, missing, stranger] = [await newAsset(manager), await newAsset(manager), await newAsset(manager)]
  for (const one of [here, missing]) {
    await send(manager, `/api/assets/${one.id}/relocate/`, { location: shelf.id, note: '' })
  }
  await manager.goto('/stocktakes')
  await manager.getByRole('button', { name: 'Start a count' }).click()
  await manager.getByRole('dialog').getByLabel('Office').selectOption({ label: 'Kyiv' })
  await manager.getByRole('dialog').getByLabel('Place').selectOption({ label: place })
  await manager.getByRole('dialog').getByRole('button', { name: 'Start a count' }).click()
  await expect(manager.getByText('0 of 2')).toBeVisible()

  // A USB scanner types quickly and does not wait for the server.
  const input = manager.getByLabel('Number or label')
  for (const code of [here.tag, stranger.tag, here.tag, 'NOT-OURS']) {
    await input.pressSequentially(code)
    await input.press('Enter')
  }
  await expect(manager.getByText('NOT-OURS is unknown. Written down.')).toBeVisible()
  await expect(manager.getByText('1 of 2')).toBeVisible()
  await manager.getByRole('button', { name: 'Finish the count' }).click()
  await expect(manager.getByRole('dialog')).toContainText('1 item was not seen')
  await manager.getByRole('dialog').getByRole('button', { name: 'Finish the count' }).click()
  await manager.getByRole('link', { name: 'Act of the stocktake' }).click()

  const lines = manager.getByRole('table').getByRole('row')
  await expect(lines.filter({ hasText: missing.tag })).toContainText('Missing')
  await expect(lines.filter({ hasText: stranger.tag })).toContainText('Not expected here')
  await expect(lines.filter({ hasText: 'NOT-OURS' })).toContainText('Unknown label')
  await expect(lines.filter({ hasText: here.tag })).toHaveCount(0)
})

test('an import shows the exact bad lines before anything is saved', async ({ as }) => {
  const it = await as('technician')
  const [first, second] = [unique('CSV'), unique('CSV')]
  await it.goto('/equipment/import')
  const [template] = await Promise.all([
    it.waitForEvent('download'),
    it.getByRole('link', { name: 'Download an empty template' }).click(),
  ])
  const header = (await readFile(await template.path(), 'utf8')).split(/\r?\n/)[0] ?? ''
  expect(header).toContain('tag')
  const [model] = await send<{ category_name: string; manufacturer: string; name: string }[]>(it, '/api/models/')
  const about = `${model?.category_name},${model?.manufacturer},${model?.name},Kyiv,Storeroom`
  const csv = [
    header,
    `${first},"SN ${first}",${about},2026-01-10,2028-01-10,"two\nlines"`,
    `${second},,${about},2026-13-40,,`,
    `${first},,${about},,,`,
  ].join('\r\n')
  await it.getByLabel('CSV file').setInputFiles({ name: 'kit.csv', mimeType: 'text/csv', buffer: Buffer.from(csv) })
  await it.getByRole('button', { name: 'Check the file' }).click()

  // The quoted line break takes a line of the file, so the numbers are 4 and 5, not 3 and 4.
  await expect(it.getByRole('row', { name: /Line 4/ })).toContainText('is not a date')
  await expect(it.getByRole('row', { name: /Line 5/ })).toContainText('is the same as in line 2')
  await expect(it.getByRole('button', { name: 'Import 1 row' })).toBeDisabled()
  await it.getByLabel('Skip the bad rows').check()
  await it.getByRole('button', { name: 'Import 1 row' }).click()
  await expect(it.getByText('1 item registered.')).toBeVisible()
  await it.goto(`/equipment?q=${first}`)
  await expect(it.getByRole('link', { name: first })).toBeVisible()
})

test('two people cannot hand over the same thing', async ({ as }) => {
  const [one, two] = [await as('technician'), await as('manager')]
  const asset = await newAsset(one)
  for (const page of [one, two]) {
    await page.goto(`/handovers/new?ids=${asset.id}`)
    await page.getByRole('combobox', { name: 'To whom' }).fill('olena sav')
    await page.getByRole('option', { name: /Olena Savchuk/ }).click()
  }
  await Promise.all([one, two].map((page) => page.getByRole('button', { name: 'Hand over', exact: true }).click()))
  const outcomes = [one, two].map(async (page) => {
    const refused = page.getByText(`Not in stock any more: ${asset.tag}.`)
    const done = page.getByRole('heading', { name: 'Olena Savchuk' })
    await expect(refused.or(done)).toBeVisible()
    return (await refused.count()) ? 'refused' : 'done'
  })
  expect((await Promise.all(outcomes)).sort()).toEqual(['done', 'refused'])
})

test('a request for equipment ends with a hand-over', async ({ as }) => {
  const olena = await as('employee')
  const it = await as('technician')
  const { id } = await send<{ id: number }>(olena, '/api/tickets/', {
    kind: 'request', title: unique('Second monitor'), description: 'For drawings', priority: 'normal',
  }) // prettier-ignore
  const asset = await newAsset(it)
  await it.goto(`/tickets/${id}`)
  await it.getByRole('link', { name: 'Hand over equipment for this request' }).click()
  await expect(it.getByRole('combobox', { name: 'To whom' })).toHaveValue('Olena Savchuk')
  const what = it.getByRole('textbox', { name: 'What', exact: true })
  await what.fill(asset.tag)
  await what.press('Enter')
  await it.getByRole('button', { name: 'Hand over', exact: true }).click()
  await expect(it).toHaveURL(`/tickets/${id}`)
})

test('damage found at the return is written into the history', async ({ as }) => {
  const [it, olena] = [await as('technician'), await as('employee')]
  const thing = await issued(it, olena, 'employee@halda.example')
  await it.goto(`/equipment/${thing.id}`)
  await it.getByRole('button', { name: 'I have it back' }).click()
  const dialog = it.getByRole('dialog')
  await dialog.getByLabel('Damaged').check()
  await dialog.getByLabel('Describe the damage').fill('A crack in the corner')
  await dialog.getByLabel('New place').selectOption(String(await storeroom(it)))
  await dialog.getByRole('button', { name: 'I have it back' }).click()
  await expect(it.getByText(/A crack in the corner/).first()).toBeVisible()

  await olena.goto('/kit')
  await olena
    .locator('li.thing', { hasText: thing.tag })
    .getByRole('button', { name: 'Yes, I gave it back' })
    .click()
  await expect(olena.getByText('Done. It is no longer on you.')).toBeVisible()
})

import jsQR from 'jsqr'

import { expect, pixels, test, unique } from './kit'

test('a thing is registered, labelled, handed over, signed for and returned', async ({ as, baseURL }) => {
  const tag = unique('PATH')
  const it = await as('technician')

  await test.step('register', async () => {
    await it.goto('/equipment/new')
    await it.getByLabel('Inventory number').fill(tag)
    await it.getByLabel('Serial number').fill(`SN-${tag}`)
    await it.getByLabel('Model').selectOption({ index: 1 })
    await it.getByLabel('Place').selectOption({ label: 'Storeroom' })
    await it.getByRole('button', { name: 'Save' }).click()
    await expect(it.getByText(`${tag} is registered.`)).toBeVisible()
    await expect(it).toHaveURL(/\/equipment\/\d+$/)
  })
  const card = it.url()

  await test.step('the QR code of the label leads to the card', async () => {
    await it.getByRole('link', { name: 'Print labels' }).click()
    await expect(it.getByRole('img', { name: /^QR/ })).toBeVisible()
    const picture = await pixels(it, '.print-label img')
    const address = jsQR(new Uint8ClampedArray(picture), 480, 480)?.data
    expect(address).toBe(`${baseURL}/a/${tag}`)
    await it.goto(address ?? '')
    await expect(it).toHaveURL(card)
  })

  const olena = await as('employee')
  await test.step('somebody else learns nothing from the label', async () => {
    await olena.goto(`/a/${tag}`)
    await expect(olena.getByRole('heading', { name: 'This is not in your kit' })).toBeVisible()
  })

  await test.step('hand over', async () => {
    await it.goto('/handovers/new')
    const who = it.getByRole('combobox', { name: 'To whom' })
    await who.fill('olena sav')
    await expect(it.getByRole('option', { name: /Olena Savchuk/ })).toBeVisible()
    await who.press('Enter')
    await expect(who).toHaveValue('Olena Savchuk')
    const what = it.getByRole('textbox', { name: 'What', exact: true })
    await what.fill(tag.toLowerCase())
    await what.press('Enter')
    await expect(it.getByRole('button', { name: `Remove ${tag}` })).toBeVisible()
    await it.getByRole('button', { name: 'Hand over', exact: true }).click()
    await expect(it.getByText('Olena Savchuk got a letter and has to sign.')).toBeVisible()
    await expect(it.getByRole('row', { name: new RegExp(tag) })).toContainText('Not signed yet')
  })

  await test.step('the employee signs', async () => {
    await olena.goto('/kit')
    // Everything is ticked at first, also what waits from the demo data. Sign for this thing only.
    await expect(olena.getByRole('checkbox', { name: new RegExp(tag) })).toBeChecked()
    for (const box of await olena.getByRole('checkbox').all()) await box.uncheck()
    await olena.getByRole('checkbox', { name: new RegExp(tag) }).check()
    await olena.getByRole('button', { name: 'Sign for 1 item' }).click()
    await expect(olena.getByText('Signed. Thank you.')).toBeVisible()
    await olena.goto(`/a/${tag}`)
    await expect(olena).toHaveURL('/kit')
  })

  await test.step('the employee gives it back and IT takes it', async () => {
    const mine = olena.locator('li.thing', { hasText: tag })
    await mine.getByRole('button', { name: 'Give back' }).click()
    await olena.getByRole('dialog').getByRole('button', { name: 'Give back' }).click()
    await expect(mine).toContainText('IT has not confirmed yet')

    await it.goto(card)
    await it.getByRole('button', { name: 'I have it back' }).click()
    const dialog = it.getByRole('dialog')
    await dialog.getByLabel('New place').selectOption({ label: 'Storeroom' })
    await dialog.getByRole('button', { name: 'I have it back' }).click()
    await expect(it.getByText(`${tag}: return written down.`)).toBeVisible()
    await expect(it.locator('.facts')).toContainText('In stock')
  })

  await test.step('the history tells all of it', async () => {
    const steps = it.locator('.steps strong')
    await expect(steps).toHaveText([
      'Returned',
      'Return started',
      'Receipt signed',
      'Handed over, waiting for a signature',
      'Registered',
    ])
    await it.getByRole('button', { name: 'Check against the history' }).click()
    await expect(it.getByText('The present state follows from the history: 5 steps.')).toBeVisible()
    await olena.reload()
    await expect(olena.locator('li.thing', { hasText: tag })).toHaveCount(0)
  })
})

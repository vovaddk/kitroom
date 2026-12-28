import { expect, send, test, unique } from './kit'

test('a request with a file is answered, solved and opened again', async ({ as }) => {
  const title = unique('The screen flickers')
  const secret = unique('Suspicious purchase')
  const olena = await as('employee')

  await olena.goto('/tickets/new')
  await olena.getByLabel('In a few words').fill(title)
  await olena.getByLabel('What happened').fill('Every morning since Monday.')
  await olena.getByLabel(/^Files/).setInputFiles([
    { name: 'log.txt', mimeType: 'text/plain', buffer: Buffer.from('error 42') },
    { name: 'photo.png', mimeType: 'image/png', buffer: Buffer.from([0x4d, 0x5a, 0x90, 0, 3, 0, 0, 0, 0xff, 0xff]) },
  ])
  await olena.getByRole('button', { name: 'Send' }).click()
  // The request is safe, only the pretended picture is refused.
  await expect(olena.getByText(/The request is sent, but a file was refused/)).toBeVisible()
  await expect(olena.getByRole('heading', { name: new RegExp(title, 'i') })).toBeVisible()

  await olena.getByLabel('Your answer').fill('Here is the log.')
  await olena
    .getByLabel(/^Files/)
    .setInputFiles({ name: 'log.txt', mimeType: 'text/plain', buffer: Buffer.from('error 42') })
  await olena.getByRole('button', { name: 'Send' }).click()
  const [download] = await Promise.all([
    olena.waitForEvent('download'),
    olena.getByRole('link', { name: 'log.txt' }).click(),
  ])
  expect(download.suggestedFilename()).toBe('log.txt')
  const address = new URL(olena.url()).pathname
  const id = address.split('/').pop()

  const it = await as('technician')
  await it.goto(address)
  await it.getByRole('button', { name: 'Take it' }).click()
  await expect(it.getByRole('combobox', { name: 'Specialist' })).toHaveValue(/\d+/)
  await it.getByLabel('Your answer').fill(secret)
  await it.getByLabel(/Note for IT only/).check()
  await it.getByRole('button', { name: 'Send' }).click()
  await expect(it.getByRole('article').filter({ hasText: secret })).toContainText('Only IT sees this')
  await expect(it.getByLabel('Your answer')).toHaveValue('')
  await it.getByLabel('Your answer').fill('Please try another cable.')
  await it.getByRole('button', { name: 'Send' }).click()
  await expect(it.getByRole('article').filter({ hasText: 'another cable' })).toBeVisible()

  await olena.reload()
  await expect(olena.getByText('Please try another cable.')).toBeVisible()
  await expect(olena.getByText(secret)).toHaveCount(0)
  expect(JSON.stringify(await send(olena, `/api/tickets/${id}/`))).not.toContain(secret)

  // "In work" already when IT answers, or by hand.
  const start = it.getByRole('button', { name: 'Start work' })
  if (await start.isVisible()) await start.click()
  await it.getByRole('button', { name: 'Wait for an answer' }).click()
  await it.getByRole('dialog').getByRole('textbox').fill('Which cable is it now?')
  await it.getByRole('dialog').getByRole('button', { name: 'Wait for an answer' }).click()
  await expect(it.getByText(/deadline stands still/)).toBeVisible()

  await olena.reload()
  await expect(olena.getByText('Which cable is it now?').first()).toBeVisible()
  await olena.getByLabel('Your answer').fill('The short one.')
  await olena.getByRole('button', { name: 'Send' }).click()
  await expect(olena.getByRole('article').filter({ hasText: 'The short one.' })).toBeVisible()

  await it.reload()
  await it.getByRole('button', { name: 'It is solved' }).click()
  await expect(it.getByText('Status: Solved.')).toBeVisible()
  await olena.reload()
  await olena.getByRole('button', { name: 'It still does not work' }).click()
  await expect(olena.getByText('Status: In work.')).toBeVisible()
})

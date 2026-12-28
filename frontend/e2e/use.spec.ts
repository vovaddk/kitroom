import { writeFile } from 'node:fs/promises'

import { chromium, expect, newAsset, pixels, stateOf, test } from './kit'

test.describe('keyboard', () => {
  test('skips the navigation, and a dialog gives the focus back', async ({ as }) => {
    const page = await as('manager')
    await page.goto('/people')
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    await page.keyboard.press('Tab')
    const skip = page.getByRole('link', { name: 'Skip to the content' })
    await expect(skip).toBeFocused()
    await page.keyboard.press('Enter')
    await page.keyboard.press('Tab')
    const add = page.getByRole('button', { name: 'Add a person' })
    await expect(add).toBeFocused()
    await page.keyboard.press('Enter')
    const dialog = page.getByRole('dialog')
    await expect(dialog).toBeVisible()
    for (let press = 0; press < 25; press++) await page.keyboard.press('Tab')
    expect(await page.evaluate(() => !!document.activeElement?.closest('dialog') || document.activeElement === document.body)).toBe(true)
    await page.keyboard.press('Escape')
    await expect(dialog).toHaveCount(0)
    await expect(add).toBeFocused()
  })

  test('a new page tells its name', async ({ as }) => {
    const page = await as('technician')
    await page.goto('/')
    await page.getByRole('link', { name: 'Reports' }).press('Enter')
    await expect(page.getByRole('heading', { name: 'Reports', level: 1 })).toBeFocused()
    await expect(page).toHaveTitle(/Reports/)
  })
})

test('a filtered list keeps its filters in the address', async ({ as }) => {
  const page = await as('auditor')
  await page.goto('/equipment')
  await page.getByLabel('State').selectOption('in_repair')
  await expect(page).toHaveURL(/state=in_repair/)
  await page.reload()
  await expect(page.getByLabel('State')).toHaveValue('in_repair')
  const states = page.locator('tbody .badge')
  await expect(states.first()).toHaveText('In repair')
  await expect(page.getByRole('link', { name: 'Add equipment' })).toHaveCount(0)
})

test('the language and the colours are remembered', async ({ as }) => {
  const page = await as('auditor')
  await page.goto('/settings')
  await page.getByRole('button', { name: 'Dark' }).click()
  await page.getByRole('button', { name: 'Українська' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Налаштування')
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Налаштування')
  await page.getByRole('button', { name: 'English' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Settings')
})

test('the camera reads a printed label and opens the card', async ({ as, baseURL }, info) => {
  const page = await as('technician')
  const asset = await newAsset(page)
  await page.goto(`/equipment/labels?ids=${asset.id}`)
  const picture = await pixels(page, '.print-label img')

  // One frame of raw video: brightness of every pixel, then two planes without colour.
  const light = Buffer.alloc(480 * 480)
  for (let at = 0; at < light.length; at++) light[at] = picture[at * 4] ?? 255
  const file = info.outputPath('label.y4m')
  const frame = Buffer.concat([Buffer.from('FRAME\n'), light, Buffer.alloc((480 * 480) / 2, 128)])
  await writeFile(file, Buffer.concat([Buffer.from('YUV4MPEG2 W480 H480 F10:1 Ip A1:1 C420jpeg\n'), frame, frame]))

  const browser = await chromium.launch({
    args: [
      '--use-fake-device-for-media-stream',
      '--use-fake-ui-for-media-stream',
      `--use-file-for-fake-video-capture=${file}`,
    ],
  })
  const phone = await browser.newPage({ baseURL, storageState: stateOf('technician') })
  await phone.goto('/scan')
  await phone.getByRole('button', { name: 'Turn on the camera' }).click()
  await expect(phone).toHaveURL(`/equipment/${asset.id}`)
  await browser.close()
})

test('without a camera the number can be typed', async ({ as }) => {
  const page = await as('technician')
  const asset = await newAsset(page)
  await page.goto('/scan')
  await page.getByRole('button', { name: 'Turn on the camera' }).click()
  await expect(page.getByRole('alert')).toContainText('The camera is not available')
  await page.getByLabel('Or type the number').fill(asset.tag.toLowerCase())
  await page.getByRole('button', { name: 'Open' }).click()
  await expect(page).toHaveURL(`/equipment/${asset.id}`)
})

import { expect, PASSWORD, roles, stateOf, test as setup } from './kit'

for (const role of roles) {
  setup(`${role} signs in`, async ({ page }) => {
    await page.goto('/')
    await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
    await page.getByLabel('E-mail').fill(`${role}@halda.example`)
    await page.getByLabel('Password').fill(PASSWORD)
    await page.getByRole('button', { name: 'Sign in' }).click()
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(role === 'employee' ? 'My kit' : 'Desk')
    await page.context().storageState({ path: stateOf(role) })
  })
}

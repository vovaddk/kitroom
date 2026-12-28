import { chromium, test as base, expect, type Page } from '@playwright/test'

export { chromium, expect }
export const PASSWORD = 'demo-kitroom-2026'
export type Role = 'employee' | 'technician' | 'manager' | 'auditor'
export const roles: Role[] = ['employee', 'technician', 'manager', 'auditor']
export const stateOf = (role: Role) => `test-results/.accounts/${role}.json`

/** Every page of a test is watched: an exception or a blocked resource fails the test. */
export const test = base.extend<{ as: (who: Role | null) => Promise<Page> }>({
  as: async ({ browser }, use) => {
    const problems: string[] = []
    const contexts: { close: () => Promise<void> }[] = []
    await use(async (who) => {
      const context = await browser.newContext({ storageState: who ? stateOf(who) : undefined })
      contexts.push(context)
      const page = await context.newPage()
      page.on('pageerror', (error) => problems.push(String(error)))
      page.on('console', (message) => {
        // Refusals of the server are answers, not mistakes of the page.
        if (message.type() === 'error' && !/Failed to load resource/.test(message.text())) {
          problems.push(message.text())
        }
      })
      return page
    })
    for (const context of contexts) await context.close()
    expect(problems).toEqual([])
  },
})

/** Prepares data through the API, with the session of the page. */
export async function send<T = Record<string, unknown>>(page: Page, path: string, data?: object): Promise<T> {
  if (!page.url().startsWith('http')) await page.goto('/')
  const cookies = await page.context().cookies()
  const token = cookies.find((one) => one.name === 'csrftoken')?.value ?? ''
  const answer = await page.request.fetch(path, {
    method: data ? 'POST' : 'GET',
    data,
    headers: { 'X-CSRFToken': token },
  })
  expect(answer.ok(), `${path}: ${answer.status()} ${await answer.text()}`).toBe(true)
  return (answer.status() === 204 ? {} : await answer.json()) as T
}

let made = 0
export const unique = (start: string) => `${start}-${Date.now().toString(36)}${made++}`.toUpperCase()

type Row = { id: number; name: string; site_name?: string }
export async function storeroom(page: Page): Promise<number> {
  const places = await send<Row[]>(page, '/api/locations/')
  const store = places.find((one) => one.name === 'Storeroom')
  if (!store) throw new Error('The demo company has no storeroom')
  return store.id
}
export async function newAsset(page: Page, tag = unique('T')) {
  const [model] = await send<Row[]>(page, '/api/models/')
  return send<{ id: number; tag: string }>(page, '/api/assets/', {
    tag,
    serial: `S-${tag}`,
    model: model?.id,
    location: await storeroom(page),
  })
}
export async function personId(page: Page, email: string): Promise<number> {
  const found = await send<{ results: { id: number }[] }>(page, `/api/people/?q=${encodeURIComponent(email)}`)
  const id = found.results[0]?.id
  if (!id) throw new Error(`${email} is not in the demo data`)
  return id
}
/** A thing that the person already signed for. */
export async function issued(it: Page, holder: Page, email: string) {
  const asset = await newAsset(it)
  const person = await personId(it, email)
  const { created } = await send<{ created: { id: number }[] }>(it, '/api/assignments/', {
    holder: person,
    assets: [asset.id],
  })
  const paper = created[0]?.id
  await send(holder, '/api/my/kit/confirm/', { ids: [paper] })
  return { ...asset, paper, person }
}

/** Reads a picture on the page the way a scanner sees it. */
export async function pixels(page: Page, selector: string) {
  return page.locator(selector).first().evaluate(async (node) => {
    const picture = node as HTMLImageElement
    await picture.decode()
    const canvas = document.createElement('canvas')
    canvas.width = canvas.height = 480
    const context = canvas.getContext('2d')
    if (!context) throw new Error('no canvas')
    context.fillStyle = '#fff'
    context.fillRect(0, 0, 480, 480)
    context.drawImage(picture, 20, 20, 440, 440)
    return [...context.getImageData(0, 0, 480, 480).data]
  })
}

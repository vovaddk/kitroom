import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'
import { createMemoryHistory } from 'vue-router'

import type { Schemas } from '@/api/client'
import { createAppRouter, routes, safeNext } from '@/router'

import { fakeServer, problem } from './fake-server'

function signedIn(role: Schemas['Role'] | null) {
  const person = role && { id: 1, full_name: 'Test Person', role, language: 'en', site: { id: 1, name: 'Kyiv' } }
  fakeServer({ 'GET /api/session/': () => ({ body: { person } }) })
}
async function visit(path: string) {
  const router = createAppRouter(createMemoryHistory())
  // The guard is under test, not the pages.
  for (const route of router.getRoutes()) route.components = { default: { template: '<i />' } }
  await router.push(path)
  return router.currentRoute.value
}
beforeEach(() => setActivePinia(createPinia()))

describe('safeNext', () => {
  it.each(['/tickets/5?x=1', '/'])('lets %s through', (path) => expect(safeNext(path)).toBe(path))
  it.each(['//evil.example', '/\\evil.example', 'https://evil.example', 'javascript:alert(1)', '', undefined, ['/a']])(
    'refuses %j',
    (path) => expect(safeNext(path)).toBe('/'),
  )
})

describe('pages', () => {
  it('asks a guest to sign in and remembers where they wanted to go', async () => {
    signedIn(null)
    const route = await visit('/a/NB-1')
    expect(route.name).toBe('login')
    expect(route.query.next).toBe('/a/NB-1')
  })

  it('opens the link of an invitation without a session', async () => {
    signedIn(null)
    expect((await visit('/join#secret')).name).toBe('join')
  })

  it('shows the sign-in page when the server is broken', async () => {
    fakeServer({ 'GET /api/session/': () => problem(500, 'server_error') })
    expect((await visit('/kit')).name).toBe('login')
  })

  it('does not show the sign-in page to somebody who is in', async () => {
    signedIn('employee')
    expect((await visit('/login?next=//evil.example')).fullPath).toBe('/')
  })

  // Written by hand on purpose: a table made from the routes would agree with any mistake in them.
  const all = 'employee technician manager auditor'
  const audience: Record<string, string> = {
    home: all, kit: all, scan: all, label: all, tickets: all, ticket: all, settings: all,
    'ticket-new': 'employee technician manager',
    equipment: 'technician manager auditor', asset: 'technician manager auditor',
    labels: 'technician manager auditor', handovers: 'technician manager auditor',
    people: 'technician manager auditor', person: 'technician manager auditor',
    leaving: 'technician manager auditor', leaver: 'technician manager auditor',
    stocktakes: 'technician manager auditor', stocktake: 'technician manager auditor',
    'stocktake-act': 'technician manager auditor', reports: 'technician manager auditor',
    'asset-new': 'technician manager', 'asset-edit': 'technician manager',
    import: 'technician manager', 'handover-new': 'technician manager',
  } // prettier-ignore
  const inside = routes.filter((route) => route.meta?.for !== 'guest' && route.name !== 'nothing')

  it('has a line in the table for every page', () => {
    expect(inside.map((route) => route.name).sort()).toEqual(Object.keys(audience).sort())
  })

  const cases = inside.flatMap((route) =>
    (['employee', 'technician', 'manager', 'auditor'] as const).map((role) => ({
      path: route.path.replace(/:\w+(\(.*?\))?/g, '7'),
      name: route.name,
      role,
      lets: audience[String(route.name)]?.split(' ').includes(role),
    })),
  )
  it.each(cases)('$path for $role: $lets', async ({ path, name, role, lets }) => {
    signedIn(role)
    expect((await visit(path)).name).toBe(lets ? name : 'nothing')
  })
})

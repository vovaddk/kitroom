import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'
import { defineComponent, h, nextTick, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

import type { Schemas } from '@/api/client'
import { routes } from '@/router'
import { useSession } from '@/session'
import Modal from '@/ui/Modal.vue'
import MyKit from '@/views/MyKit.vue'
import Person from '@/views/Person.vue'
import Stocktake from '@/views/Stocktake.vue'
import Stocktakes from '@/views/Stocktakes.vue'

import { fakeServer } from './fake-server'

const site = { id: 1, name: 'Kyiv' }
const list = (...results: object[]) => () => ({ body: { results, count: results.length, page: 1, pages: 1 } })
beforeEach(() => setActivePinia(createPinia()))

function signIn(role: Schemas['Role']) {
  useSession().me = { id: 1, full_name: 'Test Person', role, language: 'en', site } as Schemas['Me']
}
/** One cache for several pages, as in the real application. */
async function open(page: object, path: string, client = new QueryClient()) {
  const router = createRouter({ history: createMemoryHistory(), routes })
  for (const route of router.getRoutes()) route.components = { default: { template: '<i />' } }
  await router.push(path)
  const wrapper = mount(page, {
    attachTo: document.body,
    global: { plugins: [router, [VueQueryPlugin, { queryClient: client }]] },
  })
  await flushPromises()
  return wrapper
}

describe('stocktakes', () => {
  it('does not mix the first page of the list with the count number 1', async () => {
    signIn('manager')
    const count = {
      id: 1, site, location: null, status: 'counting', opened_at: '2026-05-04T08:00:00Z', closed_at: null,
      opened_by: { id: 1, full_name: 'Test Person' }, counts: { expected: 2, found: 0, missing: 0, moved: 0, unexpected: 0, unknown: 0, pending: 2 },
    } // prettier-ignore
    fakeServer({
      'GET /api/stocktakes/': list(count),
      'GET /api/stocktakes/1/': () => ({ body: count }),
      'GET /api/stocktakes/1/items/': list(),
      'GET /api/sites/': () => ({ body: [site] }),
      'GET /api/locations/': () => ({ body: [] }),
    })
    const client = new QueryClient({ defaultOptions: { queries: { staleTime: 10_000 } } })
    const first = await open(Stocktakes, '/stocktakes', client)
    expect(first.text()).toContain('Kyiv')
    first.unmount()
    const second = await open(Stocktake, '/stocktakes/1', client)
    expect(second.get('h1').text()).toContain('Kyiv')
    second.unmount()
  })
})

describe('my kit', () => {
  const paper = (received_at: string | null) => ({
    id: 5, status: 'returning', received_at, holder_returned_at: null, confirmed_at: '2026-05-04T08:00:00Z',
    asset: { id: 9, tag: 'KR-9', model_name: 'Dock', category_name: 'Docks' },
    holder: { id: 1, full_name: 'Test Person' },
  }) // prettier-ignore

  it('asks for the reason when IT says that it has the item', async () => {
    signIn('employee')
    const calls = fakeServer({
      'GET /api/my/kit/': list(paper('2026-05-05T08:00:00Z')),
      'POST /api/my/kit/5/stop-return/': () => ({ body: paper(null) }),
    })
    const page = await open(MyKit, '/kit')
    const keep = () => page.findAll('button').filter((one) => one.text() === 'I am keeping it')
    await keep()[0]?.trigger('click')
    const text = page.get('dialog textarea')
    expect(text.attributes('required')).toBeDefined()
    await text.setValue('It is on my desk.')
    await page.get('dialog form').trigger('submit')
    await flushPromises()
    expect(calls.find((one) => one.method === 'POST')?.body).toEqual({ reason: 'It is on my desk.' })
    expect(page.find('dialog').exists()).toBe(false)
    page.unmount()
  })
})

describe('a person', () => {
  it.each([
    ['technician', 'employee', true],
    ['technician', 'manager', false],
    ['manager', 'manager', true],
    ['auditor', 'employee', false],
  ] as const)('%s may change the %s account: %s', async (role, theirs, may) => {
    signIn(role)
    const person = {
      id: 7, full_name: 'Other Person', email: 'other@halda.example', role: theirs, site, is_active: true,
      can_sign_in: true, leaving_on: null, department: '', job_title: '', language: 'en', items_held: 0,
    } // prettier-ignore
    fakeServer({
      'GET /api/people/7/': () => ({ body: person }),
      'GET /api/people/7/access-log/': list(),
      'GET /api/assignments/': list(),
      'GET /api/tickets/': list(),
    })
    const page = await open(Person, '/people/7')
    expect(page.get('h1').text()).toBe('Other Person')
    const names = page.findAll('button').map((one) => one.text())
    expect(names.includes('Edit')).toBe(may)
    expect(names.includes('The person is leaving')).toBe(may)
    page.unmount()
  })
})

describe('Modal', () => {
  it('is closed before it goes away, so the browser gives the focus back', async () => {
    const shown = ref(true)
    let closed = 0
    const wrapper = mount(
      defineComponent(() => () => (shown.value ? h(Modal, { title: 'x' }) : h('i'))),
      { attachTo: document.body },
    )
    const dialog = wrapper.get('dialog').element as HTMLDialogElement
    dialog.close = () => void closed++
    shown.value = false
    await nextTick()
    expect(closed).toBe(1)
    wrapper.unmount()
  })
})

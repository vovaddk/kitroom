import { describe, expect, it, vi } from 'vitest'

import { api, ApiError, asForm, ask, whenSignedOut } from '@/api/client'
import { setLanguage } from '@/i18n'
import { explain, fieldError } from '@/i18n/explain'

import { fakeServer, problem } from './fake-server'

const failure = async (request: Promise<unknown>) => {
  const error = await request.then(
    () => null,
    (reason: unknown) => reason,
  )
  expect(error).toBeInstanceOf(ApiError)
  return error as ApiError
}
const person = { params: { path: { id: 5 } } }

describe('client', () => {
  it('sends the CSRF token with changes only', async () => {
    document.cookie = 'csrftoken=abc123'
    const calls = fakeServer({
      'GET /api/sla/': () => ({ body: [] }),
      'POST /api/session/logout/': () => ({ status: 204 }),
    })
    await ask(api.GET('/api/sla/'))
    await ask(api.POST('/api/session/logout/'))
    expect(calls.map((call) => call.headers.get('X-CSRFToken'))).toEqual([null, 'abc123'])
  })

  it('repeats the name of a list in the address', async () => {
    const calls = fakeServer({ 'GET /api/assignments/': () => ({ body: {} }) })
    await ask(api.GET('/api/assignments/', { params: { query: { status: ['active', 'pending'] } } }))
    expect(calls[0]?.query.getAll('status')).toEqual(['active', 'pending'])
  })

  it('turns a refusal into an error with a stable code', async () => {
    fakeServer({
      'GET /api/people/5/': () => problem(409, 'not_in_stock', { meta: { tags: ['NB-1', 'NB-2'] } }),
    })
    const error = await failure(ask(api.GET('/api/people/{id}/', person)))
    expect(error.status).toBe(409)
    expect(explain(error)).toBe('Not in stock any more: NB-1, NB-2.')
    setLanguage('uk')
    expect(explain(error)).toMatch(/[а-яі].*NB-1, NB-2/i)
  })

  it('puts the state in the language of the person', async () => {
    fakeServer({
      'GET /api/people/5/': () => problem(409, 'wrong_state', { meta: { tag: 'NB-1', state: 'in_repair' } }),
    })
    expect(explain(await failure(ask(api.GET('/api/people/{id}/', person))))).toContain('In repair')
  })

  it('explains fields and falls back to the text of the server', async () => {
    fakeServer({
      'GET /api/people/5/': () =>
        problem(400, 'invalid', {
          fields: { email: [{ code: 'unique', detail: 'x' }], name: [{ code: 'brand_new', detail: 'Own words' }] },
        }),
    })
    const error = await failure(ask(api.GET('/api/people/{id}/', person)))
    expect(fieldError(error, 'email')).toBe('This is already used.')
    expect(fieldError(error, 'name')).toBe('Own words')
    expect(fieldError(error, 'other')).toBe('')
  })

  it('tells when the network or the answer is broken', async () => {
    vi.stubGlobal('fetch', () => Promise.reject(new TypeError('offline')))
    expect((await failure(ask(api.GET('/api/sla/')))).code).toBe('no_connection')
    vi.stubGlobal('fetch', () => Promise.resolve(new Response('<h1>502</h1>', { status: 502 })))
    expect((await failure(ask(api.GET('/api/sla/')))).code).toBe('server_error')
  })

  it('reports a session that ended', async () => {
    const ended = vi.fn()
    whenSignedOut(ended)
    fakeServer({
      'GET /api/sla/': () => problem(401, 'not_authenticated'),
      'GET /api/sites/': () => problem(403, 'permission_denied'),
    })
    await failure(ask(api.GET('/api/sites/')))
    expect(ended).not.toHaveBeenCalled()
    await failure(ask(api.GET('/api/sla/')))
    expect(ended).toHaveBeenCalledOnce()
  })

  it('packs files under one name', () => {
    const files = [new File(['1'], 'a.txt'), new File(['2'], 'b.txt')]
    const form = asForm({ body: 'Hi', internal: false, files, nothing: undefined })
    expect(form.getAll('files')).toHaveLength(2)
    expect(form.get('internal')).toBe('false')
    expect(form.has('nothing')).toBe(false)
  })
})

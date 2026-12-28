import { vi } from 'vitest'

type Reply = { status?: number; body?: unknown }
export type Call = { method: string; path: string; query: URLSearchParams; body: unknown; headers: Headers }

/** Answers `fetch` in tests. Routes are "GET /api/people/". An unknown address fails the test. */
export function fakeServer(routes: Record<string, (call: Call) => Reply | Promise<Reply>>) {
  const calls: Call[] = []
  vi.stubGlobal('fetch', async (request: Request) => {
    const url = new URL(request.url)
    const isJson = request.headers.get('content-type')?.includes('json')
    const call: Call = {
      method: request.method,
      path: url.pathname,
      query: url.searchParams,
      body: isJson ? JSON.parse((await request.text()) || 'null') : null,
      headers: request.headers,
    }
    calls.push(call)
    const route = routes[`${call.method} ${call.path}`]
    if (!route) throw new Error(`No answer is prepared for ${call.method} ${call.path}`)
    const { status = 200, body = {} } = await route(call)
    return new Response(status === 204 ? null : JSON.stringify(body), {
      status,
      headers: { 'Content-Type': 'application/json' },
    })
  })
  return calls
}

export const problem = (status: number, code: string, more: object = {}): Reply => ({
  status,
  body: { code, detail: `English text of ${code}`, fields: {}, meta: {}, ...more },
})

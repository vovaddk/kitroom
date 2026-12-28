import createClient, { type Middleware } from 'openapi-fetch'

import type { components, paths } from './schema'

export type Schemas = components['schemas']
export type Page<T> = { count: number; page: number; pages: number; results: T[] }

/** Every refusal of the server. `code` is stable and gets translated, `detail` is English. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    detail: string,
    readonly fields: Record<string, { code: string; detail: string }[]> = {},
    readonly meta: Record<string, unknown> = {},
  ) {
    super(detail)
  }
}

function cookie(name: string): string {
  const found = document.cookie.split('; ').find((one) => one.startsWith(`${name}=`))
  return found ? decodeURIComponent(found.slice(name.length + 1)) : ''
}

let onSignedOut = () => {}
/** Called when the server no longer knows the session, for example after access was revoked. */
export function whenSignedOut(action: () => void) {
  onSignedOut = action
}

const middleware: Middleware = {
  onRequest({ request }) {
    if (request.method !== 'GET') request.headers.set('X-CSRFToken', cookie('csrftoken'))
    return request
  },
}

export const api = createClient<paths>({
  baseUrl: typeof location === 'undefined' ? '' : location.origin,
  querySerializer: { array: { style: 'form', explode: true } },
  fetch: (request) => globalThis.fetch(request),
})
api.use(middleware)

type Answer<T> = { data?: T; error?: unknown; response: Response }

function toError(response: Response, body: unknown): ApiError {
  const problem = (body && typeof body === 'object' ? body : {}) as Partial<Schemas['Problem']>
  return new ApiError(
    response.status,
    // An address that no view knows is answered with a page and not with JSON.
    problem.code ?? (response.status === 404 ? 'not_found' : 'server_error'),
    problem.detail ?? response.statusText,
    problem.fields as ApiError['fields'],
    problem.meta,
  )
}

/** Turns an answer into its data, or throws an `ApiError`. */
export async function ask<T>(request: Promise<Answer<T>>): Promise<T> {
  let answer: Answer<T>
  try {
    answer = await request
  } catch {
    throw new ApiError(0, 'no_connection', 'The server cannot be reached.')
  }
  if (answer.response.ok) return answer.data as T
  const error = toError(answer.response, answer.error)
  if (error.code === 'not_authenticated') onSignedOut()
  throw error
}

/** Files travel as multipart, not as JSON. */
export function asForm(fields: Record<string, string | boolean | File | File[] | undefined>) {
  const form = new FormData()
  for (const [name, value] of Object.entries(fields)) {
    if (value === undefined) continue
    for (const one of Array.isArray(value) ? value : [value]) {
      form.append(name, one instanceof File ? one : String(one))
    }
  }
  return form
}

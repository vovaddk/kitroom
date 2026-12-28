import type { ApiError } from '@/api/client'

import { i18n } from './index'

const has = (key: string) => i18n.global.te(key, 'en')
const say = (key: string, values: Record<string, unknown> = {}) => i18n.global.t(key, values)

function readable(meta: Record<string, unknown>): Record<string, unknown> {
  const values: Record<string, unknown> = { ...meta }
  if (Array.isArray(meta.tags)) values.tags = meta.tags.join(', ')
  if (typeof meta.state === 'string') values.state = say(`state.${meta.state}`)
  return values
}

function byCode(code: string, detail: string, meta: Record<string, unknown> = {}): string {
  for (const group of ['error', 'field']) {
    if (has(`${group}.${code}`)) return say(`${group}.${code}`, readable(meta))
  }
  return detail
}

/** The whole error in the language of the person. Unknown codes fall back to English. */
export function explain(error: ApiError): string {
  if (error.code !== 'invalid') return byCode(error.code, error.message, error.meta)
  const first = Object.values(error.fields)[0]?.[0]
  return first ? byCode(first.code, first.detail) : say('error.invalid')
}

/** The error of one form field, or an empty string. In a list, "files.2" belongs to "files". */
export function fieldError(error: ApiError | null, name: string): string {
  const key = Object.keys(error?.fields ?? {}).find((one) => one === name || one.startsWith(`${name}.`))
  const found = key ? error?.fields[key]?.[0] : undefined
  return found ? byCode(found.code, found.detail) : ''
}

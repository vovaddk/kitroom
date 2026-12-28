import { useQueryClient } from '@tanstack/vue-query'
import { ref, shallowRef } from 'vue'

import { ApiError } from '@/api/client'
import { explain } from '@/i18n/explain'
import { useToasts } from '@/toasts'

type Options<R> = {
  /** What to say after success. */
  done?: (result: R) => string
  /** Forms show the error next to the fields, buttons in a message at the edge. */
  inline?: boolean
  /** The form belongs to a state that may be gone after a refusal, and then goes with it. */
  mayVanish?: boolean
}

/** A change on the server: blocks double clicks, shows errors, refreshes what is on screen. */
export function useAction<A extends unknown[], R>(
  work: (...values: A) => Promise<R>,
  options: Options<R> = {},
) {
  const queries = useQueryClient()
  const toasts = useToasts()
  const busy = ref(false)
  const error = shallowRef<ApiError | null>(null)

  async function run(...values: A): Promise<R | undefined> {
    if (busy.value) return undefined
    busy.value = true
    error.value = null
    try {
      const result = await work(...values)
      if (options.done) toasts.show(options.done(result))
      void queries.invalidateQueries()
      return result
    } catch (problem) {
      if (!(problem instanceof ApiError)) throw problem
      error.value = problem
      const vanishes = options.mayVanish && problem.status === 409
      if (!options.inline || vanishes) toasts.show(explain(problem), true)
      // Somebody else was faster: show how things are now.
      if (problem.status === 409 || problem.status === 404) void queries.invalidateQueries()
      return undefined
    } finally {
      busy.value = false
    }
  }
  return { run, busy, error, clear: () => (error.value = null) }
}

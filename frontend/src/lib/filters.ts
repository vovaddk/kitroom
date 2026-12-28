import { computed, type WritableComputedRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'

/** Filters live in the address, so a filtered list can be sent to a colleague. */
export function useFilters() {
  const route = useRoute()
  const router = useRouter()

  function one(name: string): WritableComputedRef<string> {
    return computed({
      get: () => {
        const value = route.query[name]
        return typeof value === 'string' ? value : ''
      },
      set: (value) => {
        const query = { ...route.query, [name]: value || undefined }
        if (name !== 'page') delete query.page
        void router.replace({ query })
      },
    })
  }
  const pageText = one('page')
  const page = computed({
    get: () => Math.max(1, Number.parseInt(pageText.value, 10) || 1),
    set: (value) => (pageText.value = value > 1 ? String(value) : ''),
  })
  return { one, page }
}

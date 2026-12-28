import { useQuery } from '@tanstack/vue-query'

import { api, ask } from '@/api/client'

/** Short lists that change rarely. */
const rarely = { staleTime: 5 * 60_000 }

export const useSites = () =>
  useQuery({ queryKey: ['sites'], queryFn: () => ask(api.GET('/api/sites/')), ...rarely })
export const useLocations = () =>
  useQuery({ queryKey: ['locations'], queryFn: () => ask(api.GET('/api/locations/')), ...rarely })
export const useCategories = () =>
  useQuery({ queryKey: ['categories'], queryFn: () => ask(api.GET('/api/categories/')), ...rarely })
export const useModels = () =>
  useQuery({ queryKey: ['models'], queryFn: () => ask(api.GET('/api/models/')), ...rarely })

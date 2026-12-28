<script setup lang="ts">
import { keepPreviousData, useQuery } from '@tanstack/vue-query'
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api, ask, type Schemas } from '@/api/client'
import { useFilters } from '@/lib/filters'
import { useCategories, useSites } from '@/lib/lists'
import { useSession } from '@/session'
import AssetTable from '@/ui/AssetTable.vue'
import Field from '@/ui/Field.vue'
import Loaded from '@/ui/Loaded.vue'
import PageHead from '@/ui/PageHead.vue'
import Pager from '@/ui/Pager.vue'
import SearchInput from '@/ui/SearchInput.vue'

const session = useSession()
const router = useRouter()
const { one, page } = useFilters()
const q = one('q')
const state = one('state')
const category = one('category')
const site = one('site')
const warranty = one('warranty')
const picked = ref<number[]>([])

const states: Schemas['AssetState'][] = [
  'in_stock', 'awaiting', 'issued', 'returning', 'in_repair', 'lost', 'retired',
] // prettier-ignore
const filter = computed(() => ({
  q: q.value || undefined,
  state: state.value ? [state.value as Schemas['AssetState']] : undefined,
  category: Number(category.value) || undefined,
  site: Number(site.value) || undefined,
  warranty_days: Number(warranty.value) || undefined,
}))
const list = useQuery({
  queryKey: computed(() => ['assets', filter.value, page.value]),
  queryFn: () =>
    ask(api.GET('/api/assets/', { params: { query: { ...filter.value, page: page.value } } })),
  placeholderData: keepPreviousData,
})
const categories = useCategories()
const sites = useSites()

const exportLink = computed(() => {
  const query = new URLSearchParams()
  for (const [name, value] of Object.entries(filter.value)) {
    if (value !== undefined) query.set(name, String(value))
  }
  return `/api/assets/export.csv/?${query}`
})
const open = (name: 'labels' | 'handover-new') =>
  router.push({ name, query: { ids: picked.value.join(',') } })
</script>

<template>
  <div class="view">
    <PageHead :title="$t('equipment.title')">
      <a :href="exportLink" class="btn" download>{{ $t('equipment.export') }}</a>
      <template v-if="session.isIt">
        <RouterLink to="/equipment/import" class="btn">{{ $t('equipment.import') }}</RouterLink>
        <RouterLink to="/equipment/new" class="btn btn-main">{{ $t('equipment.add') }}</RouterLink>
      </template>
    </PageHead>

    <form class="filters" role="search" @submit.prevent>
      <Field v-slot="{ field }" class="wide" :label="$t('equipment.search')" :hint="$t('equipment.searchHint')">
        <SearchInput v-bind="field" v-model="q" />
      </Field>
      <Field v-slot="{ field }" :label="$t('asset.state')">
        <select v-bind="field" v-model="state" class="input">
          <option value="">{{ $t('app.any') }}</option>
          <option v-for="value in states" :key="value" :value="value">{{ $t(`state.${value}`) }}</option>
        </select>
      </Field>
      <Field v-slot="{ field }" :label="$t('asset.category')">
        <select v-bind="field" v-model="category" class="input">
          <option value="">{{ $t('app.any') }}</option>
          <option v-for="item in categories.data.value" :key="item.id" :value="String(item.id)">
            {{ item.name }}
          </option>
        </select>
      </Field>
      <Field v-slot="{ field }" :label="$t('asset.office')">
        <select v-bind="field" v-model="site" class="input">
          <option value="">{{ $t('app.any') }}</option>
          <option v-for="item in sites.data.value" :key="item.id" :value="String(item.id)">
            {{ item.name }}
          </option>
        </select>
      </Field>
      <Field v-slot="{ field }" :label="$t('equipment.warrantyFilter')">
        <select v-bind="field" v-model="warranty" class="input">
          <option value="">{{ $t('app.any') }}</option>
          <option v-for="days in ['30', '90', '180']" :key="days" :value="days">
            {{ $t('equipment.within', { n: days }) }}
          </option>
        </select>
      </Field>
    </form>

    <div v-if="picked.length" class="picked row">
      <strong role="status">{{ $t('equipment.picked', picked.length) }}</strong>
      <button type="button" class="btn btn-small" @click="open('labels')">
        {{ $t('equipment.printLabels') }}
      </button>
      <button v-if="session.isIt" type="button" class="btn btn-small" @click="open('handover-new')">
        {{ $t('equipment.handOver') }}
      </button>
      <button type="button" class="btn btn-small btn-plain" @click="picked = []">
        {{ $t('equipment.clearPick') }}
      </button>
    </div>

    <Loaded
      v-slot="{ data }"
      :query="{ data: list.data.value, error: list.error.value, refetch: list.refetch }"
    >
      <AssetTable v-if="data.results.length" v-model:picked="picked" :rows="data.results" pickable />
      <p v-else class="sheet">{{ $t('equipment.empty') }}</p>
      <Pager v-model="page" :data="data" />
    </Loaded>
  </div>
</template>

<style scoped>
.picked {
  position: sticky;
  z-index: 3;
  top: 0;
  padding: var(--s2) var(--s4);
  color: var(--tape-ink);
  background: var(--tape);
}
.picked .btn {
  color: var(--tape-ink);
  background: transparent;
  border-color: var(--tape-ink);
}
.picked .btn-plain {
  border-color: transparent;
}
.picked .btn:hover {
  background: rgb(0 0 0 / 0.1);
}
.picked .btn:focus-visible {
  outline-color: var(--tape-ink);
}
</style>

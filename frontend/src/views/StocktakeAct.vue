<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { useRoute } from 'vue-router'

import { api, ask, type Schemas } from '@/api/client'
import { useFormat } from '@/lib/format'
import CountTable from '@/ui/CountTable.vue'
import Loaded from '@/ui/Loaded.vue'
import PageHead from '@/ui/PageHead.vue'

const route = useRoute()
const format = useFormat()
const id = Number(route.params.id)
const params = { path: { id } }
const count = useQuery({
  queryKey: ['stocktakes', id],
  queryFn: () => ask(api.GET('/api/stocktakes/{id}/', { params })),
})
const differences = useQuery({
  queryKey: ['stocktakes', id, 'differences'],
  queryFn: async () => {
    const rows: Schemas['StocktakeItem'][] = []
    // An act must be complete, so all pages are read.
    const result: Schemas['StocktakeResult'][] = ['missing', 'unexpected', 'unknown', 'moved']
    for (let page = 1, pages = 1; page <= pages; page++) {
      const part = await ask(
        api.GET('/api/stocktakes/{id}/items/', {
          params: { ...params, query: { result, page, page_size: 100 } },
        }),
      )
      rows.push(...part.results)
      pages = part.pages
    }
    return rows
  },
})
const print = () => window.print()
</script>

<template>
  <div class="view">
    <Loaded
      v-slot="{ data }"
      :query="{ data: count.data.value, error: count.error.value, refetch: count.refetch }"
    >
      <PageHead :title="$t('count.act')" :lead="$t('count.actNo', { id: data.id })">
        <a class="btn" :href="`/api/stocktakes/${id}/act.csv/`" download>{{ $t('count.actCsv') }}</a>
        <button type="button" class="btn btn-main" @click="print">{{ $t('count.actPrint') }}</button>
      </PageHead>
      <dl class="sheet facts">
        <div><dt>{{ $t('count.office') }}</dt><dd>{{ data.site.name }}</dd></div>
        <div><dt>{{ $t('count.place') }}</dt><dd>{{ data.location?.name ?? $t('count.wholeOffice') }}</dd></div>
        <div><dt>{{ $t('count.from') }}</dt><dd>{{ format.moment(data.opened_at) }}</dd></div>
        <div><dt>{{ $t('count.to') }}</dt><dd>{{ format.moment(data.closed_at) }}</dd></div>
        <div><dt>{{ $t('count.by') }}</dt><dd>{{ data.opened_by.full_name }}</dd></div>
        <div>
          <dt>{{ $t('count.result.found') }}</dt>
          <dd>{{ $t('count.seen', { found: data.counts.found, expected: data.counts.expected }) }}</dd>
        </div>
      </dl>
      <section class="stack" aria-labelledby="diff">
        <h2 id="diff">{{ $t('count.differences') }}</h2>
        <CountTable v-if="differences.data.value?.length" :rows="differences.data.value" :caption="$t('count.differences')" />
        <p v-else-if="differences.data.value" class="note good">{{ $t('count.noDifferences') }}</p>
      </section>
      <div class="signs">
        <p>{{ $t('count.signIt') }}</p>
        <p>{{ $t('count.signHead') }}</p>
      </div>
    </Loaded>
  </div>
</template>

<style scoped>
.signs {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr));
  gap: var(--s6);
  margin-top: var(--s6);
}
.signs p {
  padding-top: var(--s2);
  border-top: 1px solid var(--ink);
}
</style>

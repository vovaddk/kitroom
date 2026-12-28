<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'

import { api, ask, type Schemas } from '@/api/client'
import { useFormat } from '@/lib/format'
import Loaded from '@/ui/Loaded.vue'
import PageHead from '@/ui/PageHead.vue'
import TicketTable from '@/ui/TicketTable.vue'
import { useSession } from '@/session'

const session = useSession()
const format = useFormat()
const desk = useQuery({
  queryKey: ['reports', 'desk'],
  queryFn: () => ask(api.GET('/api/reports/desk/')),
  refetchInterval: 60_000,
})
const next = useQuery({
  queryKey: ['tickets', 'next'],
  queryFn: () =>
    ask(
      api.GET('/api/tickets/', {
        params: { query: { open: true, ordering: ['resolve_due'], page_size: 6 } },
      }),
    ),
})

type Tile = { key: 'overdue' | 'unassigned' | 'returns' | 'offers' | 'leaving' | 'warranty'; count: number; to: string; loud?: boolean }
function tiles(data: Schemas['Desk']): Tile[] {
  return [
    { key: 'overdue', count: data.tickets_overdue, to: '/tickets?overdue=1', loud: true },
    { key: 'unassigned', count: data.tickets_unassigned, to: '/tickets?unassigned=1' },
    { key: 'returns', count: data.returns_waiting, to: '/handovers?status=returning' },
    { key: 'offers', count: data.offers_waiting, to: '/handovers?status=pending' },
    { key: 'leaving', count: data.leaving, to: '/leaving' },
    { key: 'warranty', count: data.warranty_30_days, to: '/equipment?warranty=30' },
  ]
}
const states: Schemas['AssetState'][] = [
  'in_stock', 'issued', 'awaiting', 'returning', 'in_repair', 'lost', 'retired',
] // prettier-ignore
const amount = (data: Schemas['Desk'], state: string) =>
  Number((data.assets as Record<string, number>)[state] ?? 0)
</script>

<template>
  <div class="view">
    <PageHead :title="$t('desk.title')">
      <RouterLink v-if="session.isIt" to="/handovers/new" class="btn btn-main">
        {{ $t('handover.new') }}
      </RouterLink>
    </PageHead>
    <Loaded
      v-slot="{ data }"
      :query="{ data: desk.data.value, error: desk.error.value, refetch: desk.refetch }"
    >
      <ul class="tiles">
        <li v-for="tile in tiles(data)" :key="tile.key">
          <RouterLink
            :to="tile.to"
            class="tile"
            :class="{ loud: tile.loud && tile.count, calm: !tile.count }"
          >
            <span class="figure">{{ format.number(tile.count) }}</span>
            <span>{{ $t(`desk.${tile.key}`) }}</span>
          </RouterLink>
        </li>
      </ul>
      <div class="columns">
        <section class="stack" aria-labelledby="next">
          <h2 id="next">{{ $t('desk.next') }}</h2>
          <TicketTable v-if="next.data.value?.results.length" :rows="next.data.value.results" />
          <p v-else-if="next.data.value" class="sheet">{{ $t('desk.calm') }}</p>
        </section>
        <section class="stack" aria-labelledby="stock">
          <h2 id="stock">{{ $t('desk.stock') }}</h2>
          <ul class="sheet rows">
            <li v-for="state in states" :key="state" class="row spread">
              <RouterLink :to="`/equipment?state=${state}`">{{ $t(`state.${state}`) }}</RouterLink>
              <strong>{{ format.number(amount(data, state)) }}</strong>
            </li>
          </ul>
        </section>
      </div>
    </Loaded>
  </div>
</template>

<style scoped>
.tiles {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(9.5rem, 45%), 1fr));
  gap: var(--s2);
}
.tile {
  display: grid;
  align-content: space-between;
  gap: var(--s2);
  height: 100%;
  min-height: 8rem;
  padding: var(--s3) var(--s4);
  color: var(--ink);
  background: var(--paper);
  border: 1px solid var(--line);
  border-top: 6px solid var(--act);
  text-decoration: none;
  line-height: 1.25;
}
.tile:hover {
  background: var(--paper-2);
}
.figure {
  font-family: var(--head);
  font-size: 3.6rem;
  font-weight: 800;
  line-height: 0.85;
}
.tile.calm {
  border-top-color: var(--line);
}
.tile.calm .figure {
  color: var(--ink-2);
}
.tile.loud {
  color: var(--tape-ink);
  background: var(--tape);
  border-color: var(--tape);
}
</style>

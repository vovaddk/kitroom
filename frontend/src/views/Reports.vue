<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { ref } from 'vue'

import { api, ask, type Schemas } from '@/api/client'
import { useAction } from '@/lib/action'
import { useFormat } from '@/lib/format'
import AssetTable from '@/ui/AssetTable.vue'
import PageHead from '@/ui/PageHead.vue'
import TableBox from '@/ui/TableBox.vue'
import TicketTable from '@/ui/TicketTable.vue'

const format = useFormat()
const warranty = useQuery({
  meta: { part: true },
  queryKey: ['assets', 'warranty'],
  queryFn: () =>
    ask(
      api.GET('/api/assets/', {
        params: { query: { warranty_days: 90, ordering: ['warranty_until'], page_size: 10 } },
      }),
    ),
})
const breaking = useQuery({
  meta: { part: true },
  queryKey: ['reports', 'reliability'],
  queryFn: () => ask(api.GET('/api/reports/reliability/', { params: { query: { min_assets: 5 } } })),
})
const overdue = useQuery({
  meta: { part: true },
  queryKey: ['tickets', 'overdue'],
  queryFn: () =>
    ask(
      api.GET('/api/tickets/', {
        params: { query: { overdue: true, ordering: ['resolve_due'], page_size: 10 } },
      }),
    ),
})
const ledger = ref<Schemas['LedgerCheck'] | null>(null)
const check = useAction(async () => {
  ledger.value = await ask(api.GET('/api/reports/ledger/'))
})
</script>

<template>
  <div class="view">
    <PageHead :title="$t('report.title')" />

    <section class="stack" aria-labelledby="overdue">
      <h2 id="overdue">{{ $t('report.overdue') }}</h2>
      <template v-if="overdue.data.value">
        <TicketTable v-if="overdue.data.value.count" :rows="overdue.data.value.results" />
        <p v-else class="sheet">{{ $t('report.noOverdue') }}</p>
        <p v-if="overdue.data.value.pages > 1">
          <RouterLink to="/tickets?overdue=1">{{ $t('pager.count', overdue.data.value.count) }}</RouterLink>
        </p>
      </template>
    </section>

    <section class="stack" aria-labelledby="warranty">
      <h2 id="warranty">{{ $t('report.warranty') }}</h2>
      <p class="muted">{{ $t('report.warrantyLead') }}</p>
      <template v-if="warranty.data.value">
        <AssetTable v-if="warranty.data.value.count" :rows="warranty.data.value.results" />
        <p v-else class="sheet">{{ $t('report.noWarranty') }}</p>
        <p v-if="warranty.data.value.pages > 1">
          <RouterLink to="/equipment?warranty=90">{{ $t('pager.count', warranty.data.value.count) }}</RouterLink>
        </p>
      </template>
    </section>

    <section class="stack" aria-labelledby="breaking">
      <h2 id="breaking">{{ $t('report.breaking') }}</h2>
      <p class="muted">{{ $t('report.breakingLead') }} {{ $t('report.minAssets') }}</p>
      <template v-if="breaking.data.value">
        <TableBox
          v-if="breaking.data.value.length"
          :caption="$t('report.breaking')"
          :heads="[$t('asset.model'), $t('report.per100'), $t('report.problems'), $t('report.repairs'), $t('report.items')]"
        >
          <tr v-for="row in breaking.data.value.slice(0, 15)" :key="row.model_id">
            <th scope="row">
              {{ row.model_name }}<span class="small muted sub">{{ row.category_name }}</span>
            </th>
            <td :data-label="$t('report.per100')">
              <span class="meter">
                <strong>{{ format.number(row.problems_per_100) }}</strong>
                <span
                  class="bar"
                  aria-hidden="true"
                  :style="{ '--part': row.problems_per_100 / (breaking.data.value[0]?.problems_per_100 || 1) }"
                ></span>
              </span>
            </td>
            <td :data-label="$t('report.problems')">{{ format.number(row.problems) }}</td>
            <td :data-label="$t('report.repairs')">{{ format.number(row.repairs) }}</td>
            <td :data-label="$t('report.items')">{{ format.number(row.assets) }}</td>
          </tr>
        </TableBox>
        <p v-else class="sheet">{{ $t('report.noBreaking') }}</p>
      </template>
    </section>

    <section class="sheet stack" aria-labelledby="ledger">
      <h2 id="ledger">{{ $t('report.ledger') }}</h2>
      <p>{{ $t('report.ledgerLead') }}</p>
      <div>
        <button type="button" class="btn" :aria-disabled="check.busy.value" @click="check.run()">
          {{ $t('report.ledgerRun') }}
        </button>
      </div>
      <div role="status">
        <p v-if="ledger?.ok" class="note good">
          {{
            $t('report.ledgerOk', {
              assets: format.number(ledger.assets),
              movements: format.number(ledger.movements),
            })
          }}
        </p>
        <div v-else-if="ledger" class="note bad">
          <p>{{ $t('report.ledgerBad') }}</p>
          <ul>
            <li v-for="one in ledger.differences" :key="`${one.asset_id}${one.problem}`">
              <RouterLink :to="`/equipment/${one.asset_id}`">{{ one.tag }}</RouterLink>:
              {{ $t(`report.difference.${one.problem}`) }}
            </li>
          </ul>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.sub {
  display: block;
  font-weight: 400;
}
.meter {
  display: grid;
  grid-template-columns: 3.5rem minmax(4rem, 14rem);
  align-items: center;
  gap: var(--s2);
}
.bar {
  height: 0.9rem;
  background: linear-gradient(var(--tape) 0 0) no-repeat 0 0 / calc(var(--part) * 100%) 100%;
  border-left: 2px solid var(--ink);
}
</style>

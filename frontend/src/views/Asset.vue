<script setup lang="ts">
import { keepPreviousData, useQuery } from '@tanstack/vue-query'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'

import { api, ask, type Schemas } from '@/api/client'
import { useAction } from '@/lib/action'
import { daysUntil, useFormat } from '@/lib/format'
import { useSession } from '@/session'
import AssetActions from '@/ui/AssetActions.vue'
import Loaded from '@/ui/Loaded.vue'
import PageHead from '@/ui/PageHead.vue'
import Pager from '@/ui/Pager.vue'
import PaperActions from '@/ui/PaperActions.vue'
import StateBadge from '@/ui/StateBadge.vue'
import TagLabel from '@/ui/TagLabel.vue'

const { t } = useI18n()
const route = useRoute()
const session = useSession()
const format = useFormat()
const id = Number(route.params.id)
const params = { path: { id } }

const asset = useQuery({
  queryKey: ['assets', id],
  queryFn: () => ask(api.GET('/api/assets/{id}/', { params })),
})
const page = ref(1)
const history = useQuery({
  meta: { part: true },
  queryKey: computed(() => ['assets', id, 'history', page.value]),
  queryFn: () =>
    ask(api.GET('/api/assets/{id}/history/', { params: { ...params, query: { page: page.value } } })),
  placeholderData: keepPreviousData,
})
const open = useQuery({
  meta: { part: true },
  queryKey: ['assets', id, 'paper'],
  queryFn: () =>
    ask(
      api.GET('/api/assignments/', {
        params: { query: { asset: id, status: ['pending', 'active', 'returning'] } },
      }),
    ),
})
const paper = computed(() => open.data.value?.results[0])
const tickets = useQuery({
  meta: { part: true },
  queryKey: ['tickets', 'asset', id],
  queryFn: () => ask(api.GET('/api/tickets/', { params: { query: { asset: id, page_size: 5 } } })),
})

const check = ref<Schemas['LedgerCheck'] | null>(null)
const verify = useAction(async () => {
  check.value = await ask(api.GET('/api/assets/{id}/verify/', { params }))
})
/** Where a step went, when the place or the person changed. */
function change(step: Schemas['Movement']): string {
  const from = step.from_holder?.full_name ?? step.from_location.name
  const to = step.to_holder?.full_name ?? step.to_location.name
  return from === to || step.kind === 'registered' ? to : `${from} → ${to}`
}
/** What was corrected: "Inventory number: KR-1 → KR-2". */
function corrections(step: Schemas['Movement']): string[] {
  return Object.entries(step.changes).map(([name, values]) => {
    const [before, after] = values.map((value) =>
      name.endsWith('_on') || name.endsWith('_until') ? format.day(value || null) : value || '—',
    )
    return `${t(`import.column.${name}`)}: ${before} → ${after}`
  })
}
</script>

<template>
  <div class="view">
    <Loaded
      v-slot="{ data }"
      :query="{ data: asset.data.value, error: asset.error.value, refetch: asset.refetch }"
    >
      <PageHead :title="data.model_name">
        <template #above><TagLabel :tag="data.tag" big /></template>
        <RouterLink :to="{ name: 'labels', query: { ids: data.id } }" class="btn">
          {{ $t('equipment.printLabels') }}
        </RouterLink>
        <template v-if="session.isIt">
          <RouterLink :to="`/equipment/${data.id}/edit`" class="btn">{{ $t('app.edit') }}</RouterLink>
          <RouterLink
            v-if="data.state === 'in_stock'"
            :to="{ name: 'handover-new', query: { ids: data.id } }"
            class="btn btn-main"
          >
            {{ $t('handover.new') }}
          </RouterLink>
        </template>
      </PageHead>

      <section class="sheet stack">
        <dl class="facts">
          <div>
            <dt>{{ $t('asset.state') }}</dt>
            <dd><StateBadge :state="data.state" /></dd>
          </div>
          <div>
            <dt>{{ $t('asset.holder') }}</dt>
            <dd>
              <RouterLink v-if="paper" :to="`/people/${paper.holder.id}`">
                {{ paper.holder.full_name }}
              </RouterLink>
              <template v-else>—</template>
            </dd>
          </div>
          <div>
            <dt>{{ $t('asset.place') }}</dt>
            <dd>{{ data.location.name }}, {{ data.location.site_name }}</dd>
          </div>
          <div>
            <dt>{{ $t('asset.warranty') }}</dt>
            <dd>
              {{ format.day(data.warranty_until) }}
              <span
                v-if="data.warranty_until && daysUntil(data.warranty_until) < 0"
                class="small muted"
              >
                ({{ $t('asset.warrantyOver') }})
              </span>
            </dd>
          </div>
          <div>
            <dt>{{ $t('asset.serial') }}</dt>
            <dd class="mono">{{ data.serial || '—' }}</dd>
          </div>
          <div>
            <dt>{{ $t('asset.category') }}</dt>
            <dd>{{ data.category_name }}</dd>
          </div>
          <div>
            <dt>{{ $t('asset.bought') }}</dt>
            <dd>{{ format.day(data.purchased_on) }}</dd>
          </div>
        </dl>
        <p v-if="data.notes" class="prose">{{ data.notes }}</p>
        <div v-if="session.isIt" class="row no-print">
          <PaperActions v-if="paper" :key="paper.status" :paper="paper" />
          <AssetActions :asset="data" />
        </div>
      </section>

      <div class="columns">
        <section class="stack" aria-labelledby="history">
          <div class="row spread">
            <h2 id="history">{{ $t('asset.history') }}</h2>
            <button type="button" class="btn btn-small no-print" @click="verify.run()">
              {{ $t('asset.verify') }}
            </button>
          </div>
          <p class="muted">{{ $t('asset.historyLead') }}</p>
          <div role="status">
            <p v-if="check" class="note" :class="check.ok ? 'good' : 'bad'">
              {{ check.ok ? $t('asset.verifyOk', check.movements) : $t('asset.verifyBad') }}
            </p>
          </div>
          <template v-if="history.data.value">
            <ol class="steps" :start="history.data.value.results[0]?.seq" reversed>
              <li v-for="step in history.data.value.results" :key="step.id">
                <span class="seq mono" aria-hidden="true">{{ step.seq }}</span>
                <div>
                  <strong>{{ $t(`movement.${step.kind}`) }}</strong>
                  <ul v-if="step.kind === 'corrected'">
                    <li v-for="line in corrections(step)" :key="line">{{ line }}</li>
                  </ul>
                  <p v-else>{{ change(step) }}</p>
                  <p v-if="step.note" class="prose">“{{ step.note }}”</p>
                  <p class="small muted">
                    {{ format.moment(step.created_at) }},
                    {{ $t('asset.by', { name: step.actor?.full_name ?? $t('asset.system') }) }}
                  </p>
                </div>
              </li>
            </ol>
            <Pager v-if="history.data.value.pages > 1" v-model="page" :data="history.data.value" />
          </template>
        </section>

        <section class="stack" aria-labelledby="problems">
          <h2 id="problems">{{ $t('ticket.title') }}</h2>
          <p v-if="tickets.data.value && !tickets.data.value.count" class="sheet">{{ $t('ticket.empty') }}</p>
          <ul v-else class="sheet rows">
            <li v-for="ticket in tickets.data.value?.results" :key="ticket.id">
              <RouterLink :to="`/tickets/${ticket.id}`">{{ ticket.title }}</RouterLink>
              <p class="small muted">
                {{ $t(`ticketStatus.${ticket.status}`) }}, {{ format.moment(ticket.created_at) }}
              </p>
            </li>
          </ul>
        </section>
      </div>
    </Loaded>
  </div>
</template>

<style scoped>
.steps {
  list-style: none;
}
.steps li {
  display: grid;
  grid-template-columns: 2.6rem minmax(0, 1fr);
  gap: var(--s3);
  padding-bottom: var(--s5);
  position: relative;
}
.steps li:not(:last-child)::before {
  content: '';
  position: absolute;
  left: 1.25rem;
  top: 2.2rem;
  bottom: 0;
  border-left: 2px solid var(--line-strong);
}
.seq {
  display: grid;
  place-items: center;
  width: 2.6rem;
  height: 2.1rem;
  color: var(--cage-ink);
  background: var(--cage-2);
  border-radius: 2px;
}
</style>

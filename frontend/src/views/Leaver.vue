<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'

import { api, ask } from '@/api/client'
import { useAction } from '@/lib/action'
import { daysUntil, useFormat } from '@/lib/format'
import { useSession } from '@/session'
import Confirm from '@/ui/Confirm.vue'
import Loaded from '@/ui/Loaded.vue'
import PageHead from '@/ui/PageHead.vue'
import PaperTable from '@/ui/PaperTable.vue'
import TicketTable from '@/ui/TicketTable.vue'

const { t } = useI18n()
const route = useRoute()
const session = useSession()
const format = useFormat()
const params = { path: { id: Number(route.params.id) } }
const list = useQuery({
  queryKey: ['leaving', params.path.id],
  queryFn: () => ask(api.GET('/api/offboardings/{id}/', { params })),
})
const asking = ref(false)
const complete = useAction(() => ask(api.POST('/api/offboardings/{id}/complete/', { params })), {
  inline: true,
  done: () => t('leaving.completed'),
})
const cancel = useAction(() => ask(api.POST('/api/offboardings/{id}/cancel/', { params })), {
  done: () => t('leaving.cancelled'),
})
</script>

<template>
  <div class="view">
    <Loaded
      v-slot="{ data }"
      :query="{ data: list.data.value, error: list.error.value, refetch: list.refetch }"
    >
      <PageHead :title="data.person.full_name" :lead="[data.person.job_title, data.person.department].filter(Boolean).join(', ')">
        <template v-if="session.isManager && data.status === 'open'">
          <button type="button" class="btn" @click="cancel.run()">{{ $t('leaving.cancel') }}</button>
          <button
            type="button"
            class="btn btn-main"
            :disabled="data.missing > 0"
            @click="asking = true"
          >
            {{ $t('leaving.complete') }}
          </button>
        </template>
      </PageHead>

      <div class="big" :class="{ done: !data.missing }">
        <strong>{{ $t('leaving.missing', data.missing) }}</strong>
        <span>
          {{ $t('leaving.lastDay') }}: {{ format.day(data.last_day) }}<template v-if="data.status === 'open'">,
            {{ daysUntil(data.last_day) < 0 ? $t('leaving.late') : $t('leaving.daysLeft', daysUntil(data.last_day)) }}
          </template>
        </span>
        <span v-if="data.status !== 'open'" class="badge">{{ $t(`leaving.status.${data.status}`) }}</span>
      </div>
      <p v-if="data.status === 'open'" class="muted">
        {{ $t(session.isManager ? 'leaving.blocked' : 'leaving.managerOnly') }}
      </p>
      <p v-if="data.note" class="sheet prose">{{ data.note }}</p>

      <section class="stack" aria-labelledby="items">
        <h2 id="items">{{ $t('leaving.items') }}</h2>
        <PaperTable v-if="data.items.length" :rows="data.items" hide-person />
        <p v-else class="sheet">{{ $t('people.hasNothing') }}</p>
      </section>
      <section v-if="data.open_tickets.length" class="stack" aria-labelledby="open">
        <h2 id="open">{{ $t('leaving.tickets') }}</h2>
        <TicketTable :rows="data.open_tickets" />
      </section>

      <Confirm
        v-if="asking"
        :title="$t('leaving.completeTitle', { name: data.person.full_name })"
        :text="$t('leaving.completeLead')"
        :submit="$t('leaving.complete')"
        :busy="complete.busy.value"
        :error="complete.error.value"
        @yes="async () => (await complete.run()) && (asking = false)"
        @close="asking = false"
      />
    </Loaded>
  </div>
</template>

<style scoped>
.big {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--s2) var(--s4);
  padding: var(--s4) var(--s5);
  color: var(--tape-ink);
  background: var(--tape);
}
.big strong {
  font-family: var(--head);
  font-size: 2.4rem;
  line-height: 1;
}
.big.done {
  color: var(--good);
  background: var(--good-bg);
}
</style>

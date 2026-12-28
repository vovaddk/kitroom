<script setup lang="ts">
import { keepPreviousData, useQuery } from '@tanstack/vue-query'
import { computed } from 'vue'

import { api, ask, type Schemas } from '@/api/client'
import { useFilters } from '@/lib/filters'
import { useSession } from '@/session'
import Field from '@/ui/Field.vue'
import Loaded from '@/ui/Loaded.vue'
import PageHead from '@/ui/PageHead.vue'
import Pager from '@/ui/Pager.vue'
import SearchInput from '@/ui/SearchInput.vue'
import TicketTable from '@/ui/TicketTable.vue'

const session = useSession()
const { one, page } = useFilters()
const q = one('q')
const status = one('status')
const flag = (name: string) => {
  const text = one(name)
  return computed({ get: () => text.value === '1', set: (on) => (text.value = on ? '1' : '') })
}
const open = flag('open')
const overdue = flag('overdue')
const unassigned = flag('unassigned')

const statuses: Schemas['TicketStatus'][] = [
  'new', 'in_progress', 'waiting', 'resolved', 'closed', 'cancelled',
] // prettier-ignore
const filter = computed(() => ({
  q: q.value || undefined,
  status: status.value ? [status.value as Schemas['TicketStatus']] : undefined,
  open: open.value || undefined,
  overdue: overdue.value || undefined,
  unassigned: unassigned.value || undefined,
  page: page.value,
}))
const list = useQuery({
  queryKey: computed(() => ['tickets', filter.value]),
  queryFn: () => ask(api.GET('/api/tickets/', { params: { query: filter.value } })),
  placeholderData: keepPreviousData,
})
</script>

<template>
  <div class="view">
    <PageHead :title="$t(session.readsAll ? 'ticket.title' : 'ticket.mine')">
      <RouterLink v-if="!session.isAuditor" to="/tickets/new" class="btn btn-main">
        {{ $t('ticket.new') }}
      </RouterLink>
    </PageHead>
    <form class="filters" role="search" @submit.prevent>
      <Field v-slot="{ field }" class="wide" :label="$t('ticket.search')">
        <SearchInput v-bind="field" v-model="q" />
      </Field>
      <Field v-slot="{ field }" :label="$t('ticket.status')">
        <select v-bind="field" v-model="status" class="input">
          <option value="">{{ $t('app.any') }}</option>
          <option v-for="value in statuses" :key="value" :value="value">
            {{ $t(`ticketStatus.${value}`) }}
          </option>
        </select>
      </Field>
      <div class="row">
        <label class="check"><input v-model="open" type="checkbox" />{{ $t('ticket.open') }}</label>
        <template v-if="session.readsAll">
          <label class="check"><input v-model="overdue" type="checkbox" />{{ $t('ticket.overdueOnly') }}</label>
          <label class="check"><input v-model="unassigned" type="checkbox" />{{ $t('ticket.unassigned') }}</label>
        </template>
      </div>
    </form>
    <Loaded
      v-slot="{ data }"
      :query="{ data: list.data.value, error: list.error.value, refetch: list.refetch }"
    >
      <TicketTable v-if="data.results.length" :rows="data.results" />
      <p v-else class="sheet">{{ $t('ticket.empty') }}</p>
      <Pager v-model="page" :data="data" />
    </Loaded>
  </div>
</template>

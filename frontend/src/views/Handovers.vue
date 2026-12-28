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
import PaperTable from '@/ui/PaperTable.vue'

const session = useSession()
const { one, page } = useFilters()
const status = one('status')
const statuses: Schemas['AssignmentStatus'][] = [
  'pending', 'active', 'returning', 'returned', 'declined', 'cancelled', 'lost',
] // prettier-ignore
const list = useQuery({
  queryKey: computed(() => ['papers', status.value, page.value]),
  queryFn: () =>
    ask(
      api.GET('/api/assignments/', {
        params: {
          query: {
            status: status.value ? [status.value as Schemas['AssignmentStatus']] : undefined,
            page: page.value,
          },
        },
      }),
    ),
  placeholderData: keepPreviousData,
})
</script>

<template>
  <div class="view">
    <PageHead :title="$t('handover.title')">
      <RouterLink v-if="session.isIt" to="/handovers/new" class="btn btn-main">
        {{ $t('handover.new') }}
      </RouterLink>
    </PageHead>
    <form class="filters" @submit.prevent>
      <Field v-slot="{ field }" :label="$t('handover.status')">
        <select v-bind="field" v-model="status" class="input">
          <option value="">{{ $t('app.any') }}</option>
          <option v-for="value in statuses" :key="value" :value="value">{{ $t(`paper.${value}`) }}</option>
        </select>
      </Field>
    </form>
    <Loaded
      v-slot="{ data }"
      :query="{ data: list.data.value, error: list.error.value, refetch: list.refetch }"
    >
      <PaperTable v-if="data.results.length" :rows="data.results" />
      <p v-else class="sheet">{{ $t('handover.none') }}</p>
      <Pager v-model="page" :data="data" />
    </Loaded>
  </div>
</template>

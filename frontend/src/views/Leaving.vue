<script setup lang="ts">
import { keepPreviousData, useQuery } from '@tanstack/vue-query'
import { computed, ref } from 'vue'

import { api, ask, type Schemas } from '@/api/client'
import { useFilters } from '@/lib/filters'
import { daysUntil, useFormat } from '@/lib/format'
import { useSession } from '@/session'
import Field from '@/ui/Field.vue'
import LeavingDialog from '@/ui/LeavingDialog.vue'
import Loaded from '@/ui/Loaded.vue'
import PageHead from '@/ui/PageHead.vue'
import Pager from '@/ui/Pager.vue'
import TableBox from '@/ui/TableBox.vue'

const session = useSession()
const format = useFormat()
const { one, page } = useFilters()
const chosen = one('status')
const starting = ref(false)
const list = useQuery({
  queryKey: computed(() => ['leaving', chosen.value, page.value]),
  queryFn: () =>
    ask(
      api.GET('/api/offboardings/', {
        params: {
          query: {
            status: (chosen.value || 'open') as Schemas['OffboardingStatus'],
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
    <PageHead :title="$t('leaving.title')" :lead="$t('leaving.lead')">
      <button v-if="session.isIt" type="button" class="btn btn-main" @click="starting = true">
        {{ $t('leaving.start') }}
      </button>
    </PageHead>
    <form class="filters" @submit.prevent>
      <Field v-slot="{ field }" :label="$t('ticket.status')">
        <select v-bind="field" v-model="chosen" class="input">
          <option value="">{{ $t('leaving.status.open') }}</option>
          <option value="completed">{{ $t('leaving.status.completed') }}</option>
          <option value="cancelled">{{ $t('leaving.status.cancelled') }}</option>
        </select>
      </Field>
    </form>
    <Loaded
      v-slot="{ data }"
      :query="{ data: list.data.value, error: list.error.value, refetch: list.refetch }"
    >
      <TableBox
        v-if="data.results.length"
        :caption="$t('leaving.title')"
        :heads="[$t('leaving.who'), $t('leaving.lastDay'), $t('leaving.items')]"
      >
        <tr v-for="row in data.results" :key="row.id">
          <th scope="row">
            <RouterLink :to="`/leaving/${row.id}`">{{ row.person.full_name }}</RouterLink>
            <span class="small muted sub">{{ row.person.department }}</span>
          </th>
          <td :data-label="$t('leaving.lastDay')">
            <span>
              {{ format.day(row.last_day) }}
              <span v-if="row.status === 'open'" class="small muted sub">
                {{ daysUntil(row.last_day) < 0 ? $t('leaving.late') : $t('leaving.daysLeft', daysUntil(row.last_day)) }}
              </span>
            </span>
          </td>
          <td :data-label="$t('leaving.items')">
            <span class="badge" :class="row.missing ? 'warn' : 'good'">{{ $t('leaving.missing', row.missing) }}</span>
          </td>
        </tr>
      </TableBox>
      <p v-else class="sheet">{{ $t('leaving.empty') }}</p>
      <Pager v-if="data.pages > 1" v-model="page" :data="data" />
    </Loaded>
    <LeavingDialog v-if="starting" @close="starting = false" />
  </div>
</template>

<style scoped>
.sub {
  display: block;
  font-weight: 400;
}
</style>

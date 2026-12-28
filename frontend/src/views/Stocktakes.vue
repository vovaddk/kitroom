<script setup lang="ts">
import { keepPreviousData, useQuery } from '@tanstack/vue-query'
import { computed, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import { api, ask } from '@/api/client'
import { fieldError } from '@/i18n/explain'
import { useAction } from '@/lib/action'
import { useFilters } from '@/lib/filters'
import { useFormat } from '@/lib/format'
import { useSites } from '@/lib/lists'
import { useSession } from '@/session'
import Field from '@/ui/Field.vue'
import Loaded from '@/ui/Loaded.vue'
import NoteDialog from '@/ui/NoteDialog.vue'
import PageHead from '@/ui/PageHead.vue'
import Pager from '@/ui/Pager.vue'
import PlaceSelect from '@/ui/PlaceSelect.vue'
import TableBox from '@/ui/TableBox.vue'

const { t } = useI18n()
const session = useSession()
const router = useRouter()
const format = useFormat()
const sites = useSites()
const { page } = useFilters()
const list = useQuery({
  queryKey: computed(() => ['stocktakes', 'list', page.value]),
  queryFn: () => ask(api.GET('/api/stocktakes/', { params: { query: { page: page.value } } })),
  placeholderData: keepPreviousData,
})

const starting = ref(false)
const form = reactive({
  site: session.me?.site.id ?? 0,
  location: '' as number | '',
  include_issued: false,
})
const start = useAction(
  (note: string) =>
    ask(
      api.POST('/api/stocktakes/', {
        body: { ...form, location: Number(form.location) || null, note },
      }),
    ),
  { inline: true, done: () => t('count.started') },
)
async function send(note: string) {
  const made = await start.run(note)
  if (made) await router.push(`/stocktakes/${made.id}`)
}
</script>

<template>
  <div class="view">
    <PageHead :title="$t('count.title')">
      <button v-if="session.isIt" type="button" class="btn btn-main" @click="starting = true">
        {{ $t('count.start') }}
      </button>
    </PageHead>
    <Loaded
      v-slot="{ data }"
      :query="{ data: list.data.value, error: list.error.value, refetch: list.refetch }"
    >
      <TableBox
        v-if="data.results.length"
        :caption="$t('count.title')"
        :heads="[$t('count.place'), $t('ticket.status'), $t('count.result.found'), $t('count.differences'), $t('count.from')]"
      >
        <tr v-for="row in data.results" :key="row.id">
          <th scope="row">
            <RouterLink :to="`/stocktakes/${row.id}`">
              {{ row.site.name }}, {{ row.location?.name ?? $t('count.wholeOffice') }}
            </RouterLink>
          </th>
          <td :data-label="$t('ticket.status')">
            <span>
              <span class="badge" :class="{ counting: 'warn', closed: 'good', cancelled: '' }[row.status]">
                {{ $t(`count.status.${row.status}`) }}
              </span>
            </span>
          </td>
          <td :data-label="$t('count.result.found')">
            {{ $t('count.seen', { found: row.counts.found, expected: row.counts.expected }) }}
          </td>
          <td :data-label="$t('count.differences')">
            {{ row.counts.missing + row.counts.unexpected + row.counts.unknown }}
          </td>
          <td :data-label="$t('count.from')">
            <span>{{ format.moment(row.opened_at) }}<span class="small muted sub">{{ row.opened_by.full_name }}</span></span>
          </td>
        </tr>
      </TableBox>
      <p v-else class="sheet">{{ $t('count.empty') }}</p>
      <Pager v-if="data.pages > 1" v-model="page" :data="data" />
    </Loaded>

    <NoteDialog
      v-if="starting"
      :title="$t('count.start')"
      :label="$t('act.note')"
      :submit="$t('count.start')"
      optional
      :busy="start.busy.value"
      :error="start.error.value"
      @send="send"
      @close="starting = false"
    >
      <Field v-slot="{ field }" :label="$t('count.office')" :error="fieldError(start.error.value, 'site')">
        <select v-bind="field" v-model="form.site" class="input" @change="form.location = ''">
          <option v-for="one in sites.data.value" :key="one.id" :value="one.id">{{ one.name }}</option>
        </select>
      </Field>
      <Field v-slot="{ field }" :label="$t('count.place')" :error="fieldError(start.error.value, 'location')">
        <PlaceSelect v-model="form.location" :field="field" :site="form.site" :empty="$t('count.wholeOffice')" />
      </Field>
      <label class="check">
        <input v-model="form.include_issued" type="checkbox" />
        <span>
          {{ $t('count.withIssued') }}
          <span class="small muted sub">{{ $t('count.withIssuedHint') }}</span>
        </span>
      </label>
    </NoteDialog>
  </div>
</template>

<style scoped>
.sub {
  display: block;
  font-weight: 400;
}
</style>

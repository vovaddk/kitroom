<script setup lang="ts">
import { keepPreviousData, useQuery } from '@tanstack/vue-query'
import { computed, ref } from 'vue'
import { useFormat } from '@/lib/format'
import { useRouter } from 'vue-router'

import { api, ask, type Schemas } from '@/api/client'
import { useFilters } from '@/lib/filters'
import { useSession } from '@/session'
import Field from '@/ui/Field.vue'
import Loaded from '@/ui/Loaded.vue'
import PageHead from '@/ui/PageHead.vue'
import Pager from '@/ui/Pager.vue'
import PersonForm from '@/ui/PersonForm.vue'
import SearchInput from '@/ui/SearchInput.vue'
import TableBox from '@/ui/TableBox.vue'

const format = useFormat()
const session = useSession()
const router = useRouter()
const { one, page } = useFilters()
const q = one('q')
const role = one('role')
const access = one('access')
const adding = ref(false)

const filter = computed(() => ({
  q: q.value || undefined,
  role: (role.value as Schemas['Role']) || undefined,
  active: access.value ? access.value === 'on' : undefined,
  page: page.value,
}))
const list = useQuery({
  queryKey: computed(() => ['people', filter.value]),
  queryFn: () => ask(api.GET('/api/people/', { params: { query: filter.value } })),
  placeholderData: keepPreviousData,
})
</script>

<template>
  <div class="view">
    <PageHead :title="$t('people.title')">
      <button v-if="session.isIt" type="button" class="btn btn-main" @click="adding = true">
        {{ $t('people.add') }}
      </button>
    </PageHead>
    <form class="filters" role="search" @submit.prevent>
      <Field v-slot="{ field }" class="wide" :label="$t('people.search')">
        <SearchInput v-bind="field" v-model="q" />
      </Field>
      <Field v-slot="{ field }" :label="$t('people.role')">
        <select v-bind="field" v-model="role" class="input">
          <option value="">{{ $t('app.any') }}</option>
          <option v-for="value in ['employee', 'technician', 'manager', 'auditor'] as const" :key="value" :value="value">
            {{ $t(`role.${value}`) }}
          </option>
        </select>
      </Field>
      <Field v-slot="{ field }" :label="$t('people.access')">
        <select v-bind="field" v-model="access" class="input">
          <option value="">{{ $t('app.any') }}</option>
          <option value="on">{{ $t('people.active') }}</option>
          <option value="off">{{ $t('people.ended') }}</option>
        </select>
      </Field>
    </form>
    <Loaded
      v-slot="{ data }"
      :query="{ data: list.data.value, error: list.error.value, refetch: list.refetch }"
    >
      <TableBox
        v-if="data.results.length"
        :caption="$t('people.title')"
        :heads="[$t('people.name'), $t('people.department'), $t('people.role'), $t('asset.office'), $t('people.items')]"
      >
        <tr v-for="person in data.results" :key="person.id">
          <th scope="row">
            <RouterLink :to="`/people/${person.id}`">{{ person.full_name }}</RouterLink>
            <span class="small muted sub">{{ person.email }}</span>
          </th>
          <td :data-label="$t('people.department')">
            <span>{{ person.department || '—' }}<span class="small muted sub">{{ person.job_title }}</span></span>
          </td>
          <td :data-label="$t('people.role')">
            <span>
              {{ $t(`role.${person.role}`) }}
              <span v-if="!person.is_active" class="badge bad">{{ $t('people.ended') }}</span>
              <span v-else-if="person.leaving_on" class="badge warn">
                {{ $t('people.leavingOn', { date: format.day(person.leaving_on) }) }}
              </span>
            </span>
          </td>
          <td :data-label="$t('asset.office')">{{ person.site.name }}</td>
          <td :data-label="$t('people.items')">{{ person.items_held }}</td>
        </tr>
      </TableBox>
      <p v-else class="sheet">{{ $t('people.empty') }}</p>
      <Pager v-model="page" :data="data" />
    </Loaded>
    <PersonForm v-if="adding" @close="adding = false" @saved="(person) => router.push(`/people/${person.id}`)" />
  </div>
</template>

<style scoped>
.sub {
  display: block;
  font-weight: 400;
}
</style>

<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'

import { api, ask, type Schemas } from '@/api/client'
import { useAction } from '@/lib/action'
import { useFormat } from '@/lib/format'
import { useSession } from '@/session'
import LeavingDialog from '@/ui/LeavingDialog.vue'
import Loaded from '@/ui/Loaded.vue'
import NoteDialog from '@/ui/NoteDialog.vue'
import PageHead from '@/ui/PageHead.vue'
import PaperTable from '@/ui/PaperTable.vue'
import PersonForm from '@/ui/PersonForm.vue'
import TicketTable from '@/ui/TicketTable.vue'

const { t } = useI18n()
const route = useRoute()
const session = useSession()
const format = useFormat()
const id = Number(route.params.id)
const params = { path: { id } }
const oversight = computed(() => session.isManager || session.isAuditor)

const person = useQuery({
  queryKey: ['people', id],
  queryFn: () => ask(api.GET('/api/people/{id}/', { params })),
})
const papers = useQuery({
  meta: { part: true },
  queryKey: ['papers', 'person', id],
  queryFn: () =>
    ask(
      api.GET('/api/assignments/', {
        params: { query: { holder: id, status: ['pending', 'active', 'returning'], page_size: 100 } },
      }),
    ),
})
const tickets = useQuery({
  meta: { part: true },
  queryKey: ['tickets', 'person', id],
  queryFn: () => ask(api.GET('/api/tickets/', { params: { query: { requester: id, page_size: 5 } } })),
})
const access = useQuery({
  meta: { part: true },
  queryKey: ['people', id, 'access'],
  queryFn: () => ask(api.GET('/api/people/{id}/access/', { params })),
  enabled: oversight,
})

const dialog = ref<'edit' | 'leaving' | 'revoke' | null>(null)
const invite = useAction(() => ask(api.POST('/api/people/{id}/invite/', { params })), {
  done: () => t('people.linkSent'),
})
const role = useAction(
  (value: Schemas['Role']) => ask(api.POST('/api/people/{id}/role/', { params, body: { role: value } })),
  { done: () => t('people.roleDone') },
)
const revoke = useAction(
  (reason: string) => ask(api.POST('/api/people/{id}/revoke-access/', { params, body: { reason } })),
  { inline: true, done: () => t('people.revoked') },
)
const restore = useAction(() => ask(api.POST('/api/people/{id}/restore-access/', { params })), {
  done: () => t('people.restored'),
})
const self = computed(() => session.me?.id === id)
/** A technician looks after employees; other accounts belong to the manager. The server agrees. */
const mayManage = (role: Schemas['Role']) =>
  session.isManager || (session.isIt && role === 'employee')
const newRole = ref<Schemas['Role'] | ''>('')
</script>

<template>
  <div class="view">
    <Loaded
      v-slot="{ data }"
      :query="{ data: person.data.value, error: person.error.value, refetch: person.refetch }"
    >
      <PageHead :title="data.full_name" :lead="[data.job_title, data.department, data.site.name].filter(Boolean).join(', ')">
        <template v-if="session.isIt">
          <button v-if="mayManage(data.role)" type="button" class="btn" @click="dialog = 'edit'">{{ $t('app.edit') }}</button>
          <template v-if="data.is_active && !self">
            <button
              v-if="!data.leaving_on && mayManage(data.role)"
              type="button"
              class="btn"
              @click="dialog = 'leaving'"
            >
              {{ $t('people.startLeaving') }}
            </button>
            <RouterLink
              v-if="!data.leaving_on && data.role !== 'auditor'"
              :to="{ name: 'handover-new', query: { person: data.id } }"
              class="btn btn-main"
            >
              {{ $t('handover.new') }}
            </RouterLink>
          </template>
        </template>
      </PageHead>

      <p v-if="!data.is_active" class="note bad">{{ $t('people.ended') }}</p>
      <p v-else-if="data.leaving_on" class="note warn">
        {{ $t('people.leavingOn', { date: format.day(data.leaving_on) }) }}
      </p>

      <section class="stack" aria-labelledby="now">
        <h2 id="now">{{ $t('people.hasNow') }}</h2>
        <PaperTable v-if="papers.data.value?.results.length" :rows="papers.data.value.results" hide-person />
        <p v-else-if="papers.data.value" class="sheet">{{ $t('people.hasNothing') }}</p>
      </section>

      <section v-if="tickets.data.value?.results.length" class="stack" aria-labelledby="asked">
        <h2 id="asked">{{ $t('people.lastTickets') }}</h2>
        <TicketTable :rows="tickets.data.value.results" />
      </section>

      <section class="sheet stack" aria-labelledby="access">
        <h2 id="access">{{ $t('people.access') }}</h2>
        <dl class="facts">
          <div>
            <dt>{{ $t('login.email') }}</dt>
            <dd>{{ data.email }}</dd>
          </div>
          <div>
            <dt>{{ $t('people.role') }}</dt>
            <dd>{{ $t(`role.${data.role}`) }}</dd>
          </div>
          <div>
            <dt>{{ $t('people.access') }}</dt>
            <dd>
              {{ $t(!data.is_active ? 'people.ended' : data.can_sign_in ? 'people.active' : 'people.notYet') }}
            </dd>
          </div>
        </dl>
        <div v-if="mayManage(data.role) && !self" class="row">
          <button v-if="data.is_active" type="button" class="btn btn-small" @click="invite.run()">
            {{ $t('people.sendLink') }}
          </button>
          <template v-if="session.isManager">
            <form v-if="data.is_active" class="row" @submit.prevent="newRole && role.run(newRole)">
              <select v-model="newRole" class="input role" :aria-label="$t('people.changeRole')" required>
                <option value="">{{ $t('people.changeRole') }}</option>
                <option
                  v-for="value in (['employee', 'technician', 'manager', 'auditor'] as const).filter((one) => one !== data.role)"
                  :key="value"
                  :value="value"
                >
                  {{ $t(`role.${value}`) }}
                </option>
              </select>
              <button class="btn btn-small">{{ $t('app.save') }}</button>
            </form>
            <button v-if="data.is_active" type="button" class="btn btn-small btn-bad" @click="dialog = 'revoke'">
              {{ $t('people.revoke') }}
            </button>
            <button v-else type="button" class="btn btn-small" @click="restore.run()">
              {{ $t('people.restore') }}
            </button>
          </template>
        </div>
        <details v-if="access.data.value?.events.length">
          <summary>{{ $t('people.log') }}</summary>
          <ul class="rows">
            <li v-for="event in access.data.value.events" :key="event.id" class="row spread">
              <span>{{ $t(`accessEvent.${event.kind}`) }}</span>
              <span class="small muted">
                {{ event.actor?.full_name ?? $t('asset.system') }}, {{ format.moment(event.created_at) }}
              </span>
            </li>
          </ul>
        </details>
      </section>

      <PersonForm v-if="dialog === 'edit'" :person="data" @close="dialog = null" @saved="dialog = null" />
      <LeavingDialog v-if="dialog === 'leaving'" :person="data" @close="dialog = null" />
      <NoteDialog
        v-if="dialog === 'revoke'"
        :title="$t('people.revokeTitle', { name: data.full_name })"
        :label="$t('act.reason')"
        :submit="$t('people.revoke')"
        bad
        :busy="revoke.busy.value"
        :error="revoke.error.value"
        @send="async (reason) => (await revoke.run(reason)) && (dialog = null)"
        @close="dialog = null"
      >
        <div v-if="access.data.value" class="stack-tight">
          <p>{{ $t('people.revokeLead') }}</p>
          <ul>
            <li>{{ $t('people.revokeSessions') }}</li>
            <li>{{ $t('people.revokeTokens', access.data.value.grants.tokens) }}</li>
            <li>{{ $t('people.revokeInvites', access.data.value.grants.open_invitations) }}</li>
          </ul>
          <template v-if="access.data.value.grants.accepted.length">
            <p>{{ $t('people.accepted') }}</p>
            <ul>
              <li v-for="one in access.data.value.grants.accepted" :key="one.id">
                <RouterLink :to="`/people/${one.id}`">{{ one.full_name }}</RouterLink>
              </li>
            </ul>
          </template>
        </div>
      </NoteDialog>
    </Loaded>
  </div>
</template>

<style scoped>
.role {
  width: auto;
  min-height: 2.25rem;
  padding-block: 0.25rem;
}
summary {
  cursor: pointer;
  font-weight: 600;
}
.stack-tight ul {
  padding-left: 1.2rem;
}
</style>

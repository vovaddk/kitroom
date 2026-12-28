<script setup lang="ts">
import { useQuery, useQueryClient } from '@tanstack/vue-query'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'

import { api, asForm, ask, type Schemas } from '@/api/client'
import { fieldError } from '@/i18n/explain'
import { useAction } from '@/lib/action'
import { useFormat } from '@/lib/format'
import { useSession } from '@/session'
import Field from '@/ui/Field.vue'
import FileInput from '@/ui/FileInput.vue'
import FileList from '@/ui/FileList.vue'
import FormError from '@/ui/FormError.vue'
import Loaded from '@/ui/Loaded.vue'
import NoteDialog from '@/ui/NoteDialog.vue'
import PageHead from '@/ui/PageHead.vue'
import TicketBadges from '@/ui/TicketBadges.vue'

type Status = Schemas['TicketStatus']
const { t } = useI18n()
const route = useRoute()
const session = useSession()
const format = useFormat()
const queries = useQueryClient()
const id = Number(route.params.id)
const params = { path: { id } }

const ticket = useQuery({
  queryKey: ['tickets', id],
  queryFn: () => ask(api.GET('/api/tickets/{id}/', { params })),
  refetchInterval: 60_000,
})
const assignees = useQuery({
  queryKey: ['tickets', 'assignees'],
  queryFn: () => ask(api.GET('/api/tickets/assignees/')),
  enabled: computed(() => session.isIt),
})
/** The answer of each change is the ticket itself, so it is on screen at once. */
const keep = (fresh: Schemas['Ticket']) => queries.setQueryData(['tickets', id], fresh)

const move = useAction(
  async (status: Status, note: string) => {
    const fresh = await ask(api.POST('/api/tickets/{id}/move/', { params, body: { status, note } }))
    keep(fresh)
    return fresh
  },
  { inline: true, done: (fresh) => t('ticket.moved', { status: t(`ticketStatus.${fresh.status}`) }) },
)
const needsNote: Status[] = ['waiting', 'cancelled']
const asking = ref<Status | null>(null)
async function step(status: Status) {
  move.clear()
  if (needsNote.includes(status)) asking.value = status
  else await move.run(status, '')
}
const mine = computed(() => ticket.data.value?.requester.id === session.me?.id)
function stepName(status: Status, from: Status) {
  if (from === 'resolved') return t(status === 'closed' ? 'ticket.works' : 'ticket.reopen')
  return t(`ticket.step.${status}`)
}

const assign = useAction(async (assignee: number | null) => {
  keep(await ask(api.POST('/api/tickets/{id}/assign/', { params, body: { assignee } })))
})
const priority = useAction(async (value: Schemas['Priority']) => {
  keep(await ask(api.POST('/api/tickets/{id}/priority/', { params, body: { priority: value } })))
})
const chosen = (event: Event) => (event.target as HTMLSelectElement).value

const body = ref('')
const internal = ref(false)
const files = ref<File[]>([])
const post = useAction(
  async () => {
    const fields = { body: body.value, internal: internal.value, files: files.value }
    keep(
      await ask(
        api.POST('/api/tickets/{id}/comments/', {
          params,
          body: { body: body.value, internal: internal.value },
          bodySerializer: () => asForm(fields),
        }),
      ),
    )
    body.value = ''
    internal.value = false
    files.value = []
  },
  { inline: true, done: () => t('ticket.posted') },
)

const isOpen = (status: Status) => ['new', 'in_progress', 'waiting'].includes(status)
function eventText(event: Schemas['TicketEvent']) {
  const say = (value: string) => {
    if (event.kind === 'status') return value ? t(`ticketStatus.${value as Status}`) : ''
    if (event.kind === 'priority') return value ? t(`priority.${value as Schemas['Priority']}`) : ''
    return value || t('ticket.nobody')
  }
  return t(`ticket.event.${event.kind}`, { before: say(event.before), after: say(event.after) })
}
</script>

<template>
  <div class="view">
    <Loaded
      v-slot="{ data }"
      :query="{ data: ticket.data.value, error: ticket.error.value, refetch: ticket.refetch }"
    >
      <PageHead :title="data.title">
        <template #above>
          <p class="row">
            <span class="mono">#{{ data.id }}</span>
            <span>{{ $t(`ticket.kindShort.${data.kind}`) }}</span>
            <TicketBadges :ticket="data" />
          </p>
        </template>
      </PageHead>

      <div class="columns">
        <div class="stack">
          <article class="sheet stack">
            <p class="small muted">
              <strong>{{ data.requester.full_name }}</strong>, {{ format.moment(data.created_at) }}
            </p>
            <p class="prose">{{ data.description }}</p>
            <FileList :files="data.attachments" />
          </article>

          <div v-if="data.next_steps.length" class="row">
            <button
              v-for="status in data.next_steps"
              :key="status"
              type="button"
              class="btn"
              :class="{
                'btn-main': status === 'resolved' || status === 'closed' || data.status === 'new' && status === 'in_progress',
                'btn-bad': status === 'cancelled',
              }"
              @click="step(status)"
            >
              {{ stepName(status, data.status) }}
            </button>
          </div>
          <FormError v-if="!asking" :error="move.error.value" />

          <h2>{{ $t('ticket.talk') }}</h2>
          <p v-if="!data.comments.length" class="muted">{{ $t('ticket.noTalk') }}</p>
          <article
            v-for="comment in data.comments"
            :key="comment.id"
            class="sheet stack-tight"
            :class="{ internal: comment.internal, own: comment.author.id === data.requester.id }"
          >
            <p class="small muted row spread">
              <span><strong>{{ comment.author.full_name }}</strong>, {{ format.moment(comment.created_at) }}</span>
              <strong v-if="comment.internal" class="mark">{{ $t('ticket.internalMark') }}</strong>
            </p>
            <p class="prose">{{ comment.body }}</p>
            <FileList :files="comment.attachments" />
          </article>

          <form
            v-if="!session.isAuditor && data.status !== 'closed' && data.status !== 'cancelled'"
            class="sheet stack"
            :class="{ internal }"
            @submit.prevent="post.run()"
          >
            <FormError :error="post.error.value" />
            <Field v-slot="{ field }" :label="$t('ticket.write')" :error="fieldError(post.error.value, 'body')">
              <textarea v-bind="field" v-model="body" class="input" maxlength="5000" required />
            </Field>
            <Field
              v-slot="{ field }"
              :label="$t('ticket.files')"
              :hint="$t('ticket.filesHint')"
              :error="fieldError(post.error.value, 'file') || fieldError(post.error.value, 'files')"
              optional
            >
              <FileInput v-model="files" :field="field" multiple accept=".png,.jpg,.jpeg,.webp,.pdf,.txt,.log" />
            </Field>
            <label v-if="session.isIt && !mine" class="check">
              <input v-model="internal" type="checkbox" />
              <span>
                {{ $t('ticket.internal') }}
                <span class="small muted">{{ $t('ticket.internalHint') }}</span>
              </span>
            </label>
            <div>
              <button class="btn btn-main" :aria-disabled="post.busy.value">{{ $t('ticket.post') }}</button>
            </div>
          </form>
        </div>

        <aside class="stack">
          <dl class="sheet facts">
            <div>
              <dt>{{ $t('ticket.assignee') }}</dt>
              <dd v-if="!session.isIt || !isOpen(data.status)">
                {{ data.assignee?.full_name ?? $t('ticket.nobody') }}
              </dd>
              <dd v-else class="stack-tight">
                <select
                  class="input"
                  :aria-label="$t('ticket.assignee')"
                  :value="data.assignee?.id ?? ''"
                  @change="assign.run(Number(chosen($event)) || null)"
                >
                  <option value="">{{ $t('ticket.nobody') }}</option>
                  <option v-for="one in assignees.data.value" :key="one.id" :value="one.id">
                    {{ one.full_name }}
                  </option>
                </select>
                <button
                  v-if="session.me && data.assignee?.id !== session.me.id"
                  type="button"
                  class="btn btn-small"
                  @click="assign.run(session.me.id)"
                >
                  {{ $t('ticket.take') }}
                </button>
              </dd>
            </div>
            <div>
              <dt>{{ $t('ticket.priority') }}</dt>
              <dd v-if="!session.isIt || !isOpen(data.status)">{{ $t(`priority.${data.priority}`) }}</dd>
              <dd v-else>
                <select
                  class="input"
                  :aria-label="$t('ticket.priority')"
                  :value="data.priority"
                  @change="priority.run(chosen($event) as Schemas['Priority'])"
                >
                  <option v-for="one in ['low', 'normal', 'high', 'urgent'] as const" :key="one" :value="one">
                    {{ $t(`priority.${one}`) }}
                  </option>
                </select>
              </dd>
            </div>
            <div>
              <dt>{{ $t('ticket.answerBy') }}</dt>
              <dd>
                <template v-if="data.first_response_at">
                  {{ $t('ticket.answered', { when: format.moment(data.first_response_at) }) }}
                </template>
                <template v-else>{{ format.moment(data.response_due) }}</template>
              </dd>
            </div>
            <div>
              <dt>{{ $t('ticket.solveBy') }}</dt>
              <dd>{{ format.moment(data.resolve_due) }}</dd>
            </div>
            <div v-if="data.resolved_at">
              <dt>{{ $t('ticket.solved') }}</dt>
              <dd>{{ format.moment(data.resolved_at) }}</dd>
            </div>
            <div v-if="data.asset">
              <dt>{{ $t('nav.equipment') }}</dt>
              <dd>
                <RouterLink :to="session.readsAll ? `/equipment/${data.asset.id}` : '/kit'">
                  {{ data.asset.model_name }} ({{ data.asset.tag }})
                </RouterLink>
              </dd>
            </div>
            <div v-if="data.category_name">
              <dt>{{ $t('asset.category') }}</dt>
              <dd>{{ data.category_name }}</dd>
            </div>
          </dl>
          <p v-if="data.status === 'waiting'" class="note">{{ $t('ticket.paused') }}</p>
          <RouterLink
            v-if="session.isIt && data.kind === 'request' && isOpen(data.status) && !mine"
            class="btn"
            :to="{ name: 'handover-new', query: { ticket: data.id, person: data.requester.id } }"
          >
            {{ $t('ticket.handOver') }}
          </RouterLink>
          <section v-if="data.events.length" class="sheet stack-tight" aria-labelledby="events">
            <h2 id="events">{{ $t('ticket.events') }}</h2>
            <ul class="rows">
              <li v-for="event in data.events" :key="event.id">
                {{ eventText(event) }}
                <p v-if="event.note" class="prose small">“{{ event.note }}”</p>
                <p class="small muted">
                  {{ event.actor?.full_name ?? $t('asset.system') }}, {{ format.moment(event.created_at) }}
                </p>
              </li>
            </ul>
          </section>
        </aside>
      </div>
    </Loaded>
    <NoteDialog
      v-if="asking"
      :title="$t(`ticket.step.${asking}`)"
      :label="$t('ticket.stepNote')"
      :submit="$t(`ticket.step.${asking}`)"
      :bad="asking === 'cancelled'"
      :busy="move.busy.value"
      :error="move.error.value"
      @send="async (note) => asking && (await move.run(asking, note)) && (asking = null)"
      @close="asking = null"
    />
  </div>
</template>

<style scoped>
.internal {
  border: 1px dashed var(--warn);
  background: var(--warn-bg);
}
.internal .muted,
.mark {
  color: var(--warn);
}
.own {
  background: var(--paper-2);
}
</style>

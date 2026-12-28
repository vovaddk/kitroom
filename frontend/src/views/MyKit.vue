<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, ask, type Schemas } from '@/api/client'
import { useAction } from '@/lib/action'
import { useFormat } from '@/lib/format'
import { useSession } from '@/session'
import Loaded from '@/ui/Loaded.vue'
import NoteDialog from '@/ui/NoteDialog.vue'
import PageHead from '@/ui/PageHead.vue'
import PaperBadge from '@/ui/PaperBadge.vue'
import TagLabel from '@/ui/TagLabel.vue'

type Paper = Schemas['Assignment']
const { t } = useI18n()
const format = useFormat()
const session = useSession()

const kit = useQuery({
  queryKey: ['kit'],
  queryFn: () => ask(api.GET('/api/my/kit/', { params: { query: { page_size: 100 } } })),
})
const papers = computed(() => kit.data.value?.results ?? [])
const waiting = computed(() => papers.value.filter((one) => one.status === 'pending'))
const held = computed(() => papers.value.filter((one) => ['active', 'returning'].includes(one.status)))
const before = computed(() => papers.value.filter((one) => one.status === 'returned'))

// Everything is ticked at first: usually the whole kit is on the table.
const unticked = ref<number[]>([])
const ticked = computed(() =>
  waiting.value.map((one) => one.id).filter((id) => !unticked.value.includes(id)),
)
function tick(id: number) {
  unticked.value = unticked.value.includes(id)
    ? unticked.value.filter((one) => one !== id)
    : [...unticked.value, id]
}

const path = (id: number) => ({ params: { path: { id } } })
const sign = useAction((ids: number[]) => ask(api.POST('/api/my/kit/confirm/', { body: { ids } })), {
  done: () => t('kit.signed'),
})
const declining = ref<Paper | null>(null)
const decline = useAction(
  (id: number, reason: string) =>
    ask(api.POST('/api/my/kit/{id}/decline/', { ...path(id), body: { reason } })),
  { done: () => t('kit.declined'), inline: true },
)
const returning = ref<Paper | null>(null)
const giveBack = useAction(
  (id: number, note: string) =>
    ask(api.POST('/api/my/kit/{id}/start-return/', { ...path(id), body: { note } })),
  { done: (paper) => t('kit.giveBackDone', { tag: paper.asset.tag }), inline: true },
)
const keeping = ref<Paper | null>(null)
const keep = useAction(
  (id: number, reason: string) =>
    ask(api.POST('/api/my/kit/{id}/stop-return/', { ...path(id), body: { reason } })),
  { done: () => t('kit.keepDone'), inline: true },
)
const confirmReturn = useAction(
  (id: number) => ask(api.POST('/api/my/kit/{id}/confirm-return/', path(id))),
  { done: () => t('kit.confirmedReturn') },
)

async function sendDecline(reason: string) {
  if (declining.value && (await decline.run(declining.value.id, reason))) declining.value = null
}
async function sendReturn(note: string) {
  if (returning.value && (await giveBack.run(returning.value.id, note))) returning.value = null
}
async function sendKeep(reason: string) {
  if (keeping.value && (await keep.run(keeping.value.id, reason))) keeping.value = null
}
</script>

<template>
  <div class="view">
    <PageHead :title="$t('kit.title')" />
    <Loaded :query="{ data: kit.data.value, error: kit.error.value, refetch: kit.refetch }">
      <section v-if="waiting.length" class="sign stack" aria-labelledby="sign">
        <h2 id="sign">{{ $t('kit.signTitle') }}</h2>
        <p>{{ $t('kit.signLead') }}</p>
        <ul class="rows">
          <li v-for="paper in waiting" :key="paper.id" class="row spread">
            <label class="check">
              <input type="checkbox" :checked="ticked.includes(paper.id)" @change="tick(paper.id)" />
              <span class="stack-tight">
                <strong>{{ paper.asset.model_name }}</strong>
                <span class="row"><TagLabel :tag="paper.asset.tag" /></span>
                <span class="small">
                  {{ $t('handover.gave', { name: paper.issued_by.full_name }) }},
                  {{ format.moment(paper.issued_at) }}
                </span>
                <span v-if="paper.issue_note" class="small">{{ paper.issue_note }}</span>
              </span>
            </label>
            <button type="button" class="btn btn-small" @click="declining = paper">
              {{ $t('kit.decline') }}
            </button>
          </li>
        </ul>
        <div>
          <button
            type="button"
            class="btn btn-main"
            :disabled="!ticked.length"
            :aria-disabled="sign.busy.value"
            @click="sign.run(ticked)"
          >
            {{ $t('kit.sign', ticked.length) }}
          </button>
        </div>
      </section>

      <section class="stack" aria-labelledby="have">
        <h2 id="have">{{ $t('kit.have') }}</h2>
        <div v-if="!held.length" class="sheet">
          <p>
            <strong>{{ $t('kit.nothing') }}</strong>
          </p>
          <p class="muted">{{ $t('kit.nothingLead') }}</p>
        </div>
        <ul v-else class="things">
          <li v-for="paper in held" :key="paper.id" class="thing">
            <p class="small muted">{{ paper.asset.category_name }}</p>
            <h3>{{ paper.asset.model_name }}</h3>
            <p><TagLabel :tag="paper.asset.tag" /></p>
            <p class="small muted">{{ $t('kit.since', { date: format.moment(paper.confirmed_at) }) }}</p>
            <template v-if="paper.status === 'returning'">
              <p class="note warn small">
                {{ $t(paper.holder_returned_at ? 'kit.waitsForIt' : 'kit.waitsForYou') }}
              </p>
              <div v-if="!session.isAuditor" class="row">
                <button
                  v-if="!paper.holder_returned_at"
                  type="button"
                  class="btn btn-main btn-small"
                  @click="confirmReturn.run(paper.id)"
                >
                  {{ $t('kit.confirmReturn') }}
                </button>
                <button type="button" class="btn btn-small" @click="keeping = paper">
                  {{ $t('kit.keep') }}
                </button>
              </div>
            </template>
            <div v-else-if="!session.isAuditor" class="row">
              <RouterLink
                class="btn btn-small"
                :to="{ name: 'ticket-new', query: { asset: paper.asset.id } }"
              >
                {{ $t('kit.problem') }}
              </RouterLink>
              <button type="button" class="btn btn-small" @click="returning = paper">
                {{ $t('kit.giveBack') }}
              </button>
            </div>
          </li>
        </ul>
      </section>

      <details v-if="before.length" class="sheet">
        <summary>{{ $t('kit.before') }} ({{ before.length }})</summary>
        <ul class="rows">
          <li v-for="paper in before" :key="paper.id" class="row spread">
            <span>{{ paper.asset.model_name }} <span class="mono">{{ paper.asset.tag }}</span></span>
            <span class="row small">
              {{ format.moment(paper.closed_at) }} <PaperBadge :status="paper.status" />
            </span>
          </li>
        </ul>
      </details>
    </Loaded>

    <NoteDialog
      v-if="keeping"
      :title="$t('kit.keepTitle', { tag: keeping.asset.tag })"
      :lead="$t(keeping.received_at ? 'kit.keepDispute' : 'kit.keepLead')"
      :label="$t('act.reason')"
      :submit="$t('kit.keep')"
      :optional="!keeping.received_at"
      :busy="keep.busy.value"
      :error="keep.error.value"
      @send="sendKeep"
      @close="keeping = null"
    />
    <NoteDialog
      v-if="declining"
      :title="$t('kit.declineTitle', { tag: declining.asset.tag })"
      :label="$t('act.reason')"
      :hint="$t('kit.declineHint')"
      :submit="$t('ticket.post')"
      :busy="decline.busy.value"
      :error="decline.error.value"
      @send="sendDecline"
      @close="declining = null"
    />
    <NoteDialog
      v-if="returning"
      :title="$t('kit.giveBackTitle', { tag: returning.asset.tag })"
      :lead="$t('kit.giveBackLead')"
      :label="$t('kit.giveBackNote')"
      :submit="$t('kit.giveBack')"
      optional
      :busy="giveBack.busy.value"
      :error="giveBack.error.value"
      @send="sendReturn"
      @close="returning = null"
    />
  </div>
</template>

<style scoped>
.sign {
  padding: var(--s5);
  background-color: var(--paper);
  border: 1px solid var(--line);
  /* Hazard tape across the top, as on a crate that waits for somebody. */
  border-top: 0;
  background-image: repeating-linear-gradient(
    -45deg,
    var(--tape) 0 14px,
    var(--tape-ink) 14px 28px
  );
  background-size: 100% 10px;
  background-repeat: no-repeat;
  padding-top: calc(var(--s5) + 10px);
}
.things {
  display: grid;
  gap: var(--s4);
  grid-template-columns: repeat(auto-fill, minmax(min(18rem, 100%), 1fr));
}
.thing {
  display: grid;
  align-content: start;
  gap: var(--s2);
  padding: var(--s4);
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: var(--round);
}
.thing h3 {
  font-size: 1.7rem;
}
summary {
  cursor: pointer;
  font-weight: 600;
}
</style>

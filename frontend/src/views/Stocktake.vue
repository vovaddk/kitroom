<script setup lang="ts">
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/vue-query'
import { computed, ref, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'

import { api, ApiError, ask, type Schemas } from '@/api/client'
import { explain } from '@/i18n/explain'
import { useAction } from '@/lib/action'
import { useFilters } from '@/lib/filters'
import { tagFrom } from '@/lib/tag'
import { useSession } from '@/session'
import Confirm from '@/ui/Confirm.vue'
import CountTable from '@/ui/CountTable.vue'
import Field from '@/ui/Field.vue'
import Loaded from '@/ui/Loaded.vue'
import PageHead from '@/ui/PageHead.vue'
import Pager from '@/ui/Pager.vue'
import Scanner from '@/ui/Scanner.vue'

const { t } = useI18n()
const route = useRoute()
const session = useSession()
const queries = useQueryClient()
const id = Number(route.params.id)
const params = { path: { id } }
const { one, page } = useFilters()
const result = one('result')

const count = useQuery({
  queryKey: ['stocktakes', id],
  queryFn: () => ask(api.GET('/api/stocktakes/{id}/', { params })),
})
const items = useQuery({
  meta: { part: true },
  queryKey: computed(() => ['stocktakes', id, 'items', result.value, page.value]),
  queryFn: () =>
    ask(
      api.GET('/api/stocktakes/{id}/items/', {
        params: {
          ...params,
          query: {
            result: result.value ? [result.value as Schemas['StocktakeResult']] : undefined,
            page: page.value,
          },
        },
      }),
    ),
  placeholderData: keepPreviousData,
})

type Said = { text: string; look: 'good' | 'warn' | 'bad' }
const said = ref<Said | null>(null)
const code = ref('')
const input = useTemplateRef<HTMLInputElement>('input')

// Labels can come faster than the server answers, so they wait in a line.
let line: Promise<void> = Promise.resolve()
function scan(text: string) {
  const clean = tagFrom(text)
  code.value = ''
  input.value?.focus()
  if (clean) line = line.then(() => send(clean))
}
async function send(text: string) {
  try {
    const answer = await ask(api.POST('/api/stocktakes/{id}/scan/', { params, body: { code: text } }))
    queries.setQueryData(['stocktakes', id], answer.stocktake)
    void queries.invalidateQueries({ queryKey: ['stocktakes', id, 'items'] })
    const kind = answer.item.result
    if (!answer.first_time) {
      said.value = { text: t('count.last.again', { code: answer.item.code }), look: 'warn' }
    } else if (kind === 'found' || kind === 'unexpected' || kind === 'unknown') {
      said.value = {
        text: t(`count.last.${kind}`, { code: answer.item.code }),
        look: kind === 'found' ? 'good' : 'warn',
      }
    }
  } catch (problem) {
    const why = problem instanceof ApiError ? explain(problem) : String(problem)
    said.value = { text: `${text}: ${why}`, look: 'bad' }
  }
}

const closing = ref(false)
const close = useAction(() => ask(api.POST('/api/stocktakes/{id}/close/', { params })), {
  inline: true,
  done: () => t('count.closed'),
})
const cancelling = ref(false)
const cancel = useAction(() => ask(api.POST('/api/stocktakes/{id}/cancel/', { params })), {
  inline: true,
  done: () => t('count.cancelled'),
})
const results: Schemas['StocktakeResult'][] = [
  'pending', 'found', 'missing', 'moved', 'unexpected', 'unknown',
] // prettier-ignore
</script>

<template>
  <div class="view">
    <Loaded
      v-slot="{ data }"
      :query="{ data: count.data.value, error: count.error.value, refetch: count.refetch }"
    >
      <PageHead
        :title="`${data.site.name}, ${data.location?.name ?? $t('count.wholeOffice')}`"
        :lead="$t(`count.status.${data.status}`)"
      >
        <template v-if="data.status === 'counting' && session.isIt">
          <button type="button" class="btn" @click="cancelling = true">{{ $t('count.cancel') }}</button>
          <button type="button" class="btn btn-main" @click="closing = true">{{ $t('count.close') }}</button>
        </template>
        <RouterLink v-if="data.status === 'closed'" :to="`/stocktakes/${id}/act`" class="btn btn-main">
          {{ $t('count.act') }}
        </RouterLink>
      </PageHead>

      <div class="progress">
        <strong>{{ $t('count.seen', { found: data.counts.found, expected: data.counts.expected }) }}</strong>
        <progress :value="data.counts.found" :max="data.counts.expected || 1" :aria-label="$t('count.result.found')" />
      </div>

      <section v-if="data.status === 'counting' && session.isIt" class="sheet stack" aria-labelledby="scan">
        <h2 id="scan">{{ $t('count.scanTitle') }}</h2>
        <form class="stack" @submit.prevent="scan(code)">
          <Field v-slot="{ field }" :label="$t('count.scanInput')" :hint="$t('count.scanHint')">
            <span class="adder">
              <input
                ref="input"
                v-bind="field"
                v-model="code"
                class="input mono"
                autocomplete="off"
                autocapitalize="characters"
              />
              <button class="btn">{{ $t('app.add') }}</button>
            </span>
          </Field>
        </form>
        <div role="status">
          <p v-if="said" class="note said" :class="said.look">{{ said.text }}</p>
        </div>
        <Scanner @code="scan" />
      </section>

      <section class="stack" aria-labelledby="lines">
        <div class="row spread">
          <h2 id="lines">{{ $t('count.showAll') }}</h2>
          <Field v-slot="{ field }" :label="$t('count.filter')">
            <select v-bind="field" v-model="result" class="input">
              <option value="">{{ $t('count.showAll') }}</option>
              <option v-for="value in results" :key="value" :value="value">
                {{ $t(`count.result.${value}`) }} ({{ data.counts[value] }})
              </option>
            </select>
          </Field>
        </div>
        <template v-if="items.data.value">
          <CountTable v-if="items.data.value.results.length" :rows="items.data.value.results" :caption="$t('count.showAll')" />
          <Pager v-model="page" :data="items.data.value" />
        </template>
      </section>

      <Confirm
        v-if="closing"
        :title="$t('count.closeTitle')"
        :text="$t('count.closeLead', data.counts.pending)"
        :submit="$t('count.close')"
        :busy="close.busy.value"
        :error="close.error.value"
        @yes="async () => (await close.run()) && (closing = false)"
        @close="closing = false"
      />
      <Confirm
        v-if="cancelling"
        :title="$t('count.cancelTitle')"
        :text="$t('count.cancelLead')"
        :submit="$t('count.cancel')"
        :busy="cancel.busy.value"
        :error="cancel.error.value"
        @yes="async () => (await cancel.run()) && (cancelling = false)"
        @close="cancelling = false"
      />
    </Loaded>
  </div>
</template>

<style scoped>
.progress {
  display: grid;
  gap: var(--s2);
}
.progress strong {
  font-family: var(--head);
  font-size: 2.6rem;
  line-height: 1;
}
progress {
  width: 100%;
  height: 1.1rem;
  appearance: none;
  border: 1px solid var(--line-strong);
  background: var(--paper);
}
progress::-webkit-progress-bar {
  background: var(--paper);
}
progress::-webkit-progress-value {
  background: var(--tape);
}
progress::-moz-progress-bar {
  background: var(--tape);
}
.adder {
  display: flex;
  gap: var(--s2);
}
.said {
  font-size: 1.15rem;
  font-weight: 600;
}
</style>

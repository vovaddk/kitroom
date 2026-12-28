<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, ask, type Schemas } from '@/api/client'
import { explain } from '@/i18n/explain'
import { useAction } from '@/lib/action'
import { useSession } from '@/session'

const { t } = useI18n()
const session = useSession()
const saved = useQuery({ queryKey: ['sla'], queryFn: () => ask(api.GET('/api/sla/')) })
const rows = ref<Schemas['SlaPolicy'][]>([])
watch(
  saved.data,
  (list) => {
    const order = ['urgent', 'high', 'normal', 'low']
    rows.value = (list ?? [])
      .map((one) => ({ ...one }))
      .sort((a, b) => order.indexOf(a.priority) - order.indexOf(b.priority))
  },
  { immediate: true },
)
const at = ref<Schemas['Priority']>('urgent')
const save = useAction(
  async () => {
    for (const { priority, response_minutes, resolve_minutes } of rows.value) {
      at.value = priority
      await ask(
        api.PUT('/api/sla/{priority}/', {
          params: { path: { priority } },
          body: { response_minutes, resolve_minutes },
        }),
      )
    }
    return true
  },
  { inline: true, done: () => t('app.saved') },
)
</script>

<template>
  <form class="sheet stack" aria-labelledby="deadlines" @submit.prevent="save.run()">
    <h2 id="deadlines">{{ $t('settings.deadlines') }}</h2>
    <p class="muted">{{ $t('settings.deadlinesLead') }}</p>
    <p v-if="!session.isManager" class="muted">{{ $t('settings.readOnly') }}</p>
    <div role="alert">
      <p v-if="save.error.value" class="note bad">
        {{ $t(`priority.${at}`) }}: {{ explain(save.error.value) }}
      </p>
    </div>
    <fieldset v-for="row in rows" :key="row.priority" class="line" :disabled="!session.isManager">
      <legend class="legend">{{ $t(`priority.${row.priority}`) }}</legend>
      <label class="small">
        {{ $t('settings.answerIn') }}
        <input v-model.number="row.response_minutes" class="input" type="number" min="1" required />
      </label>
      <label class="small">
        {{ $t('settings.solveIn') }}
        <input v-model.number="row.resolve_minutes" class="input" type="number" min="1" required />
      </label>
    </fieldset>
    <div v-if="session.isManager">
      <button class="btn btn-main" :aria-disabled="save.busy.value">{{ $t('app.save') }}</button>
    </div>
  </form>
</template>

<style scoped>
.line {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(9rem, 1fr));
  gap: var(--s2) var(--s3);
}
</style>

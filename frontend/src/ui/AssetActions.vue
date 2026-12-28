<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, ask, type Schemas } from '@/api/client'
import { fieldError } from '@/i18n/explain'
import { useAction } from '@/lib/action'
import { useSession } from '@/session'
import Field from '@/ui/Field.vue'
import NoteDialog from '@/ui/NoteDialog.vue'
import PlaceSelect from '@/ui/PlaceSelect.vue'

/** What can be done with a thing right now. The server decides again. */
const props = defineProps<{ asset: Schemas['Asset'] }>()
const { t } = useI18n()
const session = useSession()

type Act = 'move' | 'repair' | 'repairDone' | 'found' | 'lost' | 'retire'
const possible: Record<Act, Schemas['AssetState'][]> = {
  move: ['in_stock', 'issued', 'in_repair'],
  repair: ['in_stock'],
  repairDone: ['in_repair'],
  found: ['lost'],
  lost: ['in_stock', 'in_repair', 'issued', 'returning'],
  retire: ['in_stock', 'in_repair', 'lost'],
}
const onlyManager: Act[] = ['lost', 'retire']
const acts = computed(() =>
  (Object.keys(possible) as Act[]).filter(
    (act) =>
      possible[act].includes(props.asset.state) && (session.isManager || !onlyManager.includes(act)),
  ),
)
const labels: Record<Act, 'act.whatWrong' | 'act.whatDone' | 'act.whatHappened' | 'act.note' | 'act.reason'> = {
  move: 'act.note',
  repair: 'act.whatWrong',
  repairDone: 'act.whatDone',
  found: 'act.whatHappened',
  lost: 'act.whatHappened',
  retire: 'act.reason',
}

const open = ref<Act | null>(null)
const place = ref<number | ''>('')
const { run, busy, error, clear } = useAction(
  (act: Act, note: string) => {
    const params = { path: { id: props.asset.id } }
    switch (act) {
      case 'move':
        return ask(api.POST('/api/assets/{id}/relocate/', { params, body: { note, location: Number(place.value) } }))
      case 'repair':
        return ask(api.POST('/api/assets/{id}/start-repair/', { params, body: { note } }))
      case 'repairDone':
        return ask(api.POST('/api/assets/{id}/finish-repair/', { params, body: { note } }))
      case 'found':
        return ask(api.POST('/api/assets/{id}/found/', { params, body: { note, location: Number(place.value) || undefined } }))
      case 'lost':
        return ask(api.POST('/api/assets/{id}/lost/', { params, body: { note } }))
      case 'retire':
        return ask(api.POST('/api/assets/{id}/retire/', { params, body: { note } }))
    }
  },
  { inline: true, mayVanish: true, done: () => t('act.done', { tag: props.asset.tag }) },
)

function start(act: Act) {
  clear()
  place.value = ''
  open.value = act
}
async function send(note: string) {
  if (open.value && (await run(open.value, note))) open.value = null
}
</script>

<template>
  <div class="row">
    <button
      v-for="act in acts"
      :key="act"
      type="button"
      class="btn btn-small"
      :class="{ 'btn-bad': onlyManager.includes(act) }"
      @click="start(act)"
    >
      {{ $t(`act.${act}`) }}
    </button>
    <NoteDialog
      v-if="open"
      :title="`${$t(`act.${open}`)}: ${asset.tag}`"
      :lead="open === 'retire' ? $t('act.retireWarn') : open === 'lost' ? $t('act.lostWarn') : undefined"
      :label="$t(labels[open])"
      :submit="$t(`act.${open}`)"
      :optional="open === 'move'"
      :bad="onlyManager.includes(open)"
      :busy="busy"
      :error="error"
      @send="send"
      @close="open = null"
    >
      <Field
        v-if="open === 'move' || open === 'found'"
        v-slot="{ field }"
        :label="$t('act.newPlace')"
        :error="fieldError(error, 'location')"
      >
        <PlaceSelect
          v-model="place"
          :field="{ ...field, required: open === 'move' }"
          :empty="open === 'found' ? $t('act.stay') : undefined"
        />
      </Field>
    </NoteDialog>
  </div>
</template>

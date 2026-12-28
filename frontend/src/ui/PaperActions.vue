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

/** What IT can do with a hand-over: take the thing back, cancel, close without a signature. */
const props = defineProps<{ paper: Schemas['Assignment'] }>()
const { t } = useI18n()
const session = useSession()

const own = computed(() => props.paper.holder.id === session.me?.id)
const canReceive = computed(
  () =>
    session.isIt &&
    !own.value &&
    !props.paper.received_at &&
    ['active', 'returning'].includes(props.paper.status),
)
const canCancel = computed(() => session.isIt && props.paper.status === 'pending')
const canForce = computed(
  () =>
    session.isManager && !own.value && props.paper.status === 'returning' && !!props.paper.received_at,
)

const open = ref<'receive' | 'cancel' | 'unsigned' | null>(null)
const condition = ref<Schemas['ReturnCondition']>('good')
const place = ref<number | ''>('')
const path = () => ({ params: { path: { id: props.paper.id } } })

const receive = useAction(
  (note: string) =>
    ask(
      api.POST('/api/assignments/{id}/receive/', {
        ...path(),
        body: { condition: condition.value, location: Number(place.value), note },
      }),
    ),
  { inline: true, mayVanish: true, done: () => t('handover.received', { tag: props.paper.asset.tag }) },
)
const cancel = useAction(
  (reason: string) => ask(api.POST('/api/assignments/{id}/cancel/', { ...path(), body: { reason } })),
  { inline: true, mayVanish: true, done: () => t('handover.cancelled') },
)
const force = useAction(
  (reason: string) =>
    ask(api.POST('/api/assignments/{id}/close-unsigned/', { ...path(), body: { reason } })),
  { inline: true, mayVanish: true, done: () => t('handover.unsignedDone') },
)
const close = () => (open.value = null)
</script>

<template>
  <div v-if="canReceive || canCancel || canForce" class="row">
    <button v-if="canReceive" type="button" class="btn btn-small" @click="open = 'receive'">
      {{ $t('handover.receive') }}
    </button>
    <button v-if="canCancel" type="button" class="btn btn-small" @click="open = 'cancel'">
      {{ $t('handover.cancel') }}
    </button>
    <button v-if="canForce" type="button" class="btn btn-small btn-bad" @click="open = 'unsigned'">
      {{ $t('handover.unsigned') }}
    </button>

    <NoteDialog
      v-if="open === 'receive'"
      :title="$t('handover.receiveTitle', { tag: paper.asset.tag })"
      :lead="paper.holder_returned_at ? undefined : $t('handover.receiveLead', { name: paper.holder.full_name })"
      :label="condition === 'damaged' ? $t('handover.damage') : $t('act.note')"
      :submit="$t('handover.receive')"
      :optional="condition === 'good'"
      :busy="receive.busy.value"
      :error="receive.error.value"
      @send="async (note) => (await receive.run(note)) && close()"
      @close="close"
    >
      <fieldset class="stack-tight">
        <legend class="legend">{{ $t('handover.condition') }}</legend>
        <label v-for="value in ['good', 'damaged'] as const" :key="value" class="check">
          <input v-model="condition" type="radio" name="condition" :value="value" />
          {{ $t(`condition.${value}`) }}
        </label>
      </fieldset>
      <Field v-slot="{ field }" :label="$t('act.newPlace')" :error="fieldError(receive.error.value, 'location')">
        <PlaceSelect v-model="place" :field="{ ...field, required: true }" />
      </Field>
    </NoteDialog>
    <NoteDialog
      v-if="open === 'cancel'"
      :title="`${$t('handover.cancel')}: ${paper.asset.tag}`"
      :label="$t('act.reason')"
      :submit="$t('handover.cancel')"
      :busy="cancel.busy.value"
      :error="cancel.error.value"
      @send="async (reason) => (await cancel.run(reason)) && close()"
      @close="close"
    />
    <NoteDialog
      v-if="open === 'unsigned'"
      :title="$t('handover.unsignedTitle', { tag: paper.asset.tag })"
      :lead="$t('handover.unsignedLead')"
      :label="$t('act.reason')"
      :submit="$t('handover.unsigned')"
      bad
      :busy="force.busy.value"
      :error="force.error.value"
      @send="async (reason) => (await force.run(reason)) && close()"
      @close="close"
    />
  </div>
</template>

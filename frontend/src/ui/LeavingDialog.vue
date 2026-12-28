<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import { api, ask, type Schemas } from '@/api/client'
import { fieldError } from '@/i18n/explain'
import { useAction } from '@/lib/action'
import { isoDay } from '@/lib/format'
import Field from '@/ui/Field.vue'
import NoteDialog from '@/ui/NoteDialog.vue'
import PersonPicker from '@/ui/PersonPicker.vue'

const props = defineProps<{ person?: Schemas['Person'] }>()
const emit = defineEmits<{ close: [] }>()
const { t } = useI18n()
const router = useRouter()
const who = ref<Schemas['Person'] | null>(props.person ?? null)
const lastDay = ref(isoDay(new Date()))
const missing = ref(false)

const { run, busy, error } = useAction(
  (note: string, person: number) =>
    ask(api.POST('/api/offboardings/', { body: { person, last_day: lastDay.value, note } })),
  { inline: true, done: () => t('leaving.started') },
)
async function send(note: string) {
  missing.value = !who.value
  if (!who.value) return
  const made = await run(note, who.value.id)
  if (made) await router.push(`/leaving/${made.id}`)
}
</script>

<template>
  <NoteDialog
    :title="$t('leaving.start')"
    :label="$t('leaving.note')"
    :submit="$t('leaving.start')"
    optional
    :busy="busy"
    :error="error"
    @send="send"
    @close="emit('close')"
  >
    <p v-if="person">
      <strong>{{ person.full_name }}</strong>
    </p>
    <Field
      v-else
      v-slot="{ field }"
      :label="$t('leaving.who')"
      :hint="$t('handover.whoHint')"
      :error="missing ? $t('handover.pickPerson') : fieldError(error, 'person')"
    >
      <PersonPicker v-model="who" :field="field" />
    </Field>
    <Field v-slot="{ field }" :label="$t('leaving.lastDay')" :error="fieldError(error, 'last_day')">
      <input v-bind="field" v-model="lastDay" class="input" type="date" required />
    </Field>
  </NoteDialog>
</template>

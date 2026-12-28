<script setup lang="ts">
import { reactive } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, ask, type Schemas } from '@/api/client'
import { fieldError } from '@/i18n/explain'
import { useAction } from '@/lib/action'
import { useSites } from '@/lib/lists'
import { useSession } from '@/session'
import Field from '@/ui/Field.vue'
import FormError from '@/ui/FormError.vue'
import Modal from '@/ui/Modal.vue'

/** Adds a person, or changes what is written about one. */
const props = defineProps<{ person?: Schemas['Person'] }>()
const emit = defineEmits<{ close: []; saved: [person: Schemas['Person']] }>()
const { t } = useI18n()
const session = useSession()
const sites = useSites()
const form = reactive({
  full_name: props.person?.full_name ?? '',
  email: props.person?.email ?? '',
  job_title: props.person?.job_title ?? '',
  department: props.person?.department ?? '',
  site: (props.person?.site.id ?? session.me?.site.id ?? '') as number | '',
  language: props.person?.language ?? ('en' as Schemas['Language']),
  role: 'employee' as Schemas['Role'],
  invite_now: true,
})

const { run, busy, error } = useAction(
  () => {
    const { role, invite_now, ...about } = form
    const body = { ...about, site: Number(form.site) }
    return props.person
      ? ask(api.PATCH('/api/people/{id}/', { params: { path: { id: props.person.id } }, body }))
      : ask(api.POST('/api/people/', { body: { ...body, role, invite_now } }))
  },
  {
    inline: true,
    done: (person) => (props.person ? t('app.saved') : t('people.created', { name: person.full_name })),
  },
)
// Whoever changes the address gets the next link for a password.
const fixedEmail = !!props.person && !session.isManager
async function save() {
  const person = await run()
  if (person) emit('saved', person)
}
</script>

<template>
  <Modal :title="person ? person.full_name : $t('people.newTitle')" @close="emit('close')">
    <form class="stack" @submit.prevent="save">
      <FormError :error="error" />
      <Field v-slot="{ field }" :label="$t('people.name')" :error="fieldError(error, 'full_name')">
        <input v-bind="field" v-model.trim="form.full_name" class="input" maxlength="120" required />
      </Field>
      <Field
        v-slot="{ field }"
        :label="$t('login.email')"
        :hint="fixedEmail ? $t('people.emailByManager') : undefined"
        :error="fieldError(error, 'email')"
      >
        <input v-bind="field" v-model.trim="form.email" class="input" type="email" required :readonly="fixedEmail" />
      </Field>
      <div class="form-grid">
        <Field v-slot="{ field }" :label="$t('people.job')" optional>
          <input v-bind="field" v-model.trim="form.job_title" class="input" maxlength="120" />
        </Field>
        <Field v-slot="{ field }" :label="$t('people.department')" optional>
          <input v-bind="field" v-model.trim="form.department" class="input" maxlength="80" />
        </Field>
        <Field v-slot="{ field }" :label="$t('asset.office')" :error="fieldError(error, 'site')">
          <select v-bind="field" v-model="form.site" class="input" required>
            <option v-for="one in sites.data.value" :key="one.id" :value="one.id">{{ one.name }}</option>
          </select>
        </Field>
        <Field v-slot="{ field }" :label="$t('language.label')">
          <select v-bind="field" v-model="form.language" class="input">
            <option value="en">{{ $t('language.en') }}</option>
            <option value="uk">{{ $t('language.uk') }}</option>
          </select>
        </Field>
        <Field v-if="!person && session.isManager" v-slot="{ field }" :label="$t('people.role')">
          <select v-bind="field" v-model="form.role" class="input">
            <option v-for="one in ['employee', 'technician', 'manager', 'auditor'] as const" :key="one" :value="one">
              {{ $t(`role.${one}`) }}
            </option>
          </select>
        </Field>
      </div>
      <label v-if="!person" class="check">
        <input v-model="form.invite_now" type="checkbox" />{{ $t('people.invite') }}
      </label>
      <div class="row">
        <button class="btn btn-main" :aria-disabled="busy">{{ $t('app.save') }}</button>
        <button type="button" class="btn btn-plain" @click="emit('close')">{{ $t('app.cancel') }}</button>
      </div>
    </form>
  </Modal>
</template>

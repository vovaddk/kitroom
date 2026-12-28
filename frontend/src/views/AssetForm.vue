<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import { api, ApiError, ask } from '@/api/client'
import { explain, fieldError } from '@/i18n/explain'
import { useAction } from '@/lib/action'
import { useModels } from '@/lib/lists'
import Field from '@/ui/Field.vue'
import FormError from '@/ui/FormError.vue'
import PageHead from '@/ui/PageHead.vue'
import PlaceSelect from '@/ui/PlaceSelect.vue'
import QuickAdd from '@/ui/QuickAdd.vue'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const id = Number(route.params.id) || null
const form = reactive({
  tag: '',
  serial: '',
  model: '' as number | '',
  location: '' as number | '',
  purchased_on: '',
  warranty_until: '',
  notes: '',
})
const adding = ref<'model' | 'place' | 'category' | null>(null)
const models = useModels()
const groups = computed(() => {
  const byCategory = new Map<string, NonNullable<typeof models.data.value>>()
  for (const model of models.data.value ?? []) {
    byCategory.set(model.category_name, [...(byCategory.get(model.category_name) ?? []), model])
  }
  return [...byCategory]
})

const present = useQuery({
  queryKey: ['assets', id],
  queryFn: () => ask(api.GET('/api/assets/{id}/', { params: { path: { id: id ?? 0 } } })),
  enabled: id !== null,
})
let filled = false
watch(
  present.data,
  (asset) => {
    if (!asset || filled) return
    filled = true // A refresh in the background must not overwrite what is being typed.
    Object.assign(form, {
      tag: asset.tag,
      serial: asset.serial,
      model: asset.model.id,
      purchased_on: asset.purchased_on ?? '',
      warranty_until: asset.warranty_until ?? '',
      notes: asset.notes,
    })
  },
  { immediate: true },
)

const { run, busy, error } = useAction(
  () => {
    const body = {
      tag: form.tag,
      serial: form.serial,
      model: Number(form.model),
      purchased_on: form.purchased_on || null,
      warranty_until: form.warranty_until || null,
      notes: form.notes,
    }
    return id
      ? ask(api.PATCH('/api/assets/{id}/', { params: { path: { id } }, body }))
      : ask(api.POST('/api/assets/', { body: { ...body, location: Number(form.location) } }))
  },
  { inline: true, done: (asset) => (id ? t('app.saved') : t('equipment.created', { tag: asset.tag })) },
)
function made(what: number) {
  if (adding.value === 'model') form.model = what
  if (adding.value === 'place') form.location = what
  adding.value = null
}
async function save() {
  const asset = await run()
  if (asset) await router.push(`/equipment/${asset.id}`)
}
</script>

<template>
  <div class="view">
    <PageHead
      :title="id ? $t('equipment.editTitle', { tag: present.data.value?.tag ?? '' }) : $t('equipment.newTitle')"
    />
    <p v-if="present.error.value instanceof ApiError" class="note bad" role="alert">
      {{ explain(present.error.value) }}
    </p>
    <form v-else class="sheet stack" @submit.prevent="save">
      <FormError :error="error" />
      <div class="form-grid">
        <Field v-slot="{ field }" :label="$t('asset.tag')" :error="fieldError(error, 'tag')">
          <input v-bind="field" v-model.trim="form.tag" class="input mono" maxlength="40" required />
        </Field>
        <Field v-slot="{ field }" :label="$t('asset.serial')" :error="fieldError(error, 'serial')" optional>
          <input v-bind="field" v-model.trim="form.serial" class="input mono" maxlength="80" />
        </Field>
        <div class="stack-tight">
          <Field v-slot="{ field }" :label="$t('asset.model')" :error="fieldError(error, 'model')">
            <select v-bind="field" v-model="form.model" class="input" required>
              <option value="">{{ $t('equipment.choose') }}</option>
              <optgroup v-for="[name, list] in groups" :key="name" :label="name">
                <option v-for="one in list" :key="one.id" :value="one.id">
                  {{ one.manufacturer }} {{ one.name }}
                </option>
              </optgroup>
            </select>
          </Field>
          <div class="row">
            <button type="button" class="btn btn-small" @click="adding = 'model'">{{ $t('equipment.newModel') }}</button>
            <button type="button" class="btn btn-small" @click="adding = 'category'">
              {{ $t('equipment.newCategory') }}
            </button>
          </div>
        </div>
        <div v-if="!id" class="stack-tight">
          <Field v-slot="{ field }" :label="$t('asset.place')" :error="fieldError(error, 'location')">
            <PlaceSelect v-model="form.location" :field="{ ...field, required: true }" />
          </Field>
          <div>
            <button type="button" class="btn btn-small" @click="adding = 'place'">{{ $t('equipment.newPlace') }}</button>
          </div>
        </div>
        <Field v-slot="{ field }" :label="$t('asset.bought')" :error="fieldError(error, 'purchased_on')" optional>
          <input v-bind="field" v-model="form.purchased_on" class="input" type="date" />
        </Field>
        <Field v-slot="{ field }" :label="$t('asset.warranty')" :error="fieldError(error, 'warranty_until')" optional>
          <input v-bind="field" v-model="form.warranty_until" class="input" type="date" />
        </Field>
        <Field v-slot="{ field }" class="wide" :label="$t('asset.notes')" :error="fieldError(error, 'notes')" optional>
          <textarea v-bind="field" v-model="form.notes" class="input" maxlength="2000" />
        </Field>
      </div>
      <p v-if="id" class="muted small">{{ $t('equipment.placeHint') }}</p>
      <div class="row">
        <button class="btn btn-main" :aria-disabled="busy">{{ $t('app.save') }}</button>
        <RouterLink :to="id ? `/equipment/${id}` : '/equipment'" class="btn btn-plain">
          {{ $t('app.cancel') }}
        </RouterLink>
      </div>
    </form>
    <QuickAdd
      v-if="adding"
      :what="adding"
      @close="adding = null"
      @made="made"
    />
  </div>
</template>

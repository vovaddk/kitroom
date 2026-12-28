<script setup lang="ts">
import { ref } from 'vue'

import { api, ask } from '@/api/client'
import { fieldError } from '@/i18n/explain'
import { useAction } from '@/lib/action'
import { useCategories, useSites } from '@/lib/lists'
import Field from '@/ui/Field.vue'
import FormError from '@/ui/FormError.vue'
import Modal from '@/ui/Modal.vue'

/** A new model, place or category without leaving the form that needs it. */
const props = defineProps<{ what: 'model' | 'place' | 'category' }>()
const emit = defineEmits<{ close: []; made: [id: number] }>()
const categories = useCategories()
const sites = useSites()
const parent = ref<number | ''>('')
const manufacturer = ref('')
const name = ref('')

const { run, busy, error } = useAction(
  async () => {
    if (props.what === 'category') {
      return ask(api.POST('/api/categories/', { body: { name: name.value } }))
    }
    if (props.what === 'place') {
      return ask(api.POST('/api/locations/', { body: { site: Number(parent.value), name: name.value } }))
    }
    const body = { category: Number(parent.value), manufacturer: manufacturer.value, name: name.value }
    return ask(api.POST('/api/models/', { body }))
  },
  { inline: true },
)
async function save() {
  const made = await run()
  if (made) emit('made', made.id)
}
const titles = {
  model: 'equipment.newModel',
  place: 'equipment.newPlace',
  category: 'equipment.newCategory',
} as const
</script>

<template>
  <Modal :title="$t(titles[what])" @close="emit('close')">
    <form class="stack" @submit.prevent="save">
      <FormError :error="error" />
      <Field v-if="what === 'model'" v-slot="{ field }" :label="$t('asset.category')" :error="fieldError(error, 'category')">
        <select v-bind="field" v-model="parent" class="input" required>
          <option value="">{{ $t('equipment.choose') }}</option>
          <option v-for="one in categories.data.value" :key="one.id" :value="one.id">{{ one.name }}</option>
        </select>
      </Field>
      <Field v-if="what === 'place'" v-slot="{ field }" :label="$t('asset.office')" :error="fieldError(error, 'site')">
        <select v-bind="field" v-model="parent" class="input" required>
          <option value="">{{ $t('equipment.choose') }}</option>
          <option v-for="one in sites.data.value" :key="one.id" :value="one.id">{{ one.name }}</option>
        </select>
      </Field>
      <Field v-if="what === 'model'" v-slot="{ field }" :label="$t('equipment.manufacturer')" :error="fieldError(error, 'manufacturer')">
        <input v-bind="field" v-model.trim="manufacturer" class="input" maxlength="60" required />
      </Field>
      <Field v-slot="{ field }" :label="what === 'model' ? $t('equipment.modelName') : $t('settings.holidayName')" :error="fieldError(error, 'name')">
        <input v-bind="field" v-model.trim="name" class="input" maxlength="80" required />
      </Field>
      <div class="row">
        <button class="btn btn-main" :aria-disabled="busy">{{ $t('app.save') }}</button>
        <button type="button" class="btn btn-plain" @click="emit('close')">{{ $t('app.cancel') }}</button>
      </div>
    </form>
  </Modal>
</template>

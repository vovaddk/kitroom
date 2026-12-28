<script setup lang="ts">
import { ref } from 'vue'

import type { ApiError } from '@/api/client'
import { fieldError } from '@/i18n/explain'
import Field from '@/ui/Field.vue'
import FormError from '@/ui/FormError.vue'
import Modal from '@/ui/Modal.vue'

/** Asks for one text and does one thing with it. Used for all "why?" questions. */
defineProps<{
  title: string
  lead?: string
  label: string
  hint?: string
  submit: string
  optional?: boolean
  bad?: boolean
  busy: boolean
  error: ApiError | null
}>()
const emit = defineEmits<{ close: []; send: [text: string] }>()
const text = ref('')
</script>

<template>
  <Modal :title="title" @close="emit('close')">
    <form class="stack" @submit.prevent="emit('send', text.trim())">
      <p v-if="lead">{{ lead }}</p>
      <FormError :error="error" />
      <slot />
      <Field
        v-slot="{ field }"
        :label="label"
        :hint="hint"
        :optional="optional"
        :error="fieldError(error, 'note') || fieldError(error, 'reason')"
      >
        <textarea v-bind="field" v-model="text" class="input" maxlength="500" :required="!optional" />
      </Field>
      <div class="row">
        <button class="btn" :class="bad ? 'btn-bad' : 'btn-main'" :aria-disabled="busy">
          {{ submit }}
        </button>
        <button type="button" class="btn btn-plain" @click="emit('close')">{{ $t('app.cancel') }}</button>
      </div>
    </form>
  </Modal>
</template>

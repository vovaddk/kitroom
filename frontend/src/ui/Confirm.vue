<script setup lang="ts">
import type { ApiError } from '@/api/client'
import FormError from '@/ui/FormError.vue'
import Modal from '@/ui/Modal.vue'

defineProps<{
  title: string
  text: string
  submit: string
  busy: boolean
  error: ApiError | null
}>()
const emit = defineEmits<{ yes: []; close: [] }>()
</script>

<template>
  <Modal :title="title" @close="emit('close')">
    <p>{{ text }}</p>
    <FormError :error="error" />
    <div class="row">
      <button type="button" class="btn btn-main" :aria-disabled="busy" @click="emit('yes')">{{ submit }}</button>
      <button type="button" class="btn btn-plain" @click="emit('close')">{{ $t('app.cancel') }}</button>
    </div>
  </Modal>
</template>

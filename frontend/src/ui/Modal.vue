<script setup lang="ts">
import { onBeforeUnmount, onMounted, useId, useTemplateRef } from 'vue'

defineProps<{ title: string }>()
const emit = defineEmits<{ close: [] }>()
const dialog = useTemplateRef('dialog')
const id = useId()

// Rendered with `v-if`: it exists only while it is open, so forms always start empty.
onMounted(() => dialog.value?.showModal())
// The browser gives the focus back to the button that opened it only when a dialog is closed.
onBeforeUnmount(() => dialog.value?.close())
</script>

<template>
  <dialog ref="dialog" class="dialog" :aria-labelledby="id" @close="emit('close')">
    <div class="head">
      <h2 :id="id">{{ title }}</h2>
      <button
        type="button"
        class="btn btn-plain btn-small"
        :aria-label="$t('app.close')"
        @click="dialog?.close()"
      >
        <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
          <path d="M3 3l10 10M13 3L3 13" stroke="currentColor" stroke-width="2" />
        </svg>
      </button>
    </div>
    <div class="body stack"><slot /></div>
  </dialog>
</template>

<style scoped>
.head {
  display: flex;
  justify-content: space-between;
  align-items: start;
  gap: var(--s3);
  padding: var(--s4) var(--s4) 0 var(--s5);
}
.head h2 {
  padding-top: 0.4rem;
}
.body {
  padding: var(--s4) var(--s5) var(--s5);
}
</style>

<script setup lang="ts">
import { computed, useId } from 'vue'

const props = defineProps<{ label: string; hint?: string; error?: string; optional?: boolean }>()
const id = useId()
/** What the control inside needs: `<input v-bind="field">`. */
const field = computed(() => ({
  id,
  'aria-describedby':
    [props.hint && `${id}-hint`, props.error && `${id}-error`].filter(Boolean).join(' ') ||
    undefined,
  'aria-invalid': props.error ? ('true' as const) : undefined,
}))
</script>

<template>
  <div class="field">
    <label :for="id">
      {{ label }}
      <span v-if="optional" class="hint">({{ $t('app.optional') }})</span>
    </label>
    <slot :field="field" />
    <p v-if="hint" :id="`${id}-hint`" class="hint">{{ hint }}</p>
    <p v-if="error" :id="`${id}-error`" class="wrong">{{ error }}</p>
  </div>
</template>

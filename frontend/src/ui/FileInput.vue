<script setup lang="ts">
import { useTemplateRef, watch } from 'vue'

defineProps<{ field?: Record<string, unknown>; accept?: string; multiple?: boolean }>()
const files = defineModel<File[]>({ required: true })
const input = useTemplateRef('input')

watch(files, (list) => {
  if (!list.length && input.value) input.value.value = ''
})
function chosen(event: Event) {
  files.value = [...((event.target as HTMLInputElement).files ?? [])]
}
</script>

<template>
  <input ref="input" v-bind="field" class="input" type="file" :accept="accept" :multiple="multiple" @change="chosen" />
</template>

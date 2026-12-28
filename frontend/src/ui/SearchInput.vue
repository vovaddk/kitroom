<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'

/** Waits until the person stops typing, so each letter does not become a request. */
const model = defineModel<string>({ required: true })
const text = ref(model.value)
let timer: ReturnType<typeof setTimeout> | undefined

watch(model, (value) => {
  if (value !== text.value.trim()) text.value = value
})
watch(text, (value) => {
  clearTimeout(timer)
  timer = setTimeout(() => (model.value = value.trim()), 300)
})
onBeforeUnmount(() => clearTimeout(timer))
</script>

<template>
  <input v-model="text" type="search" class="input" autocomplete="off" />
</template>

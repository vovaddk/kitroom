<script setup lang="ts">
import { onMounted, useTemplateRef, watchEffect } from 'vue'

import { cameFromInside } from '@/lib/arrival'

const props = defineProps<{ title: string; lead?: string }>()
const heading = useTemplateRef('heading')

watchEffect(() => {
  document.title = `${props.title} · Kitroom`
})
// After a link a new page is announced and the keyboard continues from its beginning. The link in the navigation
// still has the focus then; only a field of the page itself may keep it.
onMounted(() => {
  if (!cameFromInside()) return
  const content = document.getElementById('content')
  const now = document.activeElement
  if (now && now !== content && content?.contains(now)) return
  heading.value?.focus({ preventScroll: true })
})
</script>

<template>
  <header class="page-head">
    <div class="words">
      <slot name="above" />
      <h1 ref="heading" tabindex="-1">{{ title }}</h1>
      <p v-if="lead" class="lead">{{ lead }}</p>
    </div>
    <div v-if="$slots.default" class="row actions no-print"><slot /></div>
  </header>
</template>

<style scoped>
.page-head {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: end;
  gap: var(--s4);
}
.words {
  display: grid;
  gap: var(--s2);
  flex: 1 1 18rem;
}
h1 {
  overflow-wrap: anywhere;
}
.lead {
  max-width: 60ch;
  color: var(--ink-2);
}
</style>

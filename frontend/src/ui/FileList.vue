<script setup lang="ts">
import type { Schemas } from '@/api/client'
import { useFormat } from '@/lib/format'

defineProps<{ files: Schemas['Attachment'][] }>()
const format = useFormat()
</script>

<template>
  <ul v-if="files.length" class="files">
    <li v-for="file in files" :key="file.id">
      <a :href="`/api/attachments/${file.id}/`" download>{{ file.name }}</a>
      <span class="small muted">{{ format.size(file.size) }}</span>
    </li>
  </ul>
</template>

<style scoped>
.files {
  display: grid;
  gap: var(--s1);
}
.files li {
  display: flex;
  flex-wrap: wrap;
  gap: 0 var(--s2);
  align-items: baseline;
  overflow-wrap: anywhere;
}
</style>

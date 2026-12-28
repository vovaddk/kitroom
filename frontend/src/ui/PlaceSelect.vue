<script setup lang="ts">
import { computed } from 'vue'

import type { Schemas } from '@/api/client'
import { useLocations } from '@/lib/lists'

const props = defineProps<{ field?: Record<string, unknown>; site?: number; empty?: string }>()
const model = defineModel<number | ''>({ required: true })
const { data } = useLocations()

const groups = computed(() => {
  const bySite = new Map<string, Schemas['Location'][]>()
  for (const place of data.value ?? []) {
    if (props.site && place.site !== props.site) continue
    bySite.set(place.site_name, [...(bySite.get(place.site_name) ?? []), place])
  }
  return [...bySite]
})
</script>

<template>
  <select v-bind="field" v-model="model" class="input">
    <option value="">{{ empty ?? $t('equipment.choose') }}</option>
    <optgroup v-for="[name, places] in groups" :key="name" :label="name">
      <option v-for="place in places" :key="place.id" :value="place.id">{{ place.name }}</option>
    </optgroup>
  </select>
</template>

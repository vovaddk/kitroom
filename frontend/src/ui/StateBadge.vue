<script setup lang="ts">
import type { Schemas } from '@/api/client'

defineProps<{ state: Schemas['AssetState'] }>()
const look: Record<Schemas['AssetState'], string> = {
  new: '',
  in_stock: 'good',
  awaiting: 'warn',
  issued: 'info',
  returning: 'warn',
  in_repair: 'warn',
  lost: 'bad',
  retired: '',
}
</script>

<template>
  <span class="badge" :class="look[state]">{{ $t(`state.${state}`) }}</span>
</template>

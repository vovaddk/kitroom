<script setup lang="ts">
import type { Schemas } from '@/api/client'

defineProps<{ status: Schemas['AssignmentStatus'] }>()
const look: Record<Schemas['AssignmentStatus'], string> = {
  pending: 'warn',
  active: 'info',
  returning: 'warn',
  returned: 'good',
  declined: 'bad',
  cancelled: '',
  lost: 'bad',
}
</script>

<template>
  <span class="badge" :class="look[status]">{{ $t(`paper.${status}`) }}</span>
</template>

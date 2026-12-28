<script setup lang="ts">
import type { Schemas } from '@/api/client'

defineProps<{ ticket: Pick<Schemas['TicketList'], 'status' | 'priority' | 'overdue'> }>()
const look: Record<Schemas['TicketStatus'], string> = {
  new: 'info',
  in_progress: 'warn',
  waiting: '',
  resolved: 'good',
  closed: '',
  cancelled: '',
}
</script>

<template>
  <span class="row badges">
    <span class="badge" :class="look[ticket.status]">{{ $t(`ticketStatus.${ticket.status}`) }}</span>
    <span v-if="ticket.overdue" class="badge bad">{{ $t('ticket.overdue') }}</span>
    <span v-if="ticket.priority === 'high' || ticket.priority === 'urgent'" class="badge warn">
      {{ $t(`priority.${ticket.priority}`) }}
    </span>
  </span>
</template>

<style scoped>
.badges {
  gap: var(--s1);
}
</style>

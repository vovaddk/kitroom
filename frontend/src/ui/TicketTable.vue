<script setup lang="ts">
import type { Schemas } from '@/api/client'
import { useFormat } from '@/lib/format'
import { useSession } from '@/session'
import TicketBadges from '@/ui/TicketBadges.vue'

defineProps<{ rows: Schemas['TicketList'][] }>()
const format = useFormat()
const session = useSession()
const done = (ticket: Schemas['TicketList']) =>
  ['resolved', 'closed', 'cancelled'].includes(ticket.status)
</script>

<template>
  <div class="table-box">
    <div class="table-scroll">
      <table class="table">
        <caption class="visually-hidden">{{ $t('ticket.title') }}</caption>
        <thead>
          <tr>
            <th scope="col">{{ $t('ticket.subject') }}</th>
            <th scope="col">{{ $t('ticket.status') }}</th>
            <th v-if="session.readsAll" scope="col">{{ $t('ticket.requester') }}</th>
            <th scope="col">{{ $t('ticket.assignee') }}</th>
            <th scope="col">{{ $t('ticket.solveBy') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="ticket in rows" :key="ticket.id">
            <th scope="row">
              <RouterLink :to="`/tickets/${ticket.id}`">{{ ticket.title }}</RouterLink>
              <span class="small muted sub">
                #{{ ticket.id }} · {{ $t(`ticket.kindShort.${ticket.kind}`) }}
                <template v-if="ticket.asset"> · {{ ticket.asset.model_name }}</template>
              </span>
            </th>
            <td :data-label="$t('ticket.status')"><TicketBadges :ticket="ticket" /></td>
            <td v-if="session.readsAll" :data-label="$t('ticket.requester')">
              {{ ticket.requester.full_name }}
            </td>
            <td :data-label="$t('ticket.assignee')">
              {{ ticket.assignee?.full_name ?? $t('ticket.nobody') }}
            </td>
            <td :data-label="$t('ticket.solveBy')">
              <template v-if="done(ticket)">—</template>
              <time v-else :datetime="ticket.resolve_due" :title="format.moment(ticket.resolve_due)">
                {{ format.relative(ticket.resolve_due) }}
              </time>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.sub {
  display: block;
  font-weight: 400;
}
</style>

<script setup lang="ts">
import type { Schemas } from '@/api/client'
import { useFormat } from '@/lib/format'
import PaperActions from '@/ui/PaperActions.vue'
import PaperBadge from '@/ui/PaperBadge.vue'
import TagLabel from '@/ui/TagLabel.vue'

defineProps<{ rows: Schemas['Assignment'][]; hidePerson?: boolean }>()
const format = useFormat()
</script>

<template>
  <div class="table-box">
    <div class="table-scroll">
      <table class="table">
        <caption class="visually-hidden">{{ $t('handover.title') }}</caption>
        <thead>
          <tr>
            <th scope="col">{{ $t('handover.what') }}</th>
            <th v-if="!hidePerson" scope="col">{{ $t('handover.who') }}</th>
            <th scope="col">{{ $t('handover.status') }}</th>
            <th scope="col">{{ $t('ticket.created') }}</th>
            <td></td>
          </tr>
        </thead>
        <tbody>
          <tr v-for="paper in rows" :key="paper.id">
            <th scope="row">
              <RouterLink :to="`/equipment/${paper.asset.id}`" class="thing">
                <TagLabel :tag="paper.asset.tag" />
              </RouterLink>
              <span class="small name">{{ paper.asset.model_name }}</span>
            </th>
            <td v-if="!hidePerson" :data-label="$t('handover.who')">
              <span>
                <RouterLink :to="`/people/${paper.holder.id}`">{{ paper.holder.full_name }}</RouterLink>
              </span>
            </td>
            <td :data-label="$t('handover.status')">
              <span>
                <PaperBadge :status="paper.status" />
                <span v-if="paper.status === 'returning'" class="small muted sub">
                  {{
                    paper.received_at
                      ? $t('handover.needsHolder', { name: paper.holder.full_name })
                      : $t('handover.needsIt')
                  }}
                </span>
                <span v-if="paper.close_note || paper.unsigned_reason" class="small muted sub">
                  {{ paper.close_note || paper.unsigned_reason }}
                </span>
                <span v-if="paper.condition === 'damaged'" class="small sub">
                  {{ $t('condition.damaged') }}: {{ paper.return_note }}
                </span>
              </span>
            </td>
            <td :data-label="$t('ticket.created')">
              <span class="small">
                {{ format.moment(paper.issued_at) }}
                <span class="muted sub">{{ $t('handover.gave', { name: paper.issued_by.full_name }) }}</span>
                <RouterLink v-if="paper.ticket" :to="`/tickets/${paper.ticket}`">
                  {{ $t('handover.forTicket', { id: `#${paper.ticket}` }) }}
                </RouterLink>
              </span>
            </td>
            <td><PaperActions :paper="paper" /></td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.thing {
  text-decoration: none;
}
.name,
.sub {
  display: block;
  font-weight: 400;
}
</style>

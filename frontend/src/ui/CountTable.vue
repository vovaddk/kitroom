<script setup lang="ts">
import type { Schemas } from '@/api/client'
import { useFormat } from '@/lib/format'
import TableBox from '@/ui/TableBox.vue'

defineProps<{ rows: Schemas['StocktakeItem'][]; caption: string }>()
const format = useFormat()
const look: Record<Schemas['StocktakeResult'], string> = {
  pending: '',
  found: 'good',
  missing: 'bad',
  moved: 'info',
  unexpected: 'warn',
  unknown: 'warn',
}
</script>

<template>
  <TableBox :caption="caption" :heads="[$t('asset.tag'), $t('asset.model'), $t('count.outcome'), $t('count.recorded'), $t('count.scanned')]">
    <tr v-for="item in rows" :key="item.id">
      <th scope="row">
        <RouterLink v-if="item.asset" :to="`/equipment/${item.asset.id}`" class="mono">{{ item.code }}</RouterLink>
        <span v-else class="mono">{{ item.code }}</span>
      </th>
      <td :data-label="$t('asset.model')">{{ item.asset?.model_name ?? '—' }}</td>
      <td :data-label="$t('count.outcome')">
        <span><span class="badge" :class="look[item.result]">{{ $t(`count.result.${item.result}`) }}</span></span>
      </td>
      <td :data-label="$t('count.recorded')">
        <span>
          <template v-if="item.recorded_state">{{ $t(`state.${item.recorded_state}`) }}</template>
          <span class="small muted sub">{{ item.recorded_holder?.full_name ?? item.recorded_location?.name }}</span>
        </span>
      </td>
      <td :data-label="$t('count.scanned')">{{ format.moment(item.scanned_at) }}</td>
    </tr>
  </TableBox>
</template>

<style scoped>
.sub {
  display: block;
}
</style>

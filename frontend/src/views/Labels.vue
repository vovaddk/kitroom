<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import { api, ask } from '@/api/client'
import Loaded from '@/ui/Loaded.vue'
import PageHead from '@/ui/PageHead.vue'

const route = useRoute()
const ids = computed(() => String(route.query.ids ?? '').replace(/[^\d,]/g, ''))
const labels = useQuery({
  queryKey: computed(() => ['labels', ids.value]),
  queryFn: () => ask(api.GET('/api/assets/labels/', { params: { query: { ids: ids.value } } })),
  enabled: computed(() => ids.value !== ''),
})
const print = () => window.print()
</script>

<template>
  <div class="view">
    <PageHead class="no-print" :title="$t('labels.title')" :lead="$t('labels.lead')">
      <button v-if="ids" type="button" class="btn btn-main" @click="print">{{ $t('labels.print') }}</button>
    </PageHead>
    <p v-if="!ids" class="sheet">
      {{ $t('labels.nothing') }} <RouterLink to="/equipment">{{ $t('equipment.title') }}</RouterLink>
    </p>
    <Loaded
      v-else
      v-slot="{ data }"
      :query="{ data: labels.data.value, error: labels.error.value, refetch: labels.refetch }"
    >
      <ul class="labels">
        <li v-for="label in data" :key="label.id" class="print-label">
          <img :src="label.qr" :alt="`QR: ${label.url}`" />
          <div>
            <strong class="mono">{{ label.tag }}</strong>
            <span>{{ label.model_name }}</span>
            <span class="mono">{{ label.serial }}</span>
          </div>
        </li>
      </ul>
    </Loaded>
  </div>
</template>

<style scoped>
.labels {
  display: grid;
  grid-template-columns: repeat(auto-fill, 62mm);
  gap: 4mm;
}
/* Paper is white and ink is black, also on a dark screen. */
.print-label {
  display: grid;
  grid-template-columns: 25mm 1fr;
  align-items: center;
  gap: 2mm;
  width: 62mm;
  height: 29mm;
  padding: 2mm;
  overflow: hidden;
  color: #000;
  background: #fff;
  border: 1px dashed #888;
}
.print-label img {
  width: 25mm;
  height: 25mm;
}
.print-label div {
  display: grid;
  gap: 1mm;
  font-size: 2.6mm;
  line-height: 1.2;
  overflow-wrap: anywhere;
}
.print-label strong {
  font-size: 3.6mm;
}
@media (max-width: 40rem) {
  .labels {
    justify-content: center;
  }
}
</style>

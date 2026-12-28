<script setup lang="ts">
import type { Schemas } from '@/api/client'
import { daysUntil, useFormat } from '@/lib/format'
import StateBadge from '@/ui/StateBadge.vue'
import TagLabel from '@/ui/TagLabel.vue'

defineProps<{ rows: Schemas['AssetList'][]; pickable?: boolean }>()
const picked = defineModel<number[]>('picked', { default: () => [] })
const format = useFormat()

function pick(id: number) {
  picked.value = picked.value.includes(id)
    ? picked.value.filter((one) => one !== id)
    : [...picked.value, id]
}
</script>

<template>
  <div class="table-box">
    <div class="table-scroll">
      <table class="table">
        <caption class="visually-hidden">{{ $t('equipment.title') }}</caption>
        <thead>
          <tr>
            <td v-if="pickable" class="pick"></td>
            <th scope="col">{{ $t('asset.tag') }}</th>
            <th scope="col">{{ $t('asset.model') }}</th>
            <th scope="col">{{ $t('asset.state') }}</th>
            <th scope="col">{{ $t('asset.holder') }} / {{ $t('asset.place') }}</th>
            <th scope="col">{{ $t('asset.warranty') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="asset in rows" :key="asset.id">
            <td v-if="pickable" class="pick">
              <input
                type="checkbox"
                :checked="picked.includes(asset.id)"
                :aria-label="$t('equipment.pick', { tag: asset.tag })"
                @change="pick(asset.id)"
              />
            </td>
            <th scope="row">
              <RouterLink :to="`/equipment/${asset.id}`" class="tag"><TagLabel :tag="asset.tag" /></RouterLink>
            </th>
            <td :data-label="$t('asset.model')">
              <span>
                {{ asset.model_name }}
                <span class="mono muted sub">{{ asset.serial }}</span>
              </span>
            </td>
            <td :data-label="$t('asset.state')"><span><StateBadge :state="asset.state" /></span></td>
            <td :data-label="$t('asset.holder')">
              <span>
                <RouterLink v-if="asset.holder" :to="`/people/${asset.holder.id}`">
                  {{ asset.holder.full_name }}
                </RouterLink>
                <template v-else>{{ asset.location.name }}, {{ asset.location.site_name }}</template>
              </span>
            </td>
            <td :data-label="$t('asset.warranty')">
              <span>
                {{ format.day(asset.warranty_until) }}
                <span v-if="asset.warranty_until" class="small muted sub">
                  <template v-if="daysUntil(asset.warranty_until) < 0">{{ $t('asset.warrantyOver') }}</template>
                  <template v-else-if="daysUntil(asset.warranty_until) <= 90">
                    {{ $t('asset.warrantyLeft', daysUntil(asset.warranty_until)) }}
                  </template>
                </span>
              </span>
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
}
.tag {
  text-decoration: none;
}
.pick {
  width: 3rem;
}
.pick input {
  width: 1.35rem;
  height: 1.35rem;
  margin: 0;
}
@container (width < 44rem) {
  .table tbody tr {
    position: relative;
  }
  .pick {
    position: absolute;
    right: var(--s4);
    top: var(--s3);
    width: auto;
  }
}
</style>

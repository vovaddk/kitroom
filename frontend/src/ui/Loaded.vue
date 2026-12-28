<script setup lang="ts" generic="T">
import { ApiError } from '@/api/client'
import { explain } from '@/i18n/explain'

/** Shows waiting and failure of a query in one place, and the content when it is there. */
defineProps<{
  query: { data: T | undefined; error: Error | null; refetch: () => unknown }
}>()
defineSlots<{ default(props: { data: NonNullable<T> }): unknown }>()
</script>

<template>
  <slot v-if="query.data !== undefined && query.data !== null" :data="query.data as NonNullable<T>" />
  <div v-else-if="query.error" class="note bad row spread" role="alert">
    <span>
      {{ query.error instanceof ApiError ? explain(query.error) : $t('app.failed') }}
    </span>
    <button type="button" class="btn btn-small" @click="query.refetch()">
      {{ $t('app.again') }}
    </button>
  </div>
  <p v-else class="muted waiting" role="status">{{ $t('app.loading') }}</p>
</template>

<style scoped>
.waiting {
  animation: appear 200ms 250ms both;
}
@keyframes appear {
  from {
    opacity: 0;
  }
}
</style>

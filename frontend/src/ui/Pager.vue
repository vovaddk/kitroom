<script setup lang="ts">
defineProps<{ data: { count: number; page: number; pages: number } }>()
const page = defineModel<number>({ required: true })
</script>

<template>
  <nav class="row spread" :aria-label="$t('pager.label')">
    <p class="muted small" role="status">{{ $t('pager.count', data.count) }}</p>
    <div v-if="data.pages > 1" class="row">
      <button
        type="button"
        class="btn btn-small"
        :disabled="data.page <= 1"
        @click="page = data.page - 1"
      >
        {{ $t('pager.prev') }}
      </button>
      <span class="small">{{ $t('pager.of', { page: data.page, pages: data.pages }) }}</span>
      <button
        type="button"
        class="btn btn-small"
        :disabled="data.page >= data.pages"
        @click="page = data.page + 1"
      >
        {{ $t('pager.next') }}
      </button>
    </div>
  </nav>
</template>

<script setup lang="ts">
import PageHead from '@/ui/PageHead.vue'
</script>

<template>
  <div class="view">
    <PageHead :title="$t('notFound.title')" :lead="$t('notFound.lead')" />
    <p>
      <RouterLink to="/" class="btn btn-main">{{ $t('notFound.home') }}</RouterLink>
    </p>
  </div>
</template>

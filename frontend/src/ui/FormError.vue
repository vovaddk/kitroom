<script setup lang="ts">
import type { ApiError } from '@/api/client'
import { explain } from '@/i18n/explain'

defineProps<{ error: ApiError | null }>()
</script>

<template>
  <div role="alert">
    <p v-if="error" class="note bad">
      {{ error.code === 'invalid' ? $t('app.fixFields') : explain(error) }}
    </p>
  </div>
</template>

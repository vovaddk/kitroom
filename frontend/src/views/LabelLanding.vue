<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api, ApiError, ask } from '@/api/client'
import { explain } from '@/i18n/explain'
import { useSession } from '@/session'
import PageHead from '@/ui/PageHead.vue'
import TagLabel from '@/ui/TagLabel.vue'

/** The address inside every QR code. IT gets the card, others only what is written on them. */
const route = useRoute()
const router = useRouter()
const session = useSession()
const tag = String(route.params.tag)
const foreign = ref(false)
const problem = ref('')

onMounted(async () => {
  try {
    if (session.readsAll) {
      const asset = await ask(api.GET('/api/assets/by-tag/{tag}/', { params: { path: { tag } } }))
      await router.replace(`/equipment/${asset.id}`)
      return
    }
    const kit = await ask(api.GET('/api/my/kit/', { params: { query: { page_size: 100 } } }))
    const mine = kit.results.some(
      (one) => !one.closed_at && one.asset.tag.toUpperCase() === tag.toUpperCase(),
    )
    if (mine) await router.replace('/kit')
    else foreign.value = true
  } catch (error) {
    if (!(error instanceof ApiError)) throw error
    problem.value = explain(error)
  }
})
</script>

<template>
  <div v-if="foreign || problem" class="view">
    <PageHead :title="foreign ? $t('kit.foreignTitle') : $t('notFound.title')">
      <template #above><TagLabel :tag="tag" big /></template>
    </PageHead>
    <p>{{ foreign ? $t('kit.foreign', { tag }) : problem }}</p>
    <p>
      <RouterLink to="/scan" class="btn btn-main">{{ $t('scan.title') }}</RouterLink>
    </p>
  </div>
  <p v-else class="muted" role="status">{{ $t('app.loading') }}</p>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'

import { tagFrom } from '@/lib/tag'
import Field from '@/ui/Field.vue'
import PageHead from '@/ui/PageHead.vue'
import Scanner from '@/ui/Scanner.vue'

const router = useRouter()
const code = ref('')
function open(text: string) {
  const tag = tagFrom(text)
  if (tag) void router.push({ name: 'label', params: { tag } })
}
</script>

<template>
  <div class="view narrow">
    <PageHead :title="$t('scan.title')" :lead="$t('scan.lead')" />
    <Scanner @code="open" />
    <form class="sheet stack" @submit.prevent="open(code)">
      <Field v-slot="{ field }" :label="$t('scan.manual')">
        <input v-bind="field" v-model="code" class="input mono" autocomplete="off" autocapitalize="characters" required />
      </Field>
      <button class="btn">{{ $t('scan.open') }}</button>
    </form>
  </div>
</template>

<style scoped>
.narrow {
  max-width: 34rem;
}
</style>

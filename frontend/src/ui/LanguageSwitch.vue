<script setup lang="ts">
import { useI18n } from 'vue-i18n'

import { useAction } from '@/lib/action'
import { useSession } from '@/session'
import type { Lang } from '@/i18n'

const { locale } = useI18n()
const session = useSession()
const choose = useAction((language: Lang) => session.choose(language))
const names: Record<Lang, string> = { en: 'English', uk: 'Українська' }
</script>

<template>
  <div class="row" role="group" :aria-label="$t('language.label')">
    <button
      v-for="(name, code) in names"
      :key="code"
      type="button"
      class="btn btn-small"
      :class="{ 'btn-main': locale === code }"
      :lang="code"
      :aria-pressed="locale === code"
      @click="choose.run(code)"
    >
      {{ name }}
    </button>
  </div>
</template>

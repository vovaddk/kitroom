<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { fieldError } from '@/i18n/explain'
import { useAction } from '@/lib/action'
import { safeNext } from '@/router'
import { useSession } from '@/session'
import Field from '@/ui/Field.vue'
import FormError from '@/ui/FormError.vue'
import GuestCard from '@/ui/GuestCard.vue'

const session = useSession()
const route = useRoute()
const router = useRouter()
const email = ref('')
const password = ref('')

const { run, busy, error } = useAction(
  async () => {
    await session.load()
    await session.login(email.value, password.value)
    await router.push(safeNext(route.query.next))
  },
  { inline: true },
)
</script>

<template>
  <GuestCard :title="$t('login.title')" :lead="$t('login.lead')">
    <form class="stack" @submit.prevent="run()">
      <FormError :error="error" />
      <Field v-slot="{ field }" :label="$t('login.email')" :error="fieldError(error, 'email')">
        <input v-bind="field" v-model="email" class="input" type="email" autocomplete="username" required />
      </Field>
      <Field v-slot="{ field }" :label="$t('login.password')" :error="fieldError(error, 'password')">
        <input
          v-bind="field"
          v-model="password"
          class="input"
          type="password"
          autocomplete="current-password"
          required
        />
      </Field>
      <button class="btn btn-main" :aria-disabled="busy">{{ $t('login.submit') }}</button>
    </form>
    <p class="small muted">{{ $t('login.forgot') }}</p>
  </GuestCard>
</template>

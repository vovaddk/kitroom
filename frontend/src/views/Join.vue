<script setup lang="ts">
import { onMounted, ref, shallowRef } from 'vue'
import { useRouter } from 'vue-router'

import { api, ApiError, ask, type Schemas } from '@/api/client'
import { explain, fieldError } from '@/i18n/explain'
import { useAction } from '@/lib/action'
import { useSession } from '@/session'
import Field from '@/ui/Field.vue'
import FormError from '@/ui/FormError.vue'
import GuestCard from '@/ui/GuestCard.vue'

const session = useSession()
const router = useRouter()
const info = shallowRef<Schemas['InvitationInfo'] | null>(null)
const bad = ref(false)
const failed = ref('')
const password = ref('')
let secret = ''

async function look() {
  failed.value = ''
  try {
    await session.load()
    info.value = await ask(api.POST('/api/invitations/inspect/', { body: { secret } }))
  } catch (problem) {
    if (!(problem instanceof ApiError)) throw problem
    // Only the server knows that a link is dead. A lost connection says nothing about it.
    if (problem.code === 'invitation_invalid') bad.value = true
    else failed.value = explain(problem)
  }
}
onMounted(() => {
  // The secret stands after "#", so it never reaches a server log or a Referer header.
  secret = location.hash.slice(1)
  if (secret) return look()
  bad.value = true
})

const { run, busy, error } = useAction(
  async () => {
    const body = { secret, password: password.value }
    session.take(await ask(api.POST('/api/invitations/accept/', { body })))
    await router.replace('/')
  },
  { inline: true },
)
</script>

<template>
  <GuestCard v-if="bad" :title="$t('join.badTitle')" :lead="$t('join.bad')" />
  <GuestCard v-else-if="failed" :title="$t('app.failed')" :lead="failed">
    <button type="button" class="btn btn-main" @click="look">{{ $t('app.again') }}</button>
  </GuestCard>
  <GuestCard
    v-else-if="info"
    :title="$t('join.title', { name: info.full_name })"
    :lead="$t('join.lead', { email: info.email })"
  >
    <form class="stack" @submit.prevent="run()">
      <FormError :error="error" />
      <input type="email" class="visually-hidden" autocomplete="username" :value="info.email" readonly tabindex="-1" aria-hidden="true" />
      <Field
        v-slot="{ field }"
        :label="$t('join.password')"
        :hint="$t('join.hint')"
        :error="fieldError(error, 'password')"
      >
        <input
          v-bind="field"
          v-model="password"
          class="input"
          type="password"
          autocomplete="new-password"
          minlength="10"
          required
        />
      </Field>
      <button class="btn btn-main" :aria-disabled="busy">{{ $t('join.submit') }}</button>
    </form>
  </GuestCard>
</template>

<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, ask } from '@/api/client'
import { fieldError } from '@/i18n/explain'
import { useAction } from '@/lib/action'
import { useFormat } from '@/lib/format'
import { chooseTheme, theme, type Theme } from '@/lib/theme'
import { useSession } from '@/session'
import DeadlineSettings from '@/ui/DeadlineSettings.vue'
import Field from '@/ui/Field.vue'
import FormError from '@/ui/FormError.vue'
import LanguageSwitch from '@/ui/LanguageSwitch.vue'
import OfficeCalendar from '@/ui/OfficeCalendar.vue'
import PageHead from '@/ui/PageHead.vue'

const { t } = useI18n()
const session = useSession()
const format = useFormat()
const themes: Theme[] = ['auto', 'light', 'dark']

const secret = reactive({ old_password: '', password: '' })
const password = useAction(
  async () => {
    session.take(await ask(api.POST('/api/session/password/', { body: { ...secret } })))
    secret.old_password = secret.password = ''
    fresh.value = ''
    return true
  },
  { inline: true, done: () => t('settings.passwordDone') },
)

const tokens = useQuery({ queryKey: ['tokens'], queryFn: () => ask(api.GET('/api/tokens/')) })
const wanted = reactive({ name: '', can_write: false, days: 90 })
const fresh = ref('')
const create = useAction(
  async () => {
    fresh.value = (await ask(api.POST('/api/tokens/', { body: { ...wanted } }))).secret
    wanted.name = ''
  },
  { inline: true },
)
const remove = useAction(
  async (id: number) => {
    await ask(api.DELETE('/api/tokens/{id}/', { params: { path: { id } } }))
    fresh.value = ''
    return true
  },
  { done: () => t('settings.tokenGone') },
)
</script>

<template>
  <div class="view">
    <PageHead :title="$t('settings.title')" />
    <div class="boxes">
      <section class="sheet stack" aria-labelledby="look">
        <h2 id="look">{{ $t('settings.look') }}</h2>
        <LanguageSwitch />
        <div class="row" role="group" :aria-label="$t('theme.label')">
          <button
            v-for="one in themes"
            :key="one"
            type="button"
            class="btn btn-small"
            :class="{ 'btn-main': theme === one }"
            :aria-pressed="theme === one"
            @click="chooseTheme(one)"
          >
            {{ $t(`theme.${one}`) }}
          </button>
        </div>
      </section>

      <form class="sheet stack" aria-labelledby="password" @submit.prevent="password.run()">
        <h2 id="password">{{ $t('settings.password') }}</h2>
        <p class="muted">{{ $t('settings.passwordLead') }}</p>
        <FormError :error="password.error.value" />
        <Field v-slot="{ field }" :label="$t('settings.oldPassword')" :error="fieldError(password.error.value, 'old_password')">
          <input v-bind="field" v-model="secret.old_password" class="input" type="password" autocomplete="current-password" required />
        </Field>
        <Field
          v-slot="{ field }"
          :label="$t('settings.newPassword')"
          :hint="$t('join.hint')"
          :error="fieldError(password.error.value, 'password')"
        >
          <input v-bind="field" v-model="secret.password" class="input" type="password" autocomplete="new-password" minlength="10" required />
        </Field>
        <div>
          <button class="btn btn-main" :aria-disabled="password.busy.value">{{ $t('settings.changePassword') }}</button>
        </div>
      </form>

      <section class="sheet stack" aria-labelledby="tokens">
        <h2 id="tokens">{{ $t('settings.tokens') }}</h2>
        <p class="muted">{{ $t('settings.tokensLead') }}</p>
        <p v-if="tokens.data.value && !tokens.data.value.length">{{ $t('settings.tokenNone') }}</p>
        <ul class="rows">
          <li v-for="token in tokens.data.value" :key="token.id" class="row spread">
            <span>
              <strong>{{ token.name }}</strong> <span class="mono">{{ token.hint }}…</span>
              <span class="small muted sub">
                {{ $t(token.can_write ? 'settings.tokenWrites' : 'settings.tokenRead') }},
                {{ $t('settings.tokenUntil', { date: format.moment(token.expires_at) }) }}
              </span>
            </span>
            <button type="button" class="btn btn-small" :aria-label="`${$t('app.remove')} ${token.name}`" @click="remove.run(token.id)">
              {{ $t('app.remove') }}
            </button>
          </li>
        </ul>
        <div role="status">
          <div v-if="fresh" class="note warn stack-tight">
            <p>{{ $t('settings.tokenOnce') }}</p>
            <code class="mono secret">{{ fresh }}</code>
          </div>
        </div>
        <form class="stack" @submit.prevent="create.run()">
          <FormError :error="create.error.value" />
          <Field v-slot="{ field }" :label="$t('settings.tokenName')" :error="fieldError(create.error.value, 'name')">
            <input v-bind="field" v-model.trim="wanted.name" class="input" maxlength="60" required />
          </Field>
          <Field v-slot="{ field }" :label="$t('settings.tokenDays')" :error="fieldError(create.error.value, 'days')">
            <input v-bind="field" v-model.number="wanted.days" class="input" type="number" min="1" max="365" required />
          </Field>
          <label v-if="!session.isAuditor" class="check">
            <input v-model="wanted.can_write" type="checkbox" />{{ $t('settings.tokenWrite') }}
          </label>
          <div>
            <button class="btn" :aria-disabled="create.busy.value">{{ $t('settings.tokenCreate') }}</button>
          </div>
        </form>
      </section>

      <template v-if="session.readsAll">
        <DeadlineSettings />
        <OfficeCalendar />
      </template>
    </div>
  </div>
</template>

<style scoped>
.boxes {
  columns: 24rem 2;
  column-gap: var(--s4);
}
.boxes > * {
  break-inside: avoid;
  margin-bottom: var(--s4);
}
.sub {
  display: block;
}
.secret {
  overflow-wrap: anywhere;
  user-select: all;
}
</style>

import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { api, ask, type Schemas } from '@/api/client'
import { setLanguage, type Lang } from '@/i18n'

export const useSession = defineStore('session', () => {
  const me = ref<Schemas['Me'] | null>(null)
  const loaded = ref(false)

  const isIt = computed(() => me.value?.role === 'technician' || me.value?.role === 'manager')
  const isManager = computed(() => me.value?.role === 'manager')
  const isAuditor = computed(() => me.value?.role === 'auditor')
  /** May see the equipment and the tickets of everybody. */
  const readsAll = computed(() => isIt.value || isAuditor.value)

  function take(session: Schemas['Session']) {
    me.value = session.person
    loaded.value = true
    if (session.person) setLanguage(session.person.language)
  }

  async function load() {
    if (!loaded.value) take(await ask(api.GET('/api/session/')))
  }

  async function login(email: string, password: string) {
    take(await ask(api.POST('/api/session/login/', { body: { email, password } })))
  }

  async function logout() {
    await ask(api.POST('/api/session/logout/'))
    forget()
  }

  /** After the server ended the session. The next `load` also brings a fresh CSRF cookie. */
  function forget() {
    me.value = null
    loaded.value = false
  }

  async function choose(language: Lang) {
    setLanguage(language)
    if (me.value) take(await ask(api.PATCH('/api/session/', { body: { language } })))
  }

  return { me, loaded, isIt, isManager, isAuditor, readsAll, take, load, login, logout, forget, choose }
})

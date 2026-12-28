<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useQueryClient } from '@tanstack/vue-query'

import { useAction } from '@/lib/action'
import { useSession } from '@/session'
import Icon, { type IconName } from '@/ui/Icon.vue'
import Modal from '@/ui/Modal.vue'
import Toasts from '@/ui/Toasts.vue'

const session = useSession()
const route = useRoute()
const router = useRouter()
const queries = useQueryClient()
const menuOpen = ref(false)

type Link = { to: string; key: IconName; label?: 'myTickets' }
const links = computed<Link[]>(() => {
  if (!session.readsAll) {
    return [
      { to: '/kit', key: 'kit' },
      { to: '/tickets', key: 'tickets', label: 'myTickets' },
      { to: '/scan', key: 'scan' },
      { to: '/settings', key: 'settings' },
    ]
  }
  return [
    { to: '/', key: 'desk' },
    { to: '/tickets', key: 'tickets' },
    { to: '/scan', key: 'scan' },
    { to: '/equipment', key: 'equipment' },
    { to: '/handovers', key: 'handovers' },
    { to: '/people', key: 'people' },
    { to: '/leaving', key: 'leaving' },
    { to: '/stocktakes', key: 'stocktakes' },
    { to: '/reports', key: 'reports' },
    ...(session.isAuditor ? [] : [{ to: '/kit', key: 'kit' } as const]),
    { to: '/settings', key: 'settings' },
  ]
})
const tabs = computed(() => (links.value.length > 5 ? links.value.slice(0, 4) : links.value))

function isHere(to: string) {
  return to === '/' ? route.path === '/' : route.path === to || route.path.startsWith(`${to}/`)
}

// What one person has seen must not flash up for the next one on the same computer.
watch(
  () => session.me?.id,
  () => queries.clear(),
)
watch(
  () => route.fullPath,
  () => (menuOpen.value = false),
)

const signOut = useAction(async () => {
  await session.logout()
  menuOpen.value = false
  await router.push('/login')
})
</script>

<template>
  <a class="btn btn-main skip visually-hidden" href="#content">{{ $t('app.skip') }}</a>
  <template v-if="session.me && route.meta.for !== 'guest'">
    <div class="frame">
      <header class="rail">
        <RouterLink to="/" class="brand">
          <img src="/icon.svg" alt="" width="34" height="34" />
          <span>Kitroom</span>
        </RouterLink>
        <nav :aria-label="$t('app.main')">
          <ul class="links">
            <li v-for="link in links" :key="link.to">
              <RouterLink :to="link.to" :aria-current="isHere(link.to) ? 'page' : undefined">
                <Icon :name="link.key" />{{ $t(`nav.${link.label ?? link.key}`) }}
              </RouterLink>
            </li>
          </ul>
        </nav>
        <div class="who">
          <p class="name">{{ session.me.full_name }}</p>
          <p class="small">{{ $t(`role.${session.me.role}`) }} · {{ session.me.site.name }}</p>
          <button type="button" class="btn btn-small out" @click="signOut.run()">
            {{ $t('app.signOut') }}
          </button>
        </div>
      </header>

      <main id="content" class="page" tabindex="-1">
        <RouterView :key="route.path" />
      </main>

      <nav class="tabbar" :aria-label="$t('app.main')">
        <RouterLink
          v-for="link in tabs"
          :key="link.to"
          :to="link.to"
          :aria-current="isHere(link.to) ? 'page' : undefined"
        >
          <Icon :name="link.key" /><span>{{ $t(`nav.${link.label ?? link.key}`) }}</span>
        </RouterLink>
        <button type="button" aria-haspopup="dialog" @click="menuOpen = true">
          <Icon name="more" /><span>{{ $t('app.more') }}</span>
        </button>
      </nav>
    </div>

    <Modal v-if="menuOpen" :title="$t('app.menu')" @close="menuOpen = false">
      <p class="muted small">
        {{ $t('app.signedInAs') }} <strong>{{ session.me.full_name }}</strong>
      </p>
      <ul class="menu">
        <li v-for="link in links" :key="link.to">
          <RouterLink :to="link.to" @click="menuOpen = false">
            <Icon :name="link.key" />{{ $t(`nav.${link.label ?? link.key}`) }}
          </RouterLink>
        </li>
      </ul>
      <button type="button" class="btn" @click="signOut.run()">{{ $t('app.signOut') }}</button>
    </Modal>
  </template>
  <!-- Between signing out and the sign-in page there is a moment with neither: show nothing then. -->
  <main v-else id="content" class="guest" tabindex="-1">
    <RouterView v-if="route.meta.for === 'guest'" />
  </main>
  <Toasts />
</template>

<style scoped>
.skip:focus {
  position: fixed;
  z-index: 30;
  top: var(--s2);
  left: var(--s2);
}
main:focus-visible {
  outline: 0;
}
.page {
  display: grid;
  align-content: start;
  grid-template-columns: minmax(0, 1fr);
  padding: var(--s5) var(--s4) calc(6.5rem + env(safe-area-inset-bottom));
  max-width: 84rem;
}
.rail {
  display: none;
}
.tabbar {
  position: fixed;
  z-index: 10;
  inset-inline: 0;
  bottom: 0;
  display: flex;
  padding-bottom: env(safe-area-inset-bottom);
  color: var(--cage-ink);
  background: var(--cage);
  border-top: 3px solid var(--tape);
}
.tabbar > * {
  flex: 1 1 0;
  min-width: 0;
  display: grid;
  justify-items: center;
  align-content: center;
  gap: 0.15rem;
  min-height: 3.75rem;
  padding: var(--s1);
  border: 0;
  background: none;
  color: inherit;
  text-decoration: none;
  font-size: 0.75rem;
  cursor: pointer;
}
.tabbar span {
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.tabbar [aria-current],
.links [aria-current] {
  color: var(--tape-ink);
  background: var(--tape);
}
.tabbar :focus-visible,
.rail :focus-visible {
  outline-color: var(--tape);
  outline-offset: -3px;
}
.tabbar [aria-current]:focus-visible,
.links [aria-current]:focus-visible {
  outline-color: var(--tape-ink);
}
.menu a {
  display: flex;
  align-items: center;
  gap: var(--s3);
  min-height: 2.9rem;
  color: var(--ink);
  font-weight: 600;
  text-decoration: none;
  border-bottom: 1px solid var(--line);
}
@media (min-width: 62rem) {
  .frame {
    display: grid;
    grid-template-columns: var(--rail) minmax(0, 1fr);
  }
  .page {
    padding: var(--s6) var(--s6) var(--s7);
  }
  .tabbar {
    display: none;
  }
  .rail {
    position: sticky;
    top: 0;
    height: 100dvh;
    overflow-y: auto;
    display: grid;
    grid-template-rows: auto 1fr auto;
    gap: var(--s4);
    color: var(--cage-ink);
    background-color: var(--cage);
    /* The steel mesh of the cage */
    background-image:
      repeating-linear-gradient(45deg, rgb(255 255 255 / 0.045) 0 1px, transparent 1px 14px),
      repeating-linear-gradient(-45deg, rgb(255 255 255 / 0.045) 0 1px, transparent 1px 14px);
    border-right: 5px solid var(--tape);
  }
  .brand {
    display: flex;
    align-items: center;
    gap: var(--s2);
    padding: var(--s4) var(--s4) 0;
    color: inherit;
    text-decoration: none;
    font-family: var(--head);
    font-size: 2.1rem;
    font-weight: 800;
    line-height: 1;
  }
  .brand img {
    border-radius: 4px;
    background: var(--cage-2);
  }
  .links a {
    display: flex;
    align-items: center;
    gap: var(--s3);
    min-height: 2.6rem;
    padding: 0.35rem var(--s4);
    color: inherit;
    text-decoration: none;
    font-weight: 500;
  }
  .links a:not([aria-current]):hover {
    background: var(--cage-2);
  }
  .who {
    padding: var(--s4);
    background: var(--cage-2);
    overflow-wrap: anywhere;
  }
  .who .name {
    font-weight: 600;
  }
  .out {
    margin-top: var(--s3);
    color: inherit;
    background: transparent;
    border-color: var(--cage-ink-2);
  }
  .out:hover {
    background: var(--cage);
  }
}
</style>

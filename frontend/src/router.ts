import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

import { whenSignedOut } from '@/api/client'
import { watchArrival } from '@/lib/arrival'
import { useSession } from '@/session'

/** Who a page is made for. The server checks every request again; this only keeps people from
 * landing on pages that would show nothing but refusals. */
type Audience = 'guest' | 'everyone' | 'staff' | 'it' | 'workers'

declare module 'vue-router' {
  interface RouteMeta {
    for: Audience
  }
}

export const routes: RouteRecordRaw[] = [
  { path: '/login', name: 'login', meta: { for: 'guest' }, component: () => import('@/views/Login.vue') },
  { path: '/join', name: 'join', meta: { for: 'guest' }, component: () => import('@/views/Join.vue') },
  { path: '/', name: 'home', meta: { for: 'everyone' }, component: () => import('@/views/Home.vue') },
  { path: '/kit', name: 'kit', meta: { for: 'everyone' }, component: () => import('@/views/MyKit.vue') },
  { path: '/scan', name: 'scan', meta: { for: 'everyone' }, component: () => import('@/views/Scan.vue') },
  { path: '/a/:tag', name: 'label', meta: { for: 'everyone' }, component: () => import('@/views/LabelLanding.vue') },
  { path: '/tickets', name: 'tickets', meta: { for: 'everyone' }, component: () => import('@/views/Tickets.vue') },
  { path: '/tickets/new', name: 'ticket-new', meta: { for: 'workers' }, component: () => import('@/views/TicketNew.vue') },
  { path: '/tickets/:id(\\d+)', name: 'ticket', meta: { for: 'everyone' }, component: () => import('@/views/Ticket.vue') },
  { path: '/settings', name: 'settings', meta: { for: 'everyone' }, component: () => import('@/views/Settings.vue') },
  { path: '/equipment', name: 'equipment', meta: { for: 'staff' }, component: () => import('@/views/Equipment.vue') },
  { path: '/equipment/new', name: 'asset-new', meta: { for: 'it' }, component: () => import('@/views/AssetForm.vue') },
  { path: '/equipment/import', name: 'import', meta: { for: 'it' }, component: () => import('@/views/Import.vue') },
  { path: '/equipment/labels', name: 'labels', meta: { for: 'staff' }, component: () => import('@/views/Labels.vue') },
  { path: '/equipment/:id(\\d+)', name: 'asset', meta: { for: 'staff' }, component: () => import('@/views/Asset.vue') },
  { path: '/equipment/:id(\\d+)/edit', name: 'asset-edit', meta: { for: 'it' }, component: () => import('@/views/AssetForm.vue') },
  { path: '/handovers', name: 'handovers', meta: { for: 'staff' }, component: () => import('@/views/Handovers.vue') },
  { path: '/handovers/new', name: 'handover-new', meta: { for: 'it' }, component: () => import('@/views/HandoverNew.vue') },
  { path: '/people', name: 'people', meta: { for: 'staff' }, component: () => import('@/views/People.vue') },
  { path: '/people/:id(\\d+)', name: 'person', meta: { for: 'staff' }, component: () => import('@/views/Person.vue') },
  { path: '/leaving', name: 'leaving', meta: { for: 'staff' }, component: () => import('@/views/Leaving.vue') },
  { path: '/leaving/:id(\\d+)', name: 'leaver', meta: { for: 'staff' }, component: () => import('@/views/Leaver.vue') },
  { path: '/stocktakes', name: 'stocktakes', meta: { for: 'staff' }, component: () => import('@/views/Stocktakes.vue') },
  { path: '/stocktakes/:id(\\d+)', name: 'stocktake', meta: { for: 'staff' }, component: () => import('@/views/Stocktake.vue') },
  { path: '/stocktakes/:id(\\d+)/act', name: 'stocktake-act', meta: { for: 'staff' }, component: () => import('@/views/StocktakeAct.vue') },
  { path: '/reports', name: 'reports', meta: { for: 'staff' }, component: () => import('@/views/Reports.vue') },
  { path: '/:rest(.*)*', name: 'nothing', meta: { for: 'everyone' }, component: () => import('@/views/NotFound.vue') },
]

/** Only an address inside this site. "//other.example" would lead somewhere else. */
export function safeNext(value: unknown): string {
  return typeof value === 'string' && /^\/(?![/\\])/.test(value) ? value : '/'
}

export function createAppRouter(history = createWebHistory()) {
  const router = createRouter({
    history,
    routes,
    scrollBehavior: (to, from, saved) => saved ?? (to.path === from.path ? undefined : { top: 0 }),
  })

  router.beforeEach(async (to) => {
    if (to.name === 'join') return true
    const session = useSession()
    try {
      await session.load()
    } catch {
      if (to.name !== 'login') return { name: 'login', query: { next: to.fullPath } }
    }
    if (!session.me) {
      return to.name === 'login' || { name: 'login', query: { next: to.fullPath } }
    }
    if (to.name === 'login') return safeNext(to.query.next)
    const allowed: Record<Audience, boolean> = {
      guest: true,
      everyone: true,
      staff: session.readsAll,
      it: session.isIt,
      workers: !session.isAuditor,
    }
    return allowed[to.meta.for] || { name: 'nothing', params: { rest: to.path.slice(1).split('/') } }
  })

  watchArrival(router)
  whenSignedOut(() => {
    const now = router.currentRoute.value
    useSession().forget()
    if (now.name !== 'login' && now.name !== 'join') {
      void router.push({ name: 'login', query: { next: now.fullPath } })
    }
  })
  return router
}

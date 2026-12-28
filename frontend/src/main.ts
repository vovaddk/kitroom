import '@fontsource-variable/golos-text'
import '@fontsource-variable/martian-mono'
import '@fontsource/sofia-sans-extra-condensed/600.css'
import '@fontsource/sofia-sans-extra-condensed/800.css'
import './styles/tokens.css'
import './styles/base.css'
import './styles/parts.css'
import './styles/print.css'

import { QueryCache, VueQueryPlugin } from '@tanstack/vue-query'
import { createPinia } from 'pinia'
import { createApp } from 'vue'

import { ApiError } from '@/api/client'
import App from '@/App.vue'
import { firstLanguage, i18n, setLanguage } from '@/i18n'
import { explain } from '@/i18n/explain'
import { rememberTheme } from '@/lib/theme'
import { createAppRouter } from '@/router'
import { useToasts } from '@/toasts'

rememberTheme()
setLanguage(firstLanguage())
const app = createApp(App)
app.use(createPinia())
app.use(i18n)
app.use(VueQueryPlugin, {
  queryClientConfig: {
    queryCache: new QueryCache({
      // The main content of a page shows its own error. A part of it (`meta.part`) would only stay
      // empty, as if there were nothing.
      onError(error, query) {
        if (query.meta?.part && error instanceof ApiError && error.status !== 401) {
          useToasts().show(explain(error), true)
        }
      },
    }),
    defaultOptions: {
      queries: {
        staleTime: 10_000,
        // A refusal stays a refusal. Only a lost connection is worth another try.
        retry: (count, error) => count < 2 && error instanceof ApiError && error.status === 0,
      },
    },
  },
})
app.use(createAppRouter())
app.mount('#app')

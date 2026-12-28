<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import { api, ApiError, ask, type Schemas } from '@/api/client'
import { explain, fieldError } from '@/i18n/explain'
import { useAction } from '@/lib/action'
import { tagFrom } from '@/lib/tag'
import Field from '@/ui/Field.vue'
import FormError from '@/ui/FormError.vue'
import PageHead from '@/ui/PageHead.vue'
import PersonPicker from '@/ui/PersonPicker.vue'
import Scanner from '@/ui/Scanner.vue'
import TagLabel from '@/ui/TagLabel.vue'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const person = ref<Schemas['Person'] | null>(null)
const items = ref<Schemas['Asset'][]>([])
const code = ref('')
const note = ref('')
const itemError = ref('')
const personError = ref('')
const ticket = Number(route.query.ticket) || null

/** Adds a thing, or says why not. */
function put(asset: Schemas['Asset']): string {
  if (items.value.some((one) => one.id === asset.id)) return t('handover.already', { tag: asset.tag })
  if (asset.state !== 'in_stock') {
    return t('handover.notFree', { tag: asset.tag, state: t(`state.${asset.state}`) })
  }
  items.value.push(asset)
  return ''
}
async function add(text: string) {
  const tag = tagFrom(text)
  if (!tag) return
  try {
    itemError.value = put(await ask(api.GET('/api/assets/by-tag/{tag}/', { params: { path: { tag } } })))
    code.value = ''
  } catch (problem) {
    if (!(problem instanceof ApiError)) throw problem
    itemError.value = problem.status === 404 ? t('handover.notFound', { tag }) : explain(problem)
  }
}

onMounted(async () => {
  // Things and a person chosen on another page.
  const ids = String(route.query.ids ?? '').split(',').map(Number).filter(Boolean)
  const refused: string[] = []
  for (const id of ids.slice(0, 50)) {
    try {
      refused.push(put(await ask(api.GET('/api/assets/{id}/', { params: { path: { id } } }))))
    } catch (problem) {
      if (problem instanceof ApiError) refused.push(explain(problem))
    }
  }
  itemError.value = refused.filter(Boolean).join(' ')
  const holder = Number(route.query.person)
  if (holder) {
    person.value = await ask(api.GET('/api/people/{id}/', { params: { path: { id: holder } } })).catch(() => null)
  }
})

const { run, busy, error } = useAction(
  (holder: number) =>
    ask(
      api.POST('/api/assignments/', {
        body: { holder, assets: items.value.map((one) => one.id), note: note.value, ticket },
      }),
    ),
  {
    inline: true,
    done: () => t('handover.sent', { name: person.value?.full_name ?? '' }),
  },
)
async function send() {
  personError.value = person.value ? '' : t('handover.pickPerson')
  itemError.value = items.value.length ? '' : t('handover.pickItems')
  if (!person.value || !items.value.length) return
  if (await run(person.value.id)) {
    await router.push(ticket ? `/tickets/${ticket}` : `/people/${person.value.id}`)
  }
}
</script>

<template>
  <div class="view">
    <PageHead :title="$t('handover.newTitle')" :lead="ticket ? $t('handover.forTicket', { id: `#${ticket}` }) : undefined" />
    <form class="columns" novalidate @submit.prevent="send">
      <div class="sheet stack">
        <FormError :error="error" />
        <Field
          v-slot="{ field }"
          :label="$t('handover.who')"
          :hint="$t('handover.whoHint')"
          :error="personError || fieldError(error, 'holder') || fieldError(error, 'ticket')"
        >
          <PersonPicker v-model="person" :field="field" />
        </Field>
        <p v-if="person?.leaving_on" class="note warn">{{ $t('handover.leaving') }}</p>
        <Field
          v-slot="{ field }"
          :label="$t('handover.what')"
          :hint="$t('handover.whatHint')"
          :error="itemError || fieldError(error, 'assets')"
        >
          <span class="adder">
            <input
              v-bind="field"
              v-model="code"
              class="input mono"
              autocomplete="off"
              autocapitalize="characters"
              @keydown.enter.prevent="add(code)"
            />
            <button type="button" class="btn" @click="add(code)">{{ $t('handover.addItem') }}</button>
          </span>
        </Field>
        <Scanner @code="add" />
        <Field v-slot="{ field }" :label="$t('act.note')" optional>
          <textarea v-bind="field" v-model="note" class="input" maxlength="500" />
        </Field>
      </div>
      <section class="sheet stack" aria-labelledby="list">
        <h2 id="list">{{ $t('handover.what') }}</h2>
        <p v-if="!items.length" class="muted">{{ $t('handover.empty') }}</p>
        <div role="status">
        <ul class="rows">
          <li v-for="(asset, index) in items" :key="asset.id" class="row spread">
            <span class="stack-tight">
              <strong>{{ asset.model_name }}</strong>
              <span><TagLabel :tag="asset.tag" /></span>
            </span>
            <button
              type="button"
              class="btn btn-small"
              :aria-label="`${$t('app.remove')} ${asset.tag}`"
              @click="items.splice(index, 1)"
            >
              {{ $t('app.remove') }}
            </button>
          </li>
        </ul>
        </div>
        <button class="btn btn-main" :aria-disabled="busy">{{ $t('handover.submit') }}</button>
      </section>
    </form>
  </div>
</template>

<style scoped>
.adder {
  display: flex;
  gap: var(--s2);
}
</style>

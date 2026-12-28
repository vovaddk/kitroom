<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import { api, ApiError, asForm, ask, type Schemas } from '@/api/client'
import { explain, fieldError } from '@/i18n/explain'
import { useAction } from '@/lib/action'
import { useCategories } from '@/lib/lists'
import { useSession } from '@/session'
import { useToasts } from '@/toasts'
import Field from '@/ui/Field.vue'
import FileInput from '@/ui/FileInput.vue'
import FormError from '@/ui/FormError.vue'
import PageHead from '@/ui/PageHead.vue'
import PersonPicker from '@/ui/PersonPicker.vue'

const { t } = useI18n()
const session = useSession()
const toasts = useToasts()
const route = useRoute()
const router = useRouter()
const form = reactive({
  kind: 'problem' as Schemas['TicketKind'],
  title: '',
  description: '',
  priority: 'normal' as Schemas['Priority'],
  asset: (Number(route.query.asset) || '') as number | '',
  category: '' as number | '',
})
const files = ref<File[]>([])
const forOther = ref<Schemas['Person'] | null>(null)
// The list of things changes with the person, so a chosen thing would belong to somebody else.
watch(forOther, () => (form.asset = ''))
const priorities = computed<Schemas['Priority'][]>(() =>
  session.isIt ? ['low', 'normal', 'high', 'urgent'] : ['low', 'normal', 'high'],
)
const categories = useCategories()

// The things of the person the request is for.
const things = useQuery({
  queryKey: computed(() => ['kit', 'of', forOther.value?.id ?? 'me']),
  queryFn: () => {
    const query = { status: ['active' as const, 'returning' as const], page_size: 100 }
    return forOther.value
      ? ask(api.GET('/api/assignments/', { params: { query: { ...query, holder: forOther.value.id } } }))
      : ask(api.GET('/api/my/kit/', { params: { query } }))
  },
})

const { run, busy, error } = useAction(
  async () => {
    const ticket = await ask(
      api.POST('/api/tickets/', {
        body: {
          kind: form.kind,
          title: form.title,
          description: form.description,
          priority: form.priority,
          asset: form.kind === 'problem' ? Number(form.asset) || null : null,
          category: form.kind === 'request' ? Number(form.category) || null : null,
          requester: forOther.value?.id,
        },
      }),
    )
    if (files.value.length) {
      // The request is safe already. A refused file must not make the person write it again.
      try {
        const list = files.value
        await ask(
          api.POST('/api/tickets/{id}/files/', {
            params: { path: { id: ticket.id } },
            body: { files: [] },
            bodySerializer: () => asForm({ files: list }),
          }),
        )
      } catch (problem) {
        if (!(problem instanceof ApiError)) throw problem
        toasts.show(t('ticket.fileProblem', { why: explain(problem) }), true)
      }
    }
    return ticket
  },
  { inline: true, done: (ticket) => t('ticket.sent', { id: `#${ticket.id}` }) },
)
async function send() {
  const ticket = await run()
  if (ticket) await router.push(`/tickets/${ticket.id}`)
}
</script>

<template>
  <div class="view narrow">
    <PageHead :title="$t('ticket.new')" :lead="$t('ticket.newLead')" />
    <form class="sheet stack" @submit.prevent="send">
      <FormError :error="error" />
      <fieldset class="stack-tight">
        <legend class="legend">{{ $t('ticket.kind') }}</legend>
        <label v-for="kind in ['problem', 'request'] as const" :key="kind" class="check">
          <input v-model="form.kind" type="radio" name="kind" :value="kind" />{{ $t(`ticket.${kind}`) }}
        </label>
      </fieldset>
      <Field
        v-if="session.isIt"
        v-slot="{ field }"
        :label="$t('ticket.for')"
        :hint="$t('ticket.forMe')"
        :error="fieldError(error, 'requester')"
        optional
      >
        <PersonPicker v-model="forOther" :field="field" />
      </Field>
      <Field v-if="form.kind === 'problem'" v-slot="{ field }" :label="$t('ticket.about')" :error="fieldError(error, 'asset')">
        <select v-bind="field" v-model="form.asset" class="input">
          <option value="">{{ $t('ticket.aboutNone') }}</option>
          <option v-for="paper in things.data.value?.results" :key="paper.id" :value="paper.asset.id">
            {{ paper.asset.model_name }} ({{ paper.asset.tag }})
          </option>
        </select>
      </Field>
      <Field v-else v-slot="{ field }" :label="$t('ticket.category')" :error="fieldError(error, 'category')" optional>
        <select v-bind="field" v-model="form.category" class="input">
          <option value="">{{ $t('equipment.choose') }}</option>
          <option v-for="one in categories.data.value" :key="one.id" :value="one.id">{{ one.name }}</option>
        </select>
      </Field>
      <Field v-slot="{ field }" :label="$t('ticket.subject')" :error="fieldError(error, 'title')">
        <input v-bind="field" v-model="form.title" class="input" maxlength="160" required />
      </Field>
      <Field
        v-slot="{ field }"
        :label="$t('ticket.text')"
        :hint="$t('ticket.textHint')"
        :error="fieldError(error, 'description')"
      >
        <textarea v-bind="field" v-model="form.description" class="input" maxlength="5000" required />
      </Field>
      <Field v-slot="{ field }" :label="$t('ticket.priority')" :error="fieldError(error, 'priority')">
        <select v-bind="field" v-model="form.priority" class="input">
          <option v-for="one in priorities" :key="one" :value="one">{{ $t(`priority.${one}`) }}</option>
        </select>
      </Field>
      <Field v-slot="{ field }" :label="$t('ticket.files')" :hint="$t('ticket.filesHint')" optional>
        <FileInput v-model="files" :field="field" multiple accept=".png,.jpg,.jpeg,.webp,.pdf,.txt,.log" />
      </Field>
      <div>
        <button class="btn btn-main" :aria-disabled="busy">{{ $t('ticket.send') }}</button>
      </div>
    </form>
  </div>
</template>

<style scoped>
.narrow {
  max-width: 44rem;
}
</style>

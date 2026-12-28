<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, asForm, ask, type Schemas } from '@/api/client'
import { fieldError } from '@/i18n/explain'
import { useAction } from '@/lib/action'
import Field from '@/ui/Field.vue'
import FileInput from '@/ui/FileInput.vue'
import FormError from '@/ui/FormError.vue'
import PageHead from '@/ui/PageHead.vue'
import TableBox from '@/ui/TableBox.vue'

type Row = Schemas['ImportRow']
const { t, te } = useI18n()
const files = ref<File[]>([])
const batch = ref<Schemas['Import'] | null>(null)
const skip = ref(false)

const check = useAction(
  async (file: File) => {
    batch.value = await ask(
      api.POST('/api/imports/', {
        body: { file: '' },
        bodySerializer: () => asForm({ file }),
      }),
    )
  },
  { inline: true },
)
const apply = useAction(
  async (id: number) => {
    batch.value = await ask(
      api.POST('/api/imports/{id}/apply/', {
        params: { path: { id } },
        body: { skip_invalid: skip.value },
      }),
    )
  },
  { inline: true },
)
const bad = computed(() => batch.value?.rows.filter((row) => row.errors.length) ?? [])
const good = computed(() => batch.value?.rows.filter((row) => !row.errors.length).slice(0, 5) ?? [])
const blocked = computed(() => !batch.value?.good_count || (bad.value.length > 0 && !skip.value))

// Somebody registered the same numbers after the check: the rows here do not show it.
const nowBad = computed(() => apply.error.value?.code === 'has_bad_rows')

const cell = (row: Row, column: string) => String((row.values as Record<string, unknown>)[column] ?? '')
function problem(row: Row): string[] {
  return row.errors.map((error) => {
    const why = t(`import.error.${error.code}`, { limit: error.limit, line: error.other_line, expected: error.expected })
    const key = `import.column.${error.column}`
    if (!error.column || !te(key, 'en')) return why
    const value = cell(row, error.column)
    return `${t(key)}${value ? ` “${value.slice(0, 60)}”` : ''}: ${why}`
  })
}
function again() {
  batch.value = null
  files.value = []
  skip.value = false
}
</script>

<template>
  <div class="view">
    <PageHead :title="$t('import.title')" :lead="$t('import.lead')">
      <a href="/api/imports/template.csv/" class="btn" download>{{ $t('import.template') }}</a>
    </PageHead>

    <form v-if="!batch" class="sheet stack" @submit.prevent="files[0] && check.run(files[0])">
      <FormError :error="check.error.value" />
      <Field v-slot="{ field }" :label="$t('import.file')" :hint="$t('import.fileHint')" :error="fieldError(check.error.value, 'file')">
        <FileInput v-model="files" :field="{ ...field, required: true }" accept=".csv,.txt,.tsv" />
      </Field>
      <div>
        <button class="btn btn-main" :aria-disabled="check.busy.value">{{ $t('import.check') }}</button>
      </div>
    </form>

    <template v-else-if="batch.status === 'applied'">
      <p class="note good" role="status">{{ $t('import.applied', batch.created_count) }}</p>
      <div class="row">
        <RouterLink to="/equipment" class="btn btn-main">{{ $t('import.toList') }}</RouterLink>
        <button type="button" class="btn" @click="again">{{ $t('import.other') }}</button>
      </div>
    </template>

    <template v-else>
      <div class="sheet stack">
        <p class="row" role="status">
          <strong class="mono">{{ batch.filename }}</strong>
          <span class="badge good">{{ $t('import.good', batch.good_count) }}</span>
          <span class="badge" :class="{ bad: batch.bad_count }">{{ $t('import.bad', batch.bad_count) }}</span>
        </p>
        <FormError :error="apply.error.value" />
        <label v-if="(bad.length || nowBad) && batch.good_count" class="check">
          <input v-model="skip" type="checkbox" />{{ $t('import.skip') }}
        </label>
        <div class="row">
          <button
            type="button"
            class="btn btn-main"
            :disabled="blocked"
            :aria-disabled="apply.busy.value"
            @click="apply.run(batch.id)"
          >
            {{ $t('import.apply', batch.good_count) }}
          </button>
          <button type="button" class="btn" @click="again">{{ $t('import.other') }}</button>
        </div>
      </div>
      <section v-if="bad.length" class="stack" aria-labelledby="bad">
        <h2 id="bad">{{ $t('import.onlyBad') }}</h2>
        <TableBox :caption="$t('import.onlyBad')" :heads="[$t('import.line'), $t('asset.tag'), $t('import.problem')]">
          <tr v-for="row in bad.slice(0, 200)" :key="row.line">
            <th scope="row">{{ $t('import.line') }} {{ row.line }}</th>
            <td class="mono" :data-label="$t('asset.tag')">{{ cell(row, 'tag') || '—' }}</td>
            <td :data-label="$t('import.problem')">
              <ul>
                <li v-for="text in problem(row)" :key="text">{{ text }}</li>
              </ul>
            </td>
          </tr>
        </TableBox>
      </section>
      <section v-if="good.length" class="stack" aria-labelledby="good">
        <h2 id="good">{{ $t('import.sample') }}</h2>
        <TableBox
          :caption="$t('import.sample')"
          :heads="[$t('import.line'), $t('asset.tag'), $t('asset.model'), $t('asset.place')]"
        >
          <tr v-for="row in good" :key="row.line">
            <th scope="row">{{ $t('import.line') }} {{ row.line }}</th>
            <td class="mono" :data-label="$t('asset.tag')">{{ cell(row, 'tag') }}</td>
            <td :data-label="$t('asset.model')">{{ cell(row, 'manufacturer') }} {{ cell(row, 'model') }}</td>
            <td :data-label="$t('asset.place')">{{ cell(row, 'location') }}, {{ cell(row, 'site') }}</td>
          </tr>
        </TableBox>
      </section>
    </template>
  </div>
</template>

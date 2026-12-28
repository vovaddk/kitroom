<script setup lang="ts">
import { keepPreviousData, useQuery } from '@tanstack/vue-query'
import { computed, nextTick, ref, useId, useTemplateRef, watch, watchEffect } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, ask, type Schemas } from '@/api/client'

/** A combobox: type, arrows, Enter. The list comes from the server. */
type Person = Schemas['Person']
const props = defineProps<{ field?: Record<string, unknown> }>()
const model = defineModel<Person | null>({ required: true })

const { t } = useI18n()
const listId = useId()
const input = useTemplateRef('input')
const text = ref(model.value?.full_name ?? '')
const asked = ref('')
const open = ref(false)
const active = ref(0)
let timer: ReturnType<typeof setTimeout> | undefined

const found = useQuery({
  queryKey: computed(() => ['people', 'pick', asked.value]),
  queryFn: () =>
    ask(api.GET('/api/people/', { params: { query: { q: asked.value, active: true, page_size: 8 } } })),
  enabled: computed(() => open.value && asked.value.length > 1),
  placeholderData: keepPreviousData,
})
const options = computed(() => (asked.value.length > 1 ? (found.data.value?.results ?? []) : []))

watch(model, (person) => {
  if (person) text.value = person.full_name
})
// A typed name that was not chosen from the list is not a person: the form must not be sent.
watchEffect(
  () => {
    const loose = !!text.value.trim() && !model.value
    input.value?.setCustomValidity(loose ? t('handover.pickPerson') : '')
  },
  { flush: 'post' },
)

function typed() {
  model.value = null
  open.value = true
  active.value = 0
  clearTimeout(timer)
  timer = setTimeout(() => (asked.value = text.value.trim()), 200)
}
function choose(person: Person | undefined) {
  if (!person) return
  model.value = person
  text.value = person.full_name
  open.value = false
}
function step(by: number) {
  open.value = true
  const count = options.value.length
  if (!count) return
  active.value = (active.value + by + count) % count
  void nextTick(() => document.getElementById(`${listId}-${active.value}`)?.scrollIntoView?.({ block: 'nearest' }))
}
function enter(event: KeyboardEvent) {
  if (!open.value || model.value) return
  event.preventDefault()
  // While a new answer is on its way the list still shows the people of the last one.
  const current = asked.value === text.value.trim() && !found.isPlaceholderData.value
  if (current) choose(options.value[active.value])
}
function escape(event: KeyboardEvent) {
  // The first Escape closes the list, the next one the dialog around it.
  if (open.value && options.value.length) event.preventDefault()
  open.value = false
}
</script>

<template>
  <div class="picker">
    <input
      ref="input"
      v-bind="props.field"
      v-model="text"
      class="input"
      type="text"
      role="combobox"
      autocomplete="off"
      aria-autocomplete="list"
      :aria-expanded="open && options.length > 0"
      :aria-controls="listId"
      :aria-activedescendant="open && options.length ? `${listId}-${active}` : undefined"
      @input="typed"
      @keydown.down.prevent="step(1)"
      @keydown.up.prevent="step(-1)"
      @keydown.enter="enter"
      @keydown.esc="escape"
      @blur="open = false"
    />
    <ul v-show="open && options.length" :id="listId" class="options" role="listbox">
      <!-- The keyboard stays in the field above, as the combobox pattern asks. -->
      <!-- eslint-disable-next-line vuejs-accessibility/click-events-have-key-events, vuejs-accessibility/interactive-supports-focus -->
      <li
        v-for="(person, index) in options"
        :id="`${listId}-${index}`"
        :key="person.id"
        role="option"
        :aria-selected="index === active"
        @mousedown.prevent
        @click="choose(person)"
      >
        <strong>{{ person.full_name }}</strong>
        <span class="small">{{ [person.department, person.email].filter(Boolean).join(' · ') }}</span>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.picker {
  position: relative;
}
.options {
  position: absolute;
  z-index: 5;
  inset-inline: 0;
  top: calc(100% + 2px);
  max-height: 20rem;
  overflow: auto;
  background: var(--paper);
  border: 1px solid var(--line-strong);
  border-radius: var(--round);
}
.options li {
  display: grid;
  padding: var(--s2) var(--s3);
  cursor: pointer;
}
.options li[aria-selected='true'],
.options li:hover {
  background: var(--tape);
  color: var(--tape-ink);
}
</style>

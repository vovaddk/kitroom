<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, ApiError, ask } from '@/api/client'
import { explain } from '@/i18n/explain'
import { useAction } from '@/lib/action'
import { useSites } from '@/lib/lists'
import { useSession } from '@/session'
import Field from '@/ui/Field.vue'

/** Working hours of an office. The deadlines of requests are counted with them. */
const { t, locale } = useI18n()
const session = useSession()
const sites = useSites()
const site = ref(session.me?.site.id ?? 0)

const saved = useQuery({
  queryKey: computed(() => ['calendar', site.value]),
  queryFn: () => ask(api.GET('/api/sites/{id}/calendar/', { params: { path: { id: site.value } } })),
})
type Day = { works: boolean; opens: string; closes: string }
const form = reactive({ timezone: '', days: [] as Day[], holidays: [] as { date: string; name: string }[] })
watch(
  saved.data,
  (calendar) => {
    if (!calendar) {
      // Another office: its hours are not here yet, and the old ones must not be saved for it.
      Object.assign(form, { timezone: '', days: [], holidays: [] })
      return
    }
    form.timezone = calendar.timezone
    form.days = Array.from({ length: 7 }, (_, weekday) => {
      const hours = calendar.hours.find((one) => one.weekday === weekday)
      return {
        works: !!hours,
        opens: hours?.opens.slice(0, 5) ?? '09:00',
        closes: hours?.closes.slice(0, 5) ?? '18:00',
      }
    })
    form.holidays = calendar.holidays.map(({ date, name }) => ({ date, name }))
  },
  { immediate: true },
)
// 5 January 2026 was a Monday.
const dayName = (weekday: number) =>
  new Intl.DateTimeFormat(locale.value, { weekday: 'long' }).format(new Date(2026, 0, 5 + weekday))
const zones = Intl.supportedValuesOf('timeZone')

const save = useAction(
  () =>
    ask(
      api.PUT('/api/sites/{id}/calendar/', {
        params: { path: { id: site.value } },
        body: {
          timezone: form.timezone,
          hours: form.days.flatMap((day, weekday) =>
            day.works ? [{ weekday, opens: day.opens, closes: day.closes }] : [],
          ),
          holidays: form.holidays.filter((one) => one.date),
        },
      }),
    ),
  { inline: true, done: () => t('app.saved') },
)
</script>

<template>
  <section class="sheet stack" aria-labelledby="calendar">
    <h2 id="calendar">{{ $t('settings.calendar') }}</h2>
    <p v-if="!session.isManager" class="muted">{{ $t('settings.readOnly') }}</p>
    <Field v-slot="{ field }" :label="$t('asset.office')">
      <select v-bind="field" v-model="site" class="input">
        <option v-for="one in sites.data.value" :key="one.id" :value="one.id">{{ one.name }}</option>
      </select>
    </Field>
    <form class="stack" @submit.prevent="save.run()">
      <div role="alert">
        <p v-if="save.error.value" class="note bad">{{ explain(save.error.value) }}</p>
        <p v-if="saved.error.value instanceof ApiError" class="note bad">{{ explain(saved.error.value) }}</p>
      </div>
      <fieldset class="stack" :disabled="!session.isManager || !saved.data.value">
        <legend class="visually-hidden">{{ $t('settings.calendar') }}</legend>
        <Field v-slot="{ field }" :label="$t('settings.timezone')">
          <select v-bind="field" v-model="form.timezone" class="input">
            <option v-if="!zones.includes(form.timezone)" :value="form.timezone">{{ form.timezone }}</option>
            <option v-for="zone in zones" :key="zone" :value="zone">{{ zone }}</option>
          </select>
        </Field>
        <ul class="rows">
          <li v-for="(day, weekday) in form.days" :key="weekday" class="day">
            <label class="check"><input v-model="day.works" type="checkbox" />{{ dayName(weekday) }}</label>
            <span v-if="day.works" class="row">
              <input v-model="day.opens" type="time" class="input time" :aria-label="`${dayName(weekday)}: ${$t('settings.opens')}`" required />
              <span aria-hidden="true">–</span>
              <input v-model="day.closes" type="time" class="input time" :aria-label="`${dayName(weekday)}: ${$t('settings.closes')}`" required />
            </span>
            <span v-else class="muted">{{ $t('settings.dayOff') }}</span>
          </li>
        </ul>
        <h3>{{ $t('settings.holidays') }}</h3>
        <ul class="rows">
          <li v-for="(holiday, index) in form.holidays" :key="index" class="row">
            <input v-model="holiday.date" type="date" class="input date" :aria-label="$t('settings.holidayDate')" required />
            <input v-model="holiday.name" class="input name" maxlength="80" :aria-label="$t('settings.holidayName')" />
            <button type="button" class="btn btn-small" :aria-label="`${$t('app.remove')}: ${holiday.name || holiday.date}`" @click="form.holidays.splice(index, 1)">
              {{ $t('app.remove') }}
            </button>
          </li>
        </ul>
        <div v-if="session.isManager" class="row">
          <button type="button" class="btn" @click="form.holidays.push({ date: '', name: '' })">
            {{ $t('settings.addHoliday') }}
          </button>
          <button class="btn btn-main" :aria-disabled="save.busy.value">{{ $t('app.save') }}</button>
        </div>
      </fieldset>
    </form>
  </section>
</template>

<style scoped>
.day {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--s2);
}
.check {
  text-transform: capitalize;
}
.time {
  width: 8rem;
}
.date {
  width: 11rem;
}
.name {
  flex: 1 1 10rem;
  width: auto;
}
</style>

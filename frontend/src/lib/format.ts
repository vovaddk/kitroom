import { useI18n } from 'vue-i18n'

/** "2026-05-01" is a day, not a moment, so it must not move with the time zone. */
function dayToDate(day: string): Date {
  return new Date(`${day}T12:00:00`)
}

export function daysUntil(day: string, today = new Date()): number {
  const noon = new Date(today.getFullYear(), today.getMonth(), today.getDate(), 12)
  return Math.round((dayToDate(day).getTime() - noon.getTime()) / 86_400_000)
}

export function isoDay(moment: Date): string {
  const two = (value: number) => String(value).padStart(2, '0')
  return `${moment.getFullYear()}-${two(moment.getMonth() + 1)}-${two(moment.getDate())}`
}

export function useFormat() {
  const { locale } = useI18n()
  const format = (options: Intl.DateTimeFormatOptions, date: Date) =>
    new Intl.DateTimeFormat(locale.value === 'uk' ? 'uk-UA' : 'en-GB', options).format(date)

  return {
    day: (value: string | null) =>
      value ? format({ day: 'numeric', month: 'short', year: 'numeric' }, dayToDate(value)) : '—',
    moment: (value: string | null) =>
      value
        ? format(
            { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' },
            new Date(value),
          )
        : '—',
    /** "in 3 hours", "2 days ago" */
    relative(value: string, from = Date.now()) {
      const minutes = Math.round((new Date(value).getTime() - from) / 60_000)
      const relative = new Intl.RelativeTimeFormat(locale.value, { numeric: 'auto' })
      if (Math.abs(minutes) < 60) return relative.format(minutes, 'minute')
      if (Math.abs(minutes) < 60 * 36) return relative.format(Math.round(minutes / 60), 'hour')
      return relative.format(Math.round(minutes / 1440), 'day')
    },
    number: (value: number) => new Intl.NumberFormat(locale.value).format(value),
    size(bytes: number) {
      const big = bytes >= 1024 * 1024
      return new Intl.NumberFormat(locale.value, {
        style: 'unit',
        unit: big ? 'megabyte' : 'kilobyte',
        maximumFractionDigits: big ? 1 : 0,
      }).format(Math.max(bytes / (big ? 1024 * 1024 : 1024), big ? 0 : 1))
    },
  }
}

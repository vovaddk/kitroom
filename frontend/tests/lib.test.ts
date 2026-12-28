import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { defineComponent, h } from 'vue'

import { setLanguage } from '@/i18n'
import { daysUntil, isoDay, useFormat } from '@/lib/format'
import { bars, tagFrom } from '@/lib/tag'
import { chooseTheme, rememberTheme, theme } from '@/lib/theme'

describe('tagFrom', () => {
  it.each([
    ['https://kit.example/a/NB-0042', 'NB-0042'],
    ['https://kit.example/a/NB-0042/', 'NB-0042'],
    ['http://localhost:8000/a/%D0%9D%D0%91-1?x=1', 'НБ-1'],
    ['  NB-0042\n', 'NB-0042'],
    ['https://kit.example/a/%E0%A4%A', '%E0%A4%A'],
    ['', ''],
  ])('%j gives %j', (text, tag) => expect(tagFrom(text)).toBe(tag))

  it('draws the same bars for the same number', () => {
    expect(bars('NB-1')).toEqual(bars('NB-1'))
    expect(bars('NB-1')).toHaveLength(8)
  })
})

describe('days', () => {
  it('counts calendar days, not periods of 24 hours', () => {
    expect(daysUntil('2026-05-02', new Date(2026, 4, 1, 23, 59))).toBe(1)
    expect(daysUntil('2026-05-01', new Date(2026, 4, 1, 0, 1))).toBe(0)
    expect(daysUntil('2026-04-30', new Date(2026, 4, 1, 12))).toBe(-1)
  })
  it('is right over the change of summer time', () => {
    expect(daysUntil('2026-03-30', new Date(2026, 2, 28, 12))).toBe(2)
    expect(daysUntil('2026-10-26', new Date(2026, 9, 24, 12))).toBe(2)
  })
  it('writes the local day', () => {
    expect(isoDay(new Date(2026, 0, 5, 23, 30))).toBe('2026-01-05')
  })
})

function withFormat(): ReturnType<typeof useFormat> {
  let format: ReturnType<typeof useFormat> | undefined
  mount(
    defineComponent(() => {
      format = useFormat()
      return () => h('i')
    }),
  )
  if (!format) throw new Error('setup did not run')
  return format
}

describe('useFormat', () => {
  it('follows the language', () => {
    const format = withFormat()
    expect(format.day('2026-05-01')).toBe('1 May 2026')
    setLanguage('uk')
    expect(format.day('2026-05-01')).toMatch(/1 трав\. 2026/)
    expect(format.day(null)).toBe('—')
  })
  it('chooses a readable unit', () => {
    const format = withFormat()
    const now = Date.UTC(2026, 0, 10, 12)
    expect(format.relative('2026-01-10T12:20:00Z', now)).toBe('in 20 minutes')
    expect(format.relative('2026-01-10T07:00:00Z', now)).toBe('5 hours ago')
    expect(format.relative('2026-01-13T12:00:00Z', now)).toBe('in 3 days')
    expect(format.size(10)).toBe('1 kB')
    expect(format.size(5.25 * 1024 * 1024)).toBe('5.3 MB')
  })
})

describe('theme', () => {
  it('is remembered, and a broken value is ignored', () => {
    chooseTheme('dark')
    expect(document.documentElement.dataset.theme).toBe('dark')
    chooseTheme('auto')
    expect(document.documentElement.dataset.theme).toBeUndefined()
    localStorage.setItem('kitroom-theme', 'light')
    rememberTheme()
    expect(theme.value).toBe('light')
    localStorage.setItem('kitroom-theme', 'pink')
    rememberTheme()
    expect(theme.value).toBe('auto')
  })
})

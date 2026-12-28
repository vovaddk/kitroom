import { createI18n } from 'vue-i18n'

import { en, type Messages } from './en'
import { uk } from './uk'

export type Lang = 'en' | 'uk'

declare module 'vue-i18n' {
  // Makes a wrong message key a type error.
  // eslint-disable-next-line @typescript-eslint/no-empty-object-type
  export interface DefineLocaleMessage extends Messages {}
}

/** "1 річ, 2 речі, 5 речей, 11 речей, 21 річ", with an optional first form for zero. */
export function ukrainianPlural(choice: number, forms: number): number {
  const shift = forms > 3 ? 1 : 0
  if (shift && choice === 0) return 0
  const ten = Math.abs(choice) % 10
  const hundred = Math.abs(choice) % 100
  if (ten === 1 && hundred !== 11) return shift
  if (ten >= 2 && ten <= 4 && (hundred < 12 || hundred > 14)) return shift + 1
  return shift + 2
}

const STORED = 'kitroom-language'

export function firstLanguage(): Lang {
  const saved = localStorage.getItem(STORED)
  if (saved === 'en' || saved === 'uk') return saved
  return navigator.languages.some((one) => one.toLowerCase().startsWith('uk')) ? 'uk' : 'en'
}

export const i18n = createI18n<[Messages], Lang, false>({
  legacy: false,
  locale: firstLanguage(),
  fallbackLocale: 'en',
  messages: { en, uk },
  pluralRules: { uk: ukrainianPlural },
})

export function setLanguage(language: Lang) {
  i18n.global.locale.value = language
  document.documentElement.lang = language
  localStorage.setItem(STORED, language)
}

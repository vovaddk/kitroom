import { describe, expect, it } from 'vitest'

import { i18n, setLanguage, ukrainianPlural } from '@/i18n'
import { en } from '@/i18n/en'
import { uk } from '@/i18n/uk'

type Tree = { [key: string]: string | Tree }
function flat(tree: Tree, path = ''): [string, string][] {
  return Object.entries(tree).flatMap(([key, value]) =>
    typeof value === 'string' ? [[path + key, value] as [string, string]] : flat(value, `${path}${key}.`),
  )
}
const english = new Map(flat(en))
const ukrainian = new Map(flat(uk))
const names = (text: string) => [...new Set(text.match(/\{\w+\}/g) ?? [])].sort()

describe('messages', () => {
  it('has the same keys in both languages', () => {
    expect([...ukrainian.keys()].sort()).toEqual([...english.keys()].sort())
  })

  it.each([...english])('%s keeps its placeholders and has enough plural forms', (key, text) => {
    const other = ukrainian.get(key) ?? ''
    expect(names(other)).toEqual(names(text))
    const forms = text.split(' | ')
    const count = other.split(' | ').length
    // English: one | many, or zero | one | many. Ukrainian: one | few | many, or with zero first.
    // Own words for zero must exist in both languages.
    const ownZero = forms.length === 3 && forms[0] !== forms[2]
    expect(count).toBe(forms.length === 1 ? 1 : ownZero ? 4 : 3)
  })

  it('leaves nothing untranslated', () => {
    const sameOnPurpose = /^(language|column|app\.main)|csv|qr/i
    const same = [...english].filter(
      ([key, text]) => ukrainian.get(key) === text && /[a-z]{3}/i.test(text.replace(/\{\w+\}/g, '')) && !sameOnPurpose.test(key),
    )
    expect(same).toEqual([])
  })
})

describe('Ukrainian plural', () => {
  it.each([
    [1, 0], [21, 0], [101, 0], [2, 1], [4, 1], [23, 1], [5, 2], [11, 2], [12, 2], [14, 2], [111, 2], [0, 2],
  ])('%i takes form %i of three', (count, form) => {
    expect(ukrainianPlural(count, 3)).toBe(form)
  }) // prettier-ignore

  it('has an own form for zero when there are four', () => {
    expect([0, 1, 3, 11].map((count) => ukrainianPlural(count, 4))).toEqual([0, 1, 2, 3])
  })

  it('is used by the page', () => {
    setLanguage('uk')
    const texts = [1, 2, 5, 11, 22].map((n) => i18n.global.t('kit.sign', n))
    expect(new Set(texts.map((text) => text.replace(/\d+/, ''))).size).toBe(3)
    expect(document.documentElement.lang).toBe('uk')
  })
})

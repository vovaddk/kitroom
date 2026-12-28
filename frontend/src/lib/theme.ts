import { ref } from 'vue'

export type Theme = 'auto' | 'light' | 'dark'
const STORED = 'kitroom-theme'

export const theme = ref<Theme>('auto')

export function chooseTheme(value: Theme) {
  theme.value = value
  if (value === 'auto') {
    delete document.documentElement.dataset.theme
    localStorage.removeItem(STORED)
  } else {
    document.documentElement.dataset.theme = value
    localStorage.setItem(STORED, value)
  }
}

export function rememberTheme() {
  const saved = localStorage.getItem(STORED)
  chooseTheme(saved === 'light' || saved === 'dark' ? saved : 'auto')
}

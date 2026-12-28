import { config } from '@vue/test-utils'
import { beforeEach } from 'vitest'

import { i18n, setLanguage } from '@/i18n'

config.global.plugins = [i18n]
beforeEach(() => {
  localStorage.clear()
  setLanguage('en')
})

// jsdom knows <dialog>, but not everywhere how to open it.
const dialog = HTMLDialogElement.prototype
dialog.showModal ??= function (this: HTMLDialogElement) {
  this.open = true
}
dialog.close ??= function (this: HTMLDialogElement) {
  this.open = false
}

window.scrollTo = () => {}

import { defineStore } from 'pinia'
import { ref } from 'vue'

export type Toast = { id: number; text: string; bad: boolean }

export const useToasts = defineStore('toasts', () => {
  const list = ref<Toast[]>([])
  let last = 0

  function show(text: string, bad = false) {
    const id = ++last
    list.value = [...list.value.slice(-2), { id, text, bad }]
    setTimeout(() => close(id), bad ? 12_000 : 6_000)
  }
  function close(id: number) {
    list.value = list.value.filter((one) => one.id !== id)
  }
  return { list, show, close }
})

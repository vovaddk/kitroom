import { VueQueryPlugin } from '@tanstack/vue-query'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'

import { ApiError, type Schemas } from '@/api/client'
import { useAction } from '@/lib/action'
import { useToasts } from '@/toasts'
import NoteDialog from '@/ui/NoteDialog.vue'
import Pager from '@/ui/Pager.vue'
import PersonPicker from '@/ui/PersonPicker.vue'

import { fakeServer } from './fake-server'

afterEach(() => vi.useRealTimers())
const global = () => ({ plugins: [createPinia(), VueQueryPlugin] })

describe('PersonPicker', () => {
  const people = ['Olena One', 'Oleh Two'].map((full_name, id) => ({ id, full_name, email: `${id}@halda.example` }))

  async function typed(text: string) {
    vi.useFakeTimers()
    const calls = fakeServer({ 'GET /api/people/': () => ({ body: { results: people, count: 2 } }) })
    const chosen = ref<Schemas['Person'] | null>(null)
    const wrapper = mount(
      defineComponent(
        () => () =>
          h(PersonPicker, {
            modelValue: chosen.value,
            'onUpdate:modelValue': (person) => (chosen.value = person),
          }),
      ),
      { global: global() },
    )
    await wrapper.get('input').setValue(text)
    await vi.advanceTimersByTimeAsync(250)
    vi.useRealTimers()
    await flushPromises()
    return { wrapper, chosen, calls, input: wrapper.get('input') }
  }

  it('is chosen with the arrows and Enter', async () => {
    const { wrapper, chosen, calls, input } = await typed('ole')
    expect(calls[0]?.query.get('active')).toBe('true')
    expect(wrapper.findAll('[role=option]')).toHaveLength(2)
    expect(input.attributes('aria-expanded')).toBe('true')
    await input.trigger('keydown', { key: 'ArrowDown' })
    const active = wrapper.get('[aria-selected=true]')
    expect(input.attributes('aria-activedescendant')).toBe(active.attributes('id'))
    await input.trigger('keydown', { key: 'Enter' })
    expect(chosen.value?.full_name).toBe('Oleh Two')
    expect(input.element.value).toBe('Oleh Two')
    expect(input.attributes('aria-expanded')).toBe('false')
  })

  it('forgets the person when the name is changed afterwards', async () => {
    const { chosen, input } = await typed('ole')
    await input.trigger('keydown', { key: 'Enter' })
    expect(chosen.value).not.toBeNull()
    await input.setValue('Olena Onee')
    expect(chosen.value).toBeNull()
  })

  it('does not let a form go with a name that was not chosen', async () => {
    const { input } = await typed('ole')
    const field = input.element as HTMLInputElement
    expect(field.validationMessage).toBe('Choose a person.')
    await input.trigger('keydown', { key: 'Enter' })
    expect(field.validationMessage).toBe('')
  })

  it('closes only the list with the first Escape', async () => {
    const { input } = await typed('ole')
    const press = () => {
      const event = new KeyboardEvent('keydown', { key: 'Escape', cancelable: true })
      input.element.dispatchEvent(event)
      return event.defaultPrevented
    }
    expect([press(), press()]).toEqual([true, false])
  })

  it('does not ask the server for one letter', async () => {
    expect((await typed('o')).calls).toHaveLength(0)
  })
})

describe('NoteDialog', () => {
  const show = (error: ApiError | null) =>
    mount(NoteDialog, { props: { title: 'Why?', label: 'Reason', submit: 'Go', busy: false, error } })

  it('sends the text without spaces around it', async () => {
    const wrapper = show(null)
    await wrapper.get('textarea').setValue('  broken  ')
    await wrapper.get('form').trigger('submit')
    expect(wrapper.emitted('send')).toEqual([['broken']])
  })

  it('ties the error to its field', () => {
    const fields = { note: [{ code: 'required', detail: '' }] }
    const area = show(new ApiError(400, 'invalid', '', fields)).get('textarea')
    expect(area.attributes('aria-invalid')).toBe('true')
    expect(area.attributes('aria-describedby')).toMatch(/-error$/)
  })
})

describe('useAction', () => {
  function action(work: () => Promise<string>, inline = false) {
    let made: ReturnType<typeof useAction<[], string>> | undefined
    let toasts: ReturnType<typeof useToasts> | undefined
    mount(
      defineComponent(() => {
        made = useAction(work, { inline, done: (text) => `Done: ${text}` })
        toasts = useToasts()
        return () => h('i')
      }),
      { global: global() },
    )
    if (!made || !toasts) throw new Error('setup did not run')
    return { made, toasts }
  }

  it('works once for a double click', async () => {
    const work = vi.fn(() => new Promise<string>((done) => setTimeout(() => done('ok'), 5)))
    const { made, toasts } = action(work)
    await Promise.all([made.run(), made.run()])
    expect(work).toHaveBeenCalledOnce()
    expect(toasts.list.map((one) => one.text)).toEqual(['Done: ok'])
  })

  it('shows a refusal in a message or next to the form, and can run again', async () => {
    const refuse = () => Promise.reject(new ApiError(409, 'already_changed', ''))
    const loud = action(refuse)
    expect(await loud.made.run()).toBeUndefined()
    expect(loud.toasts.list[0]?.bad).toBe(true)
    expect(loud.made.busy.value).toBe(false)
    const quiet = action(refuse, true)
    await quiet.made.run()
    expect(quiet.toasts.list).toHaveLength(0)
    expect(quiet.made.error.value?.code).toBe('already_changed')
  })

  it('does not hide a mistake in the program', async () => {
    await expect(action(() => Promise.reject(new TypeError('bug'))).made.run()).rejects.toThrow('bug')
  })
})

describe('Pager', () => {
  it('stops at both ends', async () => {
    const wrapper = mount(Pager, { props: { data: { count: 60, page: 1, pages: 3, results: [] }, modelValue: 1 } })
    const [back, next] = wrapper.findAll('button')
    expect(back?.attributes()).toHaveProperty('disabled')
    await next?.trigger('click')
    expect(wrapper.emitted('update:modelValue')).toEqual([[2]])
  })
})

import { expect } from 'vitest'
import type { Mock } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import WebAgentFormDialog from '@/components/WebAgentFormDialog.vue'

/** Real resource handler + shared dialog; only the HTTP boundary is deferred. */
export async function verifyFormSubmissionRace(options: {
  mount(): VueWrapper
  openA(wrapper: VueWrapper): Promise<unknown>
  openB(wrapper: VueWrapper): Promise<unknown>
  apiA: Mock
  apiB: Mock
  valuesA?: Record<string, unknown>
  valuesB: Record<string, unknown>
  resultA: unknown
  resultB: unknown
}): Promise<void> {
  let resolveA!: (value: unknown) => void
  let resolveB!: (value: unknown) => void
  options.apiA.mockImplementationOnce(() => new Promise(done => { resolveA = done }))
  options.apiB.mockImplementationOnce(() => new Promise(done => { resolveB = done }))
  const wrapper = options.mount()
  try {
    await flushPromises()
    await options.openA(wrapper)
    await flushPromises()
    const dialog = wrapper.getComponent(WebAgentFormDialog)
    Object.assign(dialog.vm.getForm(), options.valuesA)
    const button = () => dialog.findAll('button').find(item => item.text().trim() === '确定')!
    const loading = () => dialog.findAllComponents({ name: 'ElButton' }).find(item => item.text().trim() === '确定')!.props('loading')
    await button().trigger('click')
    await flushPromises()
    expect(options.apiA).toHaveBeenCalledTimes(1)
    expect(loading()).toBe(true)
    dialog.vm.close()
    await flushPromises()
    await options.openB(wrapper)
    await flushPromises()
    Object.assign(dialog.vm.getForm(), options.valuesB)
    await button().trigger('click')
    await flushPromises()
    expect(options.apiB).toHaveBeenCalledTimes(1)
    const draft = JSON.parse(JSON.stringify(dialog.vm.getForm()))
    resolveA(options.resultA)
    await flushPromises()
    expect(dialog.props('modelValue'), 'old success must not close the new context').toBe(true)
    expect(loading(), 'old finally must not finish the new request').toBe(true)
    expect(dialog.vm.getForm()).toEqual(draft)
    resolveB(options.resultB)
    await flushPromises()
    expect(dialog.props('modelValue')).toBe(false)
  } finally {
    resolveA?.(options.resultA)
    resolveB?.(options.resultB)
    await flushPromises()
    wrapper.unmount()
  }
}

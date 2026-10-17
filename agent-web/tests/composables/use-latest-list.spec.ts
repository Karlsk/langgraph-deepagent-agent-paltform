// @vitest-environment happy-dom
import { afterEach, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { useLatestList } from '@/composables/useLatestList'

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (error: Error) => void
  const promise = new Promise<T>((yes, no) => { resolve = yes; reject = no })
  return { promise, resolve, reject }
}
const cleanup: (() => void)[] = []
afterEach(() => { cleanup.splice(0).forEach(fn => fn()) })
function host(immediate = true) {
  const api = vi.fn<() => Promise<string[]>>().mockResolvedValue(['initial'])
  let list!: ReturnType<typeof useLatestList<string>>
  const wrapper = mount(defineComponent({ setup() { list = useLatestList(api, { immediate }); return () => h('div') } }))
  cleanup.push(() => wrapper.unmount())
  return { wrapper, api, list }
}
it('loads on mount and retains full arrays without pagination', async () => {
  const { api, list } = host()
  await flushPromises()
  expect(list.rows.value).toEqual(['initial'])
  expect(api).toHaveBeenCalledExactlyOnceWith()
  expect(list.error.value).toBeNull()
  expect(list.loading.value).toBe(false)
})
it('allows awaiting explicit refresh when immediate is false', async () => {
  const { api, list } = host(false)
  await flushPromises()
  expect(api).not.toHaveBeenCalled()
  await list.refresh()
  expect(list.rows.value).toEqual(['initial'])
})
it.each(['success', 'failure'] as const)('ignores old %s while the latest list is still loading', async outcome => {
  const { list, api } = host()
  await flushPromises()
  const a = deferred<string[]>(); const b = deferred<string[]>()
  api.mockReturnValueOnce(a.promise).mockReturnValueOnce(b.promise)
  const old = list.refresh(); const next = list.refresh()
  expect(api).toHaveBeenCalledTimes(3)
  if (outcome === 'success') a.resolve(['old'])
  else a.reject(new Error('old'))
  await old
  expect(list.rows.value).toEqual(['initial'])
  expect(list.loading.value).toBe(true)
  expect(list.error.value).toBeNull()
  b.resolve(['new'])
  await next
  expect(list.rows.value).toEqual(['new'])
  expect(list.loading.value).toBe(false)
})
it('keeps accepted rows after failure and clears error on retry', async () => {
  const { list, api } = host()
  await flushPromises()
  api.mockRejectedValueOnce(new Error('offline'))
  await list.refresh()
  expect(list.rows.value).toEqual(['initial'])
  expect(list.error.value).toBeInstanceOf(Error)
  expect(list.loading.value).toBe(false)
  await list.refresh()
  expect(list.error.value).toBeNull()
})
it.each(['success', 'failure'] as const)('does not install late %s after unmount', async outcome => {
  const { list, api, wrapper } = host(false)
  const a = deferred<string[]>()
  api.mockReturnValueOnce(a.promise)
  const pending = list.refresh()
  expect(api).toHaveBeenCalledTimes(1)
  wrapper.unmount()
  if (outcome === 'success') a.resolve(['closed'])
  else a.reject(new Error('closed'))
  await pending
  expect(list.rows.value).toEqual([])
  expect(list.error.value).toBeNull()
  await list.refresh()
  expect(api).toHaveBeenCalledTimes(1)
})

it('marks only an accepted success as loaded, even if it is empty, and retains that fact across refresh failure', async () => {
  const { list, api } = host(false)
  const old = deferred<string[]>(); const current = deferred<string[]>()
  api.mockReturnValueOnce(old.promise).mockReturnValueOnce(current.promise)
  const first = list.refresh(); const second = list.refresh()
  old.resolve(['stale'])
  await first
  expect(list).toHaveProperty('hasLoaded.value', false)
  current.reject(new Error('current failure'))
  await second
  expect(list).toHaveProperty('hasLoaded.value', false)
  api.mockResolvedValueOnce([])
  await list.refresh()
  expect(list).toHaveProperty('hasLoaded.value', true)
  expect(list.rows.value).toEqual([])
  api.mockRejectedValueOnce(new Error('later failure'))
  await list.refresh()
  expect(list).toHaveProperty('hasLoaded.value', true)
  expect(list.rows.value).toEqual([])
})

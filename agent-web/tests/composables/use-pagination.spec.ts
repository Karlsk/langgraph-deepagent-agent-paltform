// @vitest-environment happy-dom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { usePagination } from '@/composables/usePagination'
import type { UsePaginationOptions } from '@/composables/usePagination'
import type { PageQuery, PageResult } from '@/types'

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason: unknown) => void
  const promise = new Promise<T>((yes, no) => { resolve = yes; reject = no })
  return { promise, resolve, reject }
}
const result = (items = [1], total = 30, page = 1, pageSize = 10): PageResult<number> => ({ items, total, page, pageSize })
const cleanups: (() => void)[] = []
afterEach(() => { cleanups.splice(0).forEach(cleanup => cleanup()) })
function host(options: Partial<UsePaginationOptions<number>> = {}) {
  const api = vi.fn<(query: PageQuery) => Promise<PageResult<number>>>().mockResolvedValue(result())
  let state!: ReturnType<typeof usePagination<number>>
  const wrapper = mount(defineComponent({
    setup() { state = usePagination({ api, ...options }); return () => h('div') },
  }))
  cleanups.push(() => wrapper.unmount())
  return { state, api, wrapper }
}

describe('usePagination current request ownership', () => {
  it('starts at page1/size10 and installs rows/total', async () => {
    const { state, api } = host()
    await flushPromises()
    expect(api).toHaveBeenCalledExactlyOnceWith({ page: 1, pageSize: 10 })
    expect(state.rows.value).toEqual([1])
    expect(state.total.value).toBe(30)
    expect(state.loading.value).toBe(false)
    expect(state.error.value).toBeNull()
  })
  it('does not mount-fetch with immediatefalse; refresh settles after its request', async () => {
    const { state, api } = host({ immediate: false, defaultPageSize: 20 })
    await flushPromises()
    expect(api).not.toHaveBeenCalled()
    const pending = deferred<PageResult<number>>()
    api.mockReturnValueOnce(pending.promise)
    let done = false
    const completion = state.refresh().then(() => { done = true })
    await flushPromises()
    expect(done).toBe(false)
    expect(state.loading.value).toBe(true)
    pending.resolve(result([2]))
    await completion
    expect(done).toBe(true)
    expect(state.rows.value).toEqual([2])
    expect(api).toHaveBeenLastCalledWith({ page: 1, pageSize: 20 })
  })
  it('resets actual query and size changes but preserves pages for equivalent objects and refresh', async () => {
    const query = ref<Record<string, unknown>>({ keyword: 'a', filter: { enabled: false } })
    const { state, api } = host({ query })
    await flushPromises()
    state.setPage(2)
    await flushPromises()
    const count = api.mock.calls.length
    query.value = { filter: { enabled: false }, keyword: 'a' }
    await flushPromises()
    expect(state.page.value).toBe(2)
    expect(api).toHaveBeenCalledTimes(count)
    await state.refresh()
    expect(api).toHaveBeenLastCalledWith({ page: 2, pageSize: 10, keyword: 'a', filter: { enabled: false } })
    ;(query.value.filter as { enabled: boolean }).enabled = true
    await flushPromises()
    expect(state.page.value).toBe(1)
    expect(api).toHaveBeenLastCalledWith({ page: 1, pageSize: 10, keyword: 'a', filter: { enabled: true } })
    state.setPage(2)
    await flushPromises()
    state.setPageSize(5)
    await flushPromises()
    expect(api).toHaveBeenLastCalledWith({ page: 1, pageSize: 5, keyword: 'a', filter: { enabled: true } })
    const finalCount = api.mock.calls.length
    state.setPage(1)
    state.setPageSize(5)
    await flushPromises()
    expect(api).toHaveBeenCalledTimes(finalCount)
  })
  it('captures query values instead of passing mutable nested filter references', async () => {
    const query = ref({ nested: { keys: ['first'] } })
    const { api } = host({ query })
    await flushPromises()
    const captured = api.mock.calls[0]![0]
    query.value.nested.keys.push('second')
    await flushPromises()
    expect(captured).toEqual({ page: 1, pageSize: 10, nested: { keys: ['first'] } })
    expect(api).toHaveBeenLastCalledWith({ page: 1, pageSize: 10, nested: { keys: ['first', 'second'] } })
  })
  it.each(['query', 'page', 'size', 'refresh'] as const)('ignores late success/error/finally across %s', async change => {
    const query = ref({ keyword: 'a' })
    const { state, api } = host({ query })
    await flushPromises()
    const a = deferred<PageResult<number>>()
    const b = deferred<PageResult<number>>()
    api.mockReturnValueOnce(a.promise).mockReturnValueOnce(b.promise)
    const old = state.refresh()
    if (change === 'query') query.value = { keyword: 'b' }
    if (change === 'page') state.setPage(2)
    if (change === 'size') state.setPageSize(5)
    if (change === 'refresh') void state.refresh()
    await flushPromises()
    a.resolve(result([99], 0))
    await old
    expect(state.rows.value).toEqual([1])
    expect(state.total.value).toBe(30)
    expect(state.loading.value).toBe(true)
    expect(state.error.value).toBeNull()
    b.resolve(result([2]))
    await flushPromises()
    expect(state.rows.value).toEqual([2])
    // A later refresh failure cannot replace an even newer result either.
    const c = deferred<PageResult<number>>()
    api.mockReturnValueOnce(c.promise)
    const failed = state.refresh()
    await state.refresh()
    c.reject(new Error('old error'))
    await failed
    expect(state.error.value).toBeNull()
    expect(state.rows.value).toEqual([1])
    expect(state.loading.value).toBe(false)
  })
  it.each(['success', 'failure'] as const)('does not install %s after unmount', async outcome => {
    const { state, api, wrapper } = host({ immediate: false })
    const pending = deferred<PageResult<number>>()
    api.mockReturnValueOnce(pending.promise)
    const completion = state.refresh()
    expect(api).toHaveBeenCalledTimes(1)
    wrapper.unmount()
    if (outcome === 'success') pending.resolve(result([99], 0))
    else pending.reject(new Error('closed'))
    await completion
    expect(state.rows.value).toEqual([])
    expect(state.total.value).toBe(0)
    expect(state.error.value).toBeNull()
    expect(api).toHaveBeenCalledTimes(1)
  })
  it('retains latest successful rows/total/page on an API error and refresh recovers', async () => {
    const { state, api } = host()
    await flushPromises()
    state.setPage(2)
    await flushPromises()
    api.mockRejectedValueOnce(new Error('offline'))
    await expect(state.refresh()).resolves.toBeUndefined()
    expect(state.rows.value).toEqual([1])
    expect(state.total.value).toBe(30)
    expect(state.page.value).toBe(2)
    expect(state.error.value).toBeInstanceOf(Error)
    expect(state.loading.value).toBe(false)
    await state.refresh()
    expect(state.error.value).toBeNull()
  })
})

describe('usePagination bounded end-page correction', () => {
  it('keeps refresh pending through exactly one corrected request', async () => {
    const { state, api } = host()
    await flushPromises()
    state.setPage(3)
    await flushPromises()
    const corrected = deferred<PageResult<number>>()
    api.mockResolvedValueOnce(result([], 11, 3)).mockReturnValueOnce(corrected.promise)
    const completion = state.refresh()
    let done = false
    void completion.then(() => { done = true })
    await flushPromises()
    expect(api).toHaveBeenLastCalledWith({ page: 2, pageSize: 10 })
    expect(state.page.value).toBe(2)
    expect(state.loading.value).toBe(true)
    expect(done).toBe(false)
    corrected.resolve(result([11], 11, 2))
    await completion
    expect(state.rows.value).toEqual([11])
    expect(state.total.value).toBe(11)
    expect(state.error.value).toBeNull()
    expect(done).toBe(true)
    expect(api).toHaveBeenCalledTimes(4)
  })
  it('stops after one correction if data shrinks again and exposes a retry error', async () => {
    const { state, api } = host()
    await flushPromises()
    state.setPage(3)
    await flushPromises()
    api.mockResolvedValueOnce(result([], 11, 3)).mockResolvedValueOnce(result([], 1, 2))
    await state.refresh()
    expect(api).toHaveBeenCalledTimes(4)
    expect(state.error.value).toBeInstanceOf(Error)
    expect(state.rows.value).toEqual([1])
    expect(state.loading.value).toBe(false)
  })
  it('normalizes total0 to page1 empty without a redundant request', async () => {
    const { state, api } = host()
    await flushPromises()
    state.setPage(3)
    await flushPromises()
    api.mockResolvedValueOnce(result([], 0, 3))
    await state.refresh()
    expect(state.page.value).toBe(1)
    expect(state.rows.value).toEqual([])
    expect(state.total.value).toBe(0)
    expect(api).toHaveBeenCalledTimes(3)
  })
  it('discards an in-flight corrected read when a newer filter starts', async () => {
    const query = ref({ keyword: 'a' })
    const { state, api } = host({ query })
    await flushPromises()
    state.setPage(3)
    await flushPromises()
    const correction = deferred<PageResult<number>>()
    api.mockResolvedValueOnce(result([], 11, 3)).mockReturnValueOnce(correction.promise)
    const old = state.refresh()
    await flushPromises()
    query.value = { keyword: 'b' }
    await flushPromises()
    correction.resolve(result([], 1, 2))
    await old
    expect(state.rows.value).toEqual([1])
    expect(state.page.value).toBe(1)
    expect(state.error.value).toBeNull()
    expect(api).toHaveBeenCalledTimes(5)
  })
  it('installs paginationfalse full output without slicing or correcting its metadata', async () => {
    const { state, api } = host({ pagination: false })
    const full = Array.from({ length: 25 }, (_, i) => i)
    api.mockResolvedValueOnce(result(full, 25, 1, 25))
    await state.refresh()
    expect(state.rows.value).toEqual(full)
    expect(state.total.value).toBe(25)
    expect(api).toHaveBeenCalledTimes(2)
    expect(state.pageSize.value).toBe(10)
  })
})

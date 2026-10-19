// @vitest-environment happy-dom
import { effectScope, ref } from 'vue'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { useWorkflowVersions } from '@/composables/useWorkflowVersions'
const api = vi.hoisted(() => ({ listWorkflowVersions: vi.fn() }))
vi.mock('@/api/workflow', () => api)
const scopes: ReturnType<typeof effectScope>[] = []
const pageResult = (page = 1, comment = 'safe') => ({ items: [{ version: 7, kind: 'task', status: 'published', created_at: '2026-10-19', comment }], page, pageSize: 20, total: 41 })
function setup() { const id = ref('A'), active = ref(true), version = ref<number | null>(7); const scope = effectScope(); scopes.push(scope); const state = scope.run(() => useWorkflowVersions({ workflowId: () => id.value, active: () => active.value, savedVersion: () => version.value }))!; return { state, id, active, version, scope } }
beforeEach(() => { vi.clearAllMocks(); api.listWorkflowVersions.mockImplementation(async (_id, page) => pageResult(page)) })
afterEach(() => { scopes.splice(0).forEach(scope => scope.stop()) })
it('pages real responses and retries the failed target while preserving the last successful page', async () => {
 const { state } = setup(); await flushPromises(); expect(state.page.value).toBe(1)
 api.listWorkflowVersions.mockRejectedValueOnce(new Error('private')); await state.load(2)
 expect(state.error.value).toContain('请求失败'); expect(state.page.value).toBe(1); expect(state.requestedPage.value).toBe(2)
 await state.retry(); expect(state.page.value).toBe(2); expect(state.error.value).toBe(''); expect(state.items.value[0]?.comment).toBe('safe')
})
it('coalesces the same pending page but aborts and ignores a replaced page', async () => {
 const { state } = setup(); await flushPromises(); let finish!: (v: unknown) => void
 api.listWorkflowVersions.mockReturnValueOnce(new Promise(resolve => { finish = resolve })); const old = state.load(2); void state.load(2)
 const signal = api.listWorkflowVersions.mock.calls.at(-1)![3] as AbortSignal; expect(api.listWorkflowVersions).toHaveBeenCalledTimes(2)
 await state.load(3); finish(pageResult(2, 'OLD')); await old
 expect(signal.aborted).toBe(true); expect(state.page.value).toBe(3); expect(state.items.value[0]?.comment).not.toBe('OLD')
})
it.each(['resolve', 'reject'])('isolates A to B to A from old %s and finally', async outcome => {
 let finish!: (v: unknown) => void, fail!: (v: unknown) => void
 api.listWorkflowVersions.mockReturnValueOnce(new Promise((resolve, reject) => { finish = resolve; fail = reject }))
 const { state, id } = setup(); const signal = api.listWorkflowVersions.mock.calls[0]![3] as AbortSignal
 id.value = 'B'; await flushPromises(); id.value = 'A'; await flushPromises()
 if (outcome === 'resolve') finish(pageResult(1, 'OLD')); else fail(new Error('late 401'))
 await flushPromises(); expect(signal.aborted).toBe(true); expect(state.error.value).toBe(''); expect(state.loading.value).toBe(false); expect(state.items.value[0]?.comment).toBe('safe')
})
it('does not read while hidden, aborts hidden/disposed requests and refreshes after a saved version changes', async () => {
 const { state, active, version, scope } = setup(); await flushPromises(); active.value = false; await flushPromises()
 await state.refresh(); expect(api.listWorkflowVersions).toHaveBeenCalledTimes(1)
 active.value = true; await flushPromises(); version.value = 8; await flushPromises(); expect(api.listWorkflowVersions).toHaveBeenCalledTimes(3)
 api.listWorkflowVersions.mockReturnValueOnce(new Promise(() => {})); void state.load(2); const signal = api.listWorkflowVersions.mock.calls.at(-1)![3] as AbortSignal
 scope.stop(); expect(signal.aborted).toBe(true)
})

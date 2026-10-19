// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { effectScope, ref } from 'vue'
import { flushPromises } from '@vue/test-utils'
import { AxiosError, type InternalAxiosRequestConfig, type AxiosResponse } from 'axios'
import request from '@/utils/request'
import { useWorkflowVersions } from '@/composables/useWorkflowVersions'
const feedback = vi.hoisted(() => ({ error: vi.fn(), refresh: vi.fn(), clear: vi.fn(), reset: vi.fn(), replace: vi.fn() }))
vi.mock('element-plus', () => ({ ElMessage: { error: feedback.error } }))
vi.mock('@/utils/authStorage', () => ({ getUserToken: () => null, clearAuth: feedback.clear }))
vi.mock('@/composables/useAuth', () => ({ refreshUserToken: feedback.refresh, resetAuthState: feedback.reset }))
vi.mock('@/router', () => ({ default: { currentRoute: { value: { fullPath: '/workflow/B/design' } }, replace: feedback.replace } }))
const previousAdapter = request.defaults.adapter
let pending: { config: InternalAxiosRequestConfig; reject: (reason: unknown) => void }[]
function response(config: InternalAxiosRequestConfig): AxiosResponse { return { config, status: 200, statusText: 'OK', headers: {}, data: { code: 200, message: 'OK', data: { items: [{ version: 2, comment: 'B' }], page: 1, pageSize: 20, total: 1 } } } }
beforeEach(() => { vi.clearAllMocks(); pending = []; request.defaults.adapter = async config => config.url?.includes('/B/') ? response(config) : new Promise((_resolve, reject) => { pending.push({ config, reject }) }) })
afterEach(() => { request.defaults.adapter = previousAdapter })
it.each([500, 401])('suppresses stale version HTTP %i through the real request layer', async status => {
 const id = ref('A'), scope = effectScope()
 const state = scope.run(() => useWorkflowVersions({ workflowId: () => id.value, active: () => true, savedVersion: () => 7 }))!
 try {
  await flushPromises(); expect(pending).toHaveLength(1); id.value = 'B'; await flushPromises()
  const { config, reject } = pending[0]!
  expect(config.signal?.aborted).toBe(true)
  reject(new AxiosError('OLD', 'ERR_BAD_RESPONSE', config, undefined, { ...response(config), status, data: { code: status, message: 'OLD', data: null } }))
  await flushPromises(); expect(state.items.value[0]?.comment).toBe('B'); expect(state.error.value).toBe('')
  expect(feedback.error).not.toHaveBeenCalled(); expect(feedback.refresh).not.toHaveBeenCalled(); expect(feedback.clear).not.toHaveBeenCalled(); expect(feedback.replace).not.toHaveBeenCalled()
 } finally { scope.stop() }
})

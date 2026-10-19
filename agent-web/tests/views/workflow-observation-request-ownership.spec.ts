// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { effectScope, ref } from 'vue'
import { mount, flushPromises } from '@vue/test-utils'
import { AxiosError, type InternalAxiosRequestConfig, type AxiosResponse } from 'axios'
import { createMemoryHistory, createRouter } from 'vue-router'
import WorkflowApiView from '@/views/workflow/WorkflowApiView.vue'
import { richWorkflow } from '../fixtures/workflow-v2'
import request from '@/utils/request'
import { useWorkflowMonitoring } from '@/composables/useWorkflowMonitoring'
import { useWorkflowRuns } from '@/composables/useWorkflowRuns'
const feedback = vi.hoisted(() => ({ error: vi.fn(), refresh: vi.fn(), clear: vi.fn(), reset: vi.fn(), replace: vi.fn() }))
vi.mock('element-plus', () => ({ ElMessage: { error: feedback.error } }))
vi.mock('@/utils/authStorage', () => ({ getUserToken: () => null, clearAuth: feedback.clear }))
vi.mock('@/composables/useAuth', () => ({ refreshUserToken: feedback.refresh, resetAuthState: feedback.reset }))
vi.mock('@/router', () => ({ default: { currentRoute: { value: { fullPath: '/workflow/B/design' } }, replace: feedback.replace } }))
const previousAdapter = request.defaults.adapter
let pending: { config: InternalAxiosRequestConfig; reject: (reason: unknown) => void }[]
function response(config: InternalAxiosRequestConfig): AxiosResponse { return { config, status: 200, statusText: 'OK', headers: {}, data: { code: 200, message: 'OK', data: config.url?.endsWith('/statistics') ? { workflow_id: 'B', days: 7, labels: ['2026-10-19'], runs: [1], active_users: [1], token_cost: [50], avg_runs_per_user: [1], totals: { runs: 1, active_users: 1, token_cost: 50, avg_runs_per_user: 1 } } : { items: [{ id: 1, workflow_id: 'B', run_id: 'B-run', status: 'success', duration_ms: 0, node_count: 0, created_at: '', error_message: null, created_by: null }], page: 1, pageSize: 20, total: 1 } } } }
beforeEach(() => { vi.clearAllMocks(); pending = []; request.defaults.adapter = async config => config.url?.includes('/B/') ? response(config) : new Promise((_resolve, reject) => { pending.push({ config, reject }) }) })
afterEach(() => { request.defaults.adapter = previousAdapter })
it.each([500, 401])('suppresses stale log HTTP %i through the real request layer', async status => {
 const id = ref('A'), scope = effectScope()
 const state = scope.run(() => useWorkflowRuns(() => id.value))!
 void state.load()
 try {
  await flushPromises(); expect(pending).toHaveLength(1); id.value = 'B'; await flushPromises()
  const { config, reject } = pending[0]!
  expect(config.signal?.aborted).toBe(true)
  reject(new AxiosError('OLD', 'ERR_BAD_RESPONSE', config, undefined, { ...response(config), status, data: { code: status, message: 'OLD', data: null } }))
  await flushPromises(); expect(state.rows.value[0]?.run_id).toBe('B-run'); expect(state.error.value).toBeNull()
  expect(feedback.error).not.toHaveBeenCalled(); expect(feedback.refresh).not.toHaveBeenCalled(); expect(feedback.clear).not.toHaveBeenCalled(); expect(feedback.replace).not.toHaveBeenCalled()
 } finally { scope.stop() }
})

it.each([500, 401])('suppresses stale statistics HTTP %i through the real request layer', async status => {
 const id = ref('A'), scope = effectScope()
 const state = scope.run(() => useWorkflowMonitoring(() => id.value))!
 void state.load()
 try {
  await flushPromises(); id.value = 'B'; await flushPromises()
  const { config, reject } = pending[0]!
  expect(config.signal?.aborted).toBe(true)
  reject(new AxiosError('OLD', 'ERR_BAD_RESPONSE', config, undefined, { ...response(config), status, data: { code: status, message: 'OLD', data: null } }))
  await flushPromises(); expect(state.series.value[2]?.total).toBe(50); expect(state.error.value).toBeNull()
  expect(feedback.error).not.toHaveBeenCalled(); expect(feedback.refresh).not.toHaveBeenCalled(); expect(feedback.clear).not.toHaveBeenCalled(); expect(feedback.replace).not.toHaveBeenCalled()
 } finally { scope.stop() }
})

it.each([500, 401])('suppresses stale API definition HTTP %i after route identity changes', async status => {
 const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/workflow/:workflowId/api', component: { template: '<div />' } }] })
 await router.push('/workflow/A/api'); await router.isReady()
 request.defaults.adapter = async config => config.url === '/workflows/B' ? { ...response(config), data: { code: 200, message: 'OK', data: { ...structuredClone(richWorkflow), workflow_id: 'B' } } } : new Promise((_resolve, reject) => { pending.push({ config, reject }) })
 const w = mount(WorkflowApiView, { global: { plugins: [router] } })
 try {
  await flushPromises(); await router.push('/workflow/B/api'); await flushPromises()
  const { config, reject } = pending[0]!
  expect(config.signal?.aborted).toBe(true)
  reject(new AxiosError('OLD', 'ERR_BAD_RESPONSE', config, undefined, { ...response(config), status, data: { code: status, message: 'OLD', data: null } }))
  await flushPromises()
  expect(w.get('[data-testid="api-curl-task"]').text()).toContain('/workflows/B/tasks')
  expect(feedback.error).not.toHaveBeenCalled(); expect(feedback.refresh).not.toHaveBeenCalled(); expect(feedback.replace).not.toHaveBeenCalled()
 } finally { w.unmount() }
})

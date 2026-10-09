// @vitest-environment happy-dom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import axios, { AxiosError, type InternalAxiosRequestConfig, type AxiosResponse } from 'axios'
import { effectScope } from 'vue'
import { ElMessage } from 'element-plus'
import request from '@/utils/request'
import * as debugModule from '@/composables/useNodeDebug'
import { debugDraft, deferred, preparedFixture, resultFixture } from '../fixtures/node-debug'

const auth = vi.hoisted(() => ({ refresh: vi.fn(), reset: vi.fn(), clear: vi.fn(), replace: vi.fn() }))
vi.mock('element-plus', () => ({ ElMessage: { error: vi.fn() } }))
vi.mock('@/utils/authStorage', () => ({ getUserToken: () => 'access', clearAuth: auth.clear }))
vi.mock('@/composables/useAuth', () => ({ refreshUserToken: auth.refresh, resetAuthState: auth.reset }))
vi.mock('@/router', () => ({ default: { currentRoute: { value: { name: 'workflow-design', fullPath: '/workflow/rich' } }, replace: auth.replace } }))
const scopes: ReturnType<typeof effectScope>[] = []
function setup() { const scope = effectScope(); scopes.push(scope); return scope.run(() => debugModule.useNodeDebug())! }
function response(config: InternalAxiosRequestConfig, data: unknown): AxiosResponse { return { config, data: { code: 200, message: 'ok', data }, status: 200, statusText: 'OK', headers: {} } }
function failure(config: InternalAxiosRequestConfig, status: number, message = 'failed') { return new AxiosError(message, 'ERR_BAD_RESPONSE', config, {}, { ...response(config, { metadata: { issues: [{ field: 'bindings/0/value', message: 'invalid sample', code: 'DEBUG_INPUT_INVALID' }] } }), status, data: { code: status, message, data: { metadata: { issues: [{ field: 'bindings/0/value', message: 'invalid sample', code: 'DEBUG_INPUT_INVALID' }] } } } }) }
beforeEach(() => vi.clearAllMocks())
afterEach(() => { scopes.splice(0).forEach(s => s.stop()); vi.useRealTimers() })

describe('temporary debug with real Axios and interceptors', () => {
  it('keeps a pinned snapshot, guards double clicks and sends one explicit-budget execution', async () => {
    const wait = deferred<AxiosResponse>(); const calls: InternalAxiosRequestConfig[] = []
    request.defaults.adapter = async config => { calls.push(config); return calls.length === 1 ? wait.promise : response(config, resultFixture()) }
    const debug = setup(); const draft = debugDraft()
    const first = debug.prepare(draft, 'fetch'); await debug.prepare(draft, 'fetch')
    await Promise.resolve(); await Promise.resolve()
    expect(calls).toHaveLength(1)
    wait.resolve(response(calls[0], preparedFixture())); await first
    expect(debug.phase.value).toBe('ready')
    expect(draft.nodes[0].config.sandboxed).toBeUndefined()
    const run = debug.execute([{ path: ['input', 'query'], value: { text: 'hi' } }], {})
    await debug.execute([], {}); await run
    expect(calls).toHaveLength(2)
    expect(calls[1].timeout).toBe(45000)
    expect(JSON.parse(calls[1].data).definition.nodes[0].config.sandboxed).toBe(true)
    expect(debug.result.value?.outputs).toEqual({ answer: '<script>alert(1)</script>' })
  })
  it.each([401, 422, 500, 0])('invalidated prepare/execute errors %s cannot notify or mutate the next state', async status => {
    const wait = deferred<AxiosResponse>(); let pending!: InternalAxiosRequestConfig
    request.defaults.adapter = async config => { pending = config; return wait.promise }
    const debug = setup(); const work = debug.prepare(debugDraft(), 'fetch')
    await Promise.resolve(); await Promise.resolve(); debug.invalidate()
    if (status) wait.reject(failure(pending, status)); else wait.reject(new AxiosError('network', 'ERR_NETWORK', pending))
    await work
    expect(debug.phase.value).toBe('idle'); expect(debug.fieldIssues.value).toEqual([])
    expect(ElMessage.error).not.toHaveBeenCalled(); expect(auth.refresh).not.toHaveBeenCalled(); expect(auth.clear).not.toHaveBeenCalled(); expect(auth.replace).not.toHaveBeenCalled()
  })
  it('ignores a late success after invalidate and scope disposal', async () => {
    const wait = deferred<AxiosResponse>(); let pending!: InternalAxiosRequestConfig
    request.defaults.adapter = async config => { pending = config; return wait.promise }
    const debug = setup(); const work = debug.prepare(debugDraft(), 'fetch')
    await Promise.resolve(); await Promise.resolve(); scopes[0].stop()
    wait.resolve(response(pending, preparedFixture())); await work
    expect(debug.phase.value).toBe('idle'); expect(debug.prepared.value).toBeNull()
  })
  it('execute 401 does not refresh, replay, clear storage or navigate; requires prepare again', async () => {
    let calls = 0
    request.defaults.adapter = async config => { calls++; if (calls === 1) return response(config, preparedFixture()); throw failure(config, 401) }
    const replay = vi.spyOn(axios, 'request')
    const debug = setup(); await debug.prepare(debugDraft(), 'fetch'); await debug.execute([], {})
    expect(calls).toBe(2); expect(auth.refresh).not.toHaveBeenCalled(); expect(replay).not.toHaveBeenCalled()
    expect(auth.clear).not.toHaveBeenCalled(); expect(auth.replace).not.toHaveBeenCalled()
    expect(debug.prepared.value).toBeNull(); expect(debug.phase.value).toBe('idle')
    replay.mockRestore()
  })
  it.each([500, 0, 'timeout'])('delivery failure %s is not_received and never retried', async status => {
    let calls = 0
    request.defaults.adapter = async config => { calls++; if (calls === 1) return response(config, preparedFixture()); throw typeof status === 'number' && status ? failure(config, status) : new AxiosError('lost', status === 'timeout' ? 'ECONNABORTED' : 'ERR_NETWORK', config) }
    const debug = setup(); await debug.prepare(debugDraft(), 'fetch'); await debug.execute([], {})
    expect(calls).toBe(2); expect(debug.phase.value).toBe('not_received'); expect(debug.result.value).toBeNull()
  })
  it('422 keeps field location and ready state; delayed global notification dies on invalidate', async () => {
    vi.useFakeTimers(); let calls = 0
    request.defaults.adapter = async config => { calls++; if (calls === 1) return response(config, preparedFixture()); throw failure(config, 422, 'already exists') }
    const debug = setup(); await debug.prepare(debugDraft(), 'fetch'); await debug.execute([], {})
    expect(debug.phase.value).toBe('ready'); expect(debug.fieldIssues.value[0].field).toBe('bindings/0/value')
    vi.mocked(ElMessage.error).mockClear(); debug.invalidate(); await vi.runAllTimersAsync()
    expect(ElMessage.error).not.toHaveBeenCalled()
  })
})

it.each(['success', 401, 422, 500, 'network'])('invalidated pending execute %s cannot restore results or global effects', async outcome => {
  let calls = 0; let pending!: InternalAxiosRequestConfig
  const wait = deferred<AxiosResponse>()
  request.defaults.adapter = async config => { calls++; if (calls === 1) return response(config, preparedFixture()); pending = config; return wait.promise }
  const debug = setup(); await debug.prepare(debugDraft(), 'fetch')
  const work = debug.execute([], {}); await Promise.resolve(); await Promise.resolve()
  debug.invalidate()
  if (outcome === 'success') wait.resolve(response(pending, resultFixture()))
  else wait.reject(typeof outcome === 'number' ? failure(pending, outcome) : new AxiosError('lost', 'ERR_NETWORK', pending))
  await work
  expect(calls).toBe(2); expect(debug.phase.value).toBe('idle'); expect(debug.result.value).toBeNull()
  expect(ElMessage.error).not.toHaveBeenCalled(); expect(auth.refresh).not.toHaveBeenCalled(); expect(auth.clear).not.toHaveBeenCalled(); expect(auth.replace).not.toHaveBeenCalled()
})
it('requires prepare after authorization failure and maps definition issues to the original node', async () => {
  request.defaults.adapter = async config => { throw new AxiosError('invalid', 'ERR_BAD_RESPONSE', config, {}, { ...response(config, null), status: 422, data: { code: 422, message: 'invalid', data: { metadata: { issues: [{ field: 'definition/nodes/0/inputs/payload', code: 'REF_INVALID', message: 'bad reference' }] } } } }) }
  const debug = setup(); await debug.prepare(debugDraft(), 'fetch')
  expect(debug.phase.value).toBe('idle'); expect(debug.fieldIssues.value[0]).toMatchObject({ nodeKey: 'fetch', field: 'definition/nodes/0/inputs/payload' })
})
it('active prepare 401 never refreshes or clears unrelated auth state', async () => {
  request.defaults.adapter = async config => { throw failure(config, 401) }
  const debug = setup(); await debug.prepare(debugDraft(), 'fetch')
  expect(debug.phase.value).toBe('idle'); expect(debug.prepared.value).toBeNull()
  expect(auth.refresh).not.toHaveBeenCalled(); expect(auth.clear).not.toHaveBeenCalled(); expect(auth.replace).not.toHaveBeenCalled()
  expect(ElMessage.error).toHaveBeenCalledWith(expect.stringContaining('重新准备'))
})
it('new generation keeps its own prepared snapshot when an older request resolves', async () => {
  const old = deferred<AxiosResponse>(); let pending!: InternalAxiosRequestConfig; let calls = 0
  request.defaults.adapter = async config => { calls++; if (calls === 1) { pending = config; return old.promise }; return response(config, { ...preparedFixture(), definition_hash: 'b'.repeat(64) }) }
  const debug = setup(); const work = debug.prepare(debugDraft(), 'fetch')
  await Promise.resolve(); await Promise.resolve(); debug.invalidate(); await debug.prepare(debugDraft(), 'fetch')
  old.resolve(response(pending, preparedFixture())); await work
  expect(debug.prepared.value?.definition_hash).toBe('b'.repeat(64)); expect(debug.phase.value).toBe('ready')
})

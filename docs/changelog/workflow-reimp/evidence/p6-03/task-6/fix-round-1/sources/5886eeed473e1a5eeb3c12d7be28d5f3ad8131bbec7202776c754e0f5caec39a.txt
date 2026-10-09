// @vitest-environment happy-dom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { effectScope, reactive } from 'vue'
import { flushPromises } from '@vue/test-utils'
import request from '@/utils/request'
import { exportWorkflowSnippet, prepareWorkflowSnippet } from '@/api/workflow'
import { getUserToken, setUserToken } from '@/utils/authStorage'
import { useWorkflowSnippet } from '@/composables/useWorkflowSnippet'
import { cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'
import { document, exported, prepared } from '../fixtures/snippet'

const mocks = vi.hoisted(() => ({ error: vi.fn(), reset: vi.fn(), refresh: vi.fn(), replace: vi.fn() }))
vi.mock('element-plus', () => ({ ElMessage: { error: mocks.error } }))
vi.mock('@/router', () => ({ default: { currentRoute: { value: { name: 'workflow-design' } }, replace: mocks.replace } }))
vi.mock('@/composables/useAuth', () => ({ refreshUserToken: mocks.refresh, resetAuthState: mocks.reset }))
const originalAdapter = request.defaults.adapter
const scopes: ReturnType<typeof effectScope>[] = []
beforeEach(() => { vi.clearAllMocks(); setUserToken('first') })
afterEach(() => { scopes.splice(0).forEach(scope => scope.stop()); request.defaults.adapter = originalAdapter; vi.unstubAllGlobals() })
function harness() {
  const capture = reactive({ definition: cloneWorkflow(richWorkflow), selectedNodeKeys: ['fetch'], canEdit: true, inputReady: true, anchor: { x: 100, y: 200 } })
  const applied: unknown[] = []
  const scope = effectScope(); scopes.push(scope)
  const snippet = scope.run(() => useWorkflowSnippet({ capture: () => capture, applyPatch: (patch, anchor) => { applied.push([structuredClone(patch), anchor]) } }))!
  return { capture, snippet, scope, applied }
}
function envelope(data: unknown, config: InternalAxiosRequestConfig) { return { config, status: 200, statusText: 'OK', headers: {}, data: JSON.stringify({ code: 200, message: 'ok', data }) } }
const changes = ['draft', 'layout', 'paste', 'binding', 'selection', 'permission', 'input', 'close', 'unmount', 'session'] as const

describe('snippet actual Axios lifecycle', () => {
  it.each(changes.flatMap(change => [200, 422, 401].map(status => [change, status] as const)))('stale %s callbacks with %i do not change draft or notify', async (change, status) => {
    const h = harness(); h.snippet.open('paste'); h.snippet.pasteText.value = JSON.stringify(document())
    let release!: () => void
    let config!: InternalAxiosRequestConfig
    request.defaults.adapter = c => { config = c; return new Promise((resolve, reject) => { release = () => status === 200 ? resolve(envelope(prepared(), c)) : reject(new AxiosError('late', undefined, c, undefined, { config: c, status, statusText: 'late', headers: {}, data: { code: status, message: 'already exists', data: null } })) }) }
    const before = JSON.stringify(h.capture.definition)
    const pending = h.snippet.prepare(); await flushPromises()
    if (change === 'draft') h.capture.definition.description = 'new draft'
    if (change === 'layout') h.capture.definition.ui_layout.nodes!.fetch.x = 999
    if (change === 'paste') h.snippet.pasteText.value = '{'
    if (change === 'binding') h.snippet.bindings.value = [{ source: ['input', 'query', 'text'], target: ['config', 'region'] }]
    if (change === 'selection') h.capture.selectedNodeKeys = ['body_a']
    if (change === 'permission') h.capture.canEdit = false
    if (change === 'input') h.capture.inputReady = false
    if (change === 'close') h.snippet.close()
    if (change === 'unmount') h.scope.stop()
    if (change === 'session') setUserToken('second')
    release(); await pending; await flushPromises()
    expect(h.snippet.prepared.value).toBeNull(); expect(h.applied).toEqual([])
    expect(mocks.error).not.toHaveBeenCalled(); expect(mocks.refresh).not.toHaveBeenCalled(); expect(getUserToken()).toBe(change === 'session' ? 'second' : 'first'); expect(mocks.replace).not.toHaveBeenCalled(); expect(mocks.reset).not.toHaveBeenCalled()
    if (change !== 'draft' && change !== 'layout') expect(JSON.stringify(h.capture.definition)).toBe(before)
    if (change !== 'session') expect(config.signal?.aborted).toBe(true)
  })
  it('uses full raw draft, explicit bindings, and consumes one preview only once', async () => {
    const h = harness(); const calls: InternalAxiosRequestConfig[] = []
    request.defaults.adapter = async config => { calls.push(config); return envelope(config.url?.endsWith('/prepare') ? prepared(calls.length > 1) : exported(), config) }
    h.snippet.open('paste'); h.snippet.pasteText.value = JSON.stringify(document()); await h.snippet.prepare()
    h.snippet.apply(); expect(h.applied).toEqual([])
    expect(h.snippet.bindings.value).toEqual([]) // same-name is never automatically bound
    h.snippet.bindings.value = [{ source: ['input', 'query', 'text'], target: ['input', 'query', 'text'] }]
    await h.snippet.prepare(); h.snippet.apply(); h.snippet.apply()
    expect(h.applied).toHaveLength(1)
    expect(JSON.parse(calls[1].data)).toEqual({ definition: h.capture.definition, snippet: document(), bindings: [{ source: ['input', 'query', 'text'], target: ['input', 'query', 'text'] }] })
    expect(calls.every(c => c.allowAuthReplay === false && c.signal !== undefined)).toBe(true)
    expect(h.capture.definition.nodes).toHaveLength(3)
  })
  it('exports current selection only, clipboard writes require explicit action and refusal keeps manual text', async () => {
    const h = harness(); const calls: InternalAxiosRequestConfig[] = []
    const write = vi.fn().mockRejectedValue(new Error('clipboard denied'))
    vi.stubGlobal('navigator', { clipboard: { writeText: write } })
    request.defaults.adapter = async config => { calls.push(config); return envelope(exported(), config) }
    h.snippet.open('copy'); await h.snippet.exportSelection()
    expect(write).not.toHaveBeenCalled()
    expect(JSON.parse(calls[0].data)).toEqual({ definition: h.capture.definition, node_keys: ['fetch'] })
    expect(h.snippet.exported.value?.expanded_node_keys).toEqual(['fetch', 'loop_a', 'body_a'])
    await h.snippet.copyJson()
    expect(write).toHaveBeenCalledWith(h.snippet.copyText.value)
    expect(h.snippet.manualCopy.value).toBe(true)
    expect(JSON.parse(h.snippet.copyText.value).nodes[0].outputs[0]).not.toHaveProperty('default')
    h.snippet.close(); expect(h.snippet.copyText.value).toBe(''); expect(h.snippet.pasteText.value).toBe(''); expect(h.snippet.bindings.value).toEqual([])
  })
  it.each(['invalid', 'forbidden', 'empty'] as const)('does not request %s input', async kind => {
    const h = harness(); const calls: unknown[] = []
    request.defaults.adapter = async config => { calls.push(config); return envelope(exported(), config) }
    if (kind === 'invalid') h.capture.inputReady = false
    if (kind === 'forbidden') h.capture.canEdit = false
    if (kind === 'empty') h.capture.selectedNodeKeys = []
    h.snippet.open('copy'); await h.snippet.exportSelection()
    expect(calls).toEqual([])
  })
  it('keeps the current preview unusable after layout change even without any server-hash comparison', async () => {
    const h = harness(); request.defaults.adapter = async config => envelope(prepared(), config)
    h.snippet.open('paste'); h.snippet.pasteText.value = JSON.stringify(document()); await h.snippet.prepare()
    h.capture.anchor.x = 800; h.snippet.apply()
    expect(h.applied).toHaveLength(0)
  })
  it('rejects unsafe backend integer wire instead of silently changing config', async () => {
    const h = harness(); request.defaults.adapter = async config => {
      const r = envelope(exported(), config); r.data = r.data.replace('"count":2', '"count":9007199254740993'); return r
    }
    h.snippet.open('copy'); await h.snippet.exportSelection()
    expect(h.snippet.exported.value).toBeNull(); expect(h.snippet.copyText.value).toBe('')
    expect(h.snippet.error.value).toContain('浏览器不支持'); expect(h.capture.definition).toEqual(richWorkflow)
  })
  it('session predicate also suppresses the delayed duplicate-name 422 message', async () => {
    vi.useFakeTimers()
    try {
      const h = harness()
      request.defaults.adapter = async config => { throw new AxiosError('conflict', undefined, config, undefined, { config, status: 422, statusText: '', headers: {}, data: { code: 422, message: 'already exists', data: null } }) }
      h.snippet.open('copy'); await h.snippet.exportSelection()
      expect(mocks.error).toHaveBeenCalledTimes(1)
      setUserToken('second'); await vi.advanceTimersByTimeAsync(250)
      expect(mocks.error).toHaveBeenCalledTimes(1); expect(getUserToken()).toBe('second'); expect(mocks.replace).not.toHaveBeenCalled()
    } finally { vi.useRealTimers() }
  })
  it.each([200, 422, 401])('predicate exceptions fail closed before %i side effects', async status => {
    request.defaults.adapter = async config => {
      if (status === 200) return envelope({ ok: true }, config)
      throw new AxiosError('late', undefined, config, undefined, { config, status, statusText: '', headers: {}, data: { code: status, message: 'already exists', data: null } })
    }
    await expect(request.get('/offline', { isCurrent: () => { throw new Error('invalidated getter') } })).rejects.toBeTruthy()
    expect(mocks.error).not.toHaveBeenCalled(); expect(mocks.refresh).not.toHaveBeenCalled(); expect(mocks.replace).not.toHaveBeenCalled()
  })
  it('current request errors remain located; 401 never refreshes or executes automatically', async () => {
    const h = harness(); request.defaults.adapter = async config => { throw new AxiosError('unauthorized', undefined, config, undefined, { config, status: 401, statusText: '', headers: {}, data: { code: 401, message: 'expired', data: null } }) }
    h.snippet.open('copy'); await h.snippet.exportSelection()
    expect(h.snippet.error.value).toBeTruthy(); expect(mocks.error).toHaveBeenCalledWith(expect.stringContaining('重新预览片段')); expect(mocks.refresh).not.toHaveBeenCalled(); expect(h.applied).toEqual([])
  })
})

const rawFailures = [
  ['unsafe integer', '{"code":200,"message":"ok","data":{"unsafe":9007199254740993}}', /浏览器不支持/],
  ['duplicate key', '{"code":200,"message":"ok","data":{"x":1,"x":2}}', /重复键/],
  ['invalid Unicode', '{"code":200,"message":"ok","data":{"x":"\\ud800"}}', /非法 Unicode/],
  ['syntax', '{"code":200,', /JSON|position|Unexpected|Expected/i],
] as const
const parserChanges = ['current', 'already-aborted', 'already-token', 'after-transform-abort', 'after-transform-token'] as const

describe('actual Axios parser failure currentness intersection', () => {
  it.each(rawFailures.flatMap(([label, raw, message]) => parserChanges.flatMap(change => ['export', 'prepare'].map(endpoint => [label, raw, message, change, endpoint] as const))))('%s / %s parser rejection remains currentness-guarded', async (_label, raw, message, change, endpoint) => {
    const controller = new AbortController(); const order: string[] = []
    let dispatched!: InternalAxiosRequestConfig
    request.defaults.adapter = config => {
      dispatched = config
      const transform = Array.isArray(config.transformResponse) ? config.transformResponse[0] : config.transformResponse!
      config.transformResponse = [function(data, headers, status) { order.push('parse'); return transform.call(this, data, headers, status) }]
      if (change === 'already-aborted') controller.abort()
      if (change === 'already-token') setUserToken('second')
      if (change.startsWith('after-transform')) queueMicrotask(() => queueMicrotask(() => {
        order.push('invalidate')
        if (change === 'after-transform-abort') controller.abort(); else setUserToken('second')
      }))
      return Promise.resolve({ config, status: 200, statusText: 'OK', headers: {}, data: raw })
    }
    const definition = cloneWorkflow(richWorkflow); const before = JSON.stringify(definition)
    let failure: unknown
    try {
      if (endpoint === 'export') await exportWorkflowSnippet('rich', definition, ['fetch'], controller.signal)
      else await prepareWorkflowSnippet('rich', definition, document(), [], controller.signal)
    } catch (reason) { failure = reason; order.push('rejected') }
    expect(failure).toBeInstanceOf(Error); expect(JSON.stringify(definition)).toBe(before)
    if (change === 'current') { expect((failure as Error).message).toMatch(message); expect(mocks.error).toHaveBeenCalledTimes(1) }
    else expect(mocks.error).not.toHaveBeenCalled()
    if (change.startsWith('after-transform')) {
      expect(order).toEqual(['parse', 'invalidate', 'rejected'])
      expect((failure as AxiosError).config).toBe(dispatched)
      expect((failure as AxiosError).config?.signal).toBe(controller.signal)
      expect((failure as AxiosError).config?.isCurrent?.()).toBe(change !== 'after-transform-token')
    }
    expect(mocks.refresh).not.toHaveBeenCalled(); expect(mocks.reset).not.toHaveBeenCalled(); expect(mocks.replace).not.toHaveBeenCalled()
    expect(getUserToken()).toBe(change.includes('token') ? 'second' : 'first')
  })
  it('keeps ordinary configless request errors visible with unchanged generic wording', async () => {
    request.defaults.adapter = async config => ({ config, status: 200, statusText: 'OK', headers: {}, data: '{}' })
    await expect(request.get('/offline', { transformResponse: [() => { throw new Error('ordinary parser error') }] })).rejects.toThrow('ordinary parser error')
    expect(mocks.error).toHaveBeenCalledExactlyOnceWith('请求失败'); expect(mocks.refresh).not.toHaveBeenCalled()
  })
})

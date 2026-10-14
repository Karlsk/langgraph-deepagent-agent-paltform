// @vitest-environment happy-dom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import type { Component } from 'vue'
import { AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { ElMessage } from 'element-plus'
import request from '@/utils/request'
import NodeDebugPanel from '@/views/workflow/panel/NodeDebugPanel.vue'
import { debugDraft, preparedFixture, resultFixture, deferred } from '../fixtures/node-debug'

vi.mock('element-plus', () => ({ ElMessage: { error: vi.fn() } }))
vi.mock('@/utils/authStorage', () => ({ getUserToken: () => 'access', clearAuth: vi.fn() }))
vi.mock('@/composables/useAuth', () => ({ refreshUserToken: vi.fn(), resetAuthState: vi.fn() }))
vi.mock('@/router', () => ({ default: { currentRoute: { value: { name: 'workflow-design' } }, replace: vi.fn() } }))
const wrappers: VueWrapper[] = []
let calls: InternalAxiosRequestConfig[]
let prepare: ReturnType<typeof preparedFixture>
let result: ReturnType<typeof resultFixture>
function panel(props = {}) { const w = mount(NodeDebugPanel as Component, { attachTo: document.body, props: { definition: debugDraft(), nodeKey: 'fetch', canEdit: true, draftInvalid: false, ...props } }); wrappers.push(w); return w }
async function ready(w: VueWrapper) { await w.get('[data-testid="debug-prepare"]').trigger('click'); await flushPromises() }
async function execute(w: VueWrapper) { await w.get('[data-testid="debug-binding-0"]').setValue('{"text":"hi"}'); await w.get('[data-testid="debug-execute"]').trigger('click'); await flushPromises() }
beforeEach(() => {
  vi.clearAllMocks(); calls = []; prepare = preparedFixture(); result = resultFixture()
  request.defaults.adapter = async config => { calls.push(config); return { config, status: 200, statusText: 'OK', headers: {}, data: { code: 200, message: 'ok', data: config.url?.endsWith('/prepare') ? prepare : result } } }
})
afterEach(() => { wrappers.splice(0).forEach(w => w.unmount()); vi.restoreAllMocks() })

describe('mounted temporary debug panel through actual Axios', () => {
  it('renders uses/types/default-null, deduplicates parent binding and renders safe output/duration', async () => {
    const storage = vi.spyOn(Storage.prototype, 'setItem'); const remove = vi.spyOn(Storage.prototype, 'removeItem'); const clear = vi.spyOn(Storage.prototype, 'clear'); const w = panel(); await ready(w)
    expect(w.text()).toContain('nodes/0/inputs/payload'); expect(w.text()).toContain('object'); expect(w.text()).toContain('默认值：null'); expect(w.text()).toContain('无默认值')
    expect(w.findAll('[data-testid^="debug-binding-"]')).toHaveLength(2)
    await execute(w)
    const body = JSON.parse(calls[1].data)
    expect(body.bindings).toEqual([{ path: ['input', 'query'], value: { text: 'hi' } }])
    expect(body.definition.nodes[0].config.sandboxed).toBe(true)
    expect(w.text()).toContain('42'); expect(w.text()).toContain('<script>alert(1)</script>'); expect(w.find('script').exists()).toBe(false)
    expect(w.findAll('[data-testid="debug-node"]')).toHaveLength(1)
    expect(calls.map(c => c.url)).toEqual(['/workflows/rich/nodes/fetch/debug/prepare', '/workflows/rich/nodes/fetch/debug'])
    expect(storage).not.toHaveBeenCalled(); expect(remove).not.toHaveBeenCalled(); expect(clear).not.toHaveBeenCalled()
  })
  it('rejects invalid JSON/object shape before execute, then shows backend 422 exact locator', async () => {
    const w = panel(); await ready(w)
    for (const invalid of ['{', '[]', '{"text":false}', '1e999']) {
      await w.get('[data-testid="debug-binding-0"]').setValue(invalid)
      await w.get('[data-testid="debug-execute"]').trigger('click'); await flushPromises()
      expect(calls).toHaveLength(1); expect(w.get('[data-testid="debug-errors"]').text()).toContain('bindings/0/value')
    }
    request.defaults.adapter = async config => { calls.push(config); throw new AxiosError('invalid', 'ERR_BAD_RESPONSE', config, {}, { config, status: 422, statusText: '', headers: {}, data: { code: 422, message: 'invalid', data: { metadata: { issues: [{ field: 'bindings/0/value', message: '服务端字段错误', code: 'DEBUG_INPUT_INVALID' }] } } } }) }
    await execute(w); expect(w.text()).toContain('服务端字段错误'); expect(w.text()).toContain('bindings/0/value')
  })
  it('distinguishes explicit null sample from omitted optional default', async () => {
    const w = panel(); await ready(w)
    await w.get('[data-testid="debug-binding-1"]').setValue('null'); await execute(w)
    expect(JSON.parse(calls[1].data).bindings[1]).toEqual({ path: ['input', 'optional'], value: null })
  })
  it('shows diagnostic partials, incomplete process, running records and projection omissions without fake success', async () => {
    result.status = 'failed'; result.failure_reason = 'TIMEOUT'; result.diagnostic_outputs = { partial: 'diagnostic' }; result.error = 'deadline'; result.result_omitted = true
    result.process_incomplete = true; result.process_reasons = ['record_limit', 'byte_limit', 'recorder_error']; result.nodes[0].status = 'running'
    result.projection_issues = [{ kind: 'text_truncated', path: ['nodes', '0', 'outputs'] }, { kind: 'payload_omitted', path: ['outputs'] }, { kind: 'non_json_value', path: ['outputs', 'x'] }]
    const w = panel(); await ready(w); await execute(w)
    for (const text of ['失败', '诊断', '过程不完整', '输出已省略', '文本已截断', '非 JSON 值已省略', 'running', 'TIMEOUT']) expect(w.text()).toContain(text)
  })
  it('shows child runs linked by actual parent and preserves duplicate node activations', async () => {
    result.runs.push({ ...result.runs[0], run_id: 'child', workflow_id: 'childflow', parent_run_id: 'r1' as never, parent_node_key: 'fetch' as never, base_version: 2 })
    result.nodes[0].sub_run_id = 'child'
    result.nodes.push({ ...result.nodes[0], run_id: 'child', execution_id: 'e2', iteration_index: 1 }, { ...result.nodes[0], run_id: 'child', execution_id: 'e3', iteration_index: 2 })
    const w = panel(); await ready(w); await execute(w)
    expect(w.findAll('[data-testid="debug-run"]')).toHaveLength(2); expect(w.findAll('[data-testid="debug-node"]')).toHaveLength(3)
    expect(w.text()).toContain('r1 / Shared'); expect(w.text()).toContain('childflow')
  })
  it('provides only relevant simulated loop/history inputs and validates them before request', async () => {
    Object.assign(prepare, { loop_context: { loop_key: 'loop_a', mode: 'foreach', index_default: 0, item_required: true } })
    prepare.requirements.push({ ...prepare.requirements[0], path: ['sys', 'history_text'], binding_path: null as never, source: 'context' as never, type: 'list', fields: null as never })
    const w = panel(); await ready(w)
    await w.get('[data-testid="debug-binding-0"]').setValue('{"text":"hi"}')
    await w.get('[data-testid="debug-index"]').setValue('-1'); await w.get('[data-testid="debug-execute"]').trigger('click'); expect(calls).toHaveLength(1)
    await w.get('[data-testid="debug-index"]').setValue('2'); await w.get('[data-testid="debug-item"]').setValue('null'); await w.get('[data-testid="debug-history"]').setValue('[{"role":"system","content":"bad"}]')
    await w.get('[data-testid="debug-execute"]').trigger('click'); expect(calls).toHaveLength(1)
    await w.get('[data-testid="debug-history"]').setValue('[{"role":["user"],"content":"prior"}]')
    await w.get('[data-testid="debug-execute"]').trigger('click'); await flushPromises(); expect(calls).toHaveLength(1)
    await w.get('[data-testid="debug-history"]').setValue('[{"role":"user","content":"prior"}]'); await w.get('[data-testid="debug-execute"]').trigger('click'); await flushPromises()
    expect(JSON.parse(calls[1].data).context).toEqual({ iteration_index: 2, iteration_item: null, history: [{ role: 'user', content: 'prior' }] })
  })
  it.each(['loop', 'future_plugin'])('does not prepare unsupported %s and shows scope guidance', async type => {
    const definition = debugDraft(); definition.nodes[0].type = type
    const w = panel({ definition }); expect(w.text()).toContain(type === 'loop' ? '完整 task' : '不支持'); expect(w.get('[data-testid="debug-prepare"]').attributes('disabled')).toBeDefined(); expect(calls).toHaveLength(0)
  })
  it.each([{ canEdit: false }, { draftInvalid: true }])('blocks unavailable permissions/drafts %j', async props => { const w = panel(props); await w.get('[data-testid="debug-prepare"]').trigger('click'); expect(calls).toHaveLength(0) })
  it('clears prepared samples on draft change and ignores late execution after close', async () => {
    const w = panel(); await ready(w); await w.setProps({ draftInvalid: true }); expect(w.find('[data-testid="debug-execute"]').exists()).toBe(false)
    await w.setProps({ draftInvalid: false }); await ready(w)
    const wait = deferred<never>(); request.defaults.adapter = async config => { calls.push(config); return wait.promise }
    await execute(w); await w.get('[data-testid="debug-close"]').trigger('click')
    wait.reject(new AxiosError('late', 'ERR_NETWORK', calls.at(-1))); await flushPromises()
    expect(w.emitted('close')).toHaveLength(1); expect(w.text()).not.toContain('结果未收到'); expect(ElMessage.error).not.toHaveBeenCalled()
  })
  it('distinguishes undelivered response from a failed business outcome', async () => {
    const w = panel(); await ready(w); request.defaults.adapter = async config => { throw new AxiosError('network lost', 'ERR_NETWORK', config) }
    await execute(w); expect(w.text()).toContain('结果未收到'); expect(w.text()).toContain('不代表服务端已取消'); expect(w.find('[data-testid="debug-result"]').exists()).toBe(false)
  })
})

it('backend binding locator focuses the submitted sample after omitted defaults, without emitting a Designer selection', async () => {
  prepare.requirements = [prepare.requirements[2], prepare.requirements[0], prepare.requirements[1]]
  const w = panel(); await ready(w)
  await w.get('[data-testid="debug-binding-1"]').setValue('{"text":"keep me"}')
  request.defaults.adapter = async config => { throw new AxiosError('invalid', 'ERR_BAD_RESPONSE', config, {}, { config, status: 422, statusText: '', headers: {}, data: { code: 422, message: 'invalid', data: { metadata: { issues: [{ field: 'bindings/0/value/text', message: 'sample rejected', code: 'DEBUG_INPUT_INVALID' }] } } } }) }
  await w.get('[data-testid="debug-execute"]').trigger('click'); await flushPromises()
  await w.get('[data-testid="debug-errors"] button').trigger('click')
  expect(w.emitted('issue')).toBeUndefined()
  expect(w.get('[data-testid="debug-binding-1"]').element).toBe(document.activeElement)
  expect((w.get('[data-testid="debug-binding-1"]').element as HTMLTextAreaElement).value).toBe('{"text":"keep me"}')
  expect(w.find('[data-testid="debug-execute"]').exists()).toBe(true)
})
it('backend context locator focuses simulation input and only definition issues emit Designer location', async () => {
  Object.assign(prepare, { loop_context: { loop_key: 'loop_a', mode: 'foreach', index_default: 0, item_required: true } })
  const w = panel(); await ready(w)
  await w.get('[data-testid="debug-item"]').setValue('null')
  request.defaults.adapter = async config => { throw new AxiosError('invalid', 'ERR_BAD_RESPONSE', config, {}, { config, status: 422, statusText: '', headers: {}, data: { code: 422, message: 'invalid', data: { metadata: { issues: [{ field: 'context/iteration_item', message: 'bad item', code: 'DEBUG_INPUT_INVALID' }, { field: 'definition/nodes/0/inputs/payload', message: 'bad ref', code: 'REF_INVALID' }] } } } }) }
  await execute(w)
  await w.findAll('[data-testid="debug-errors"] button')[0].trigger('click')
  expect(w.get('[data-testid="debug-item"]').element).toBe(document.activeElement); expect(w.emitted('issue')).toBeUndefined()
  await w.findAll('[data-testid="debug-errors"] button')[1].trigger('click')
  expect(w.emitted('issue')?.[0]?.[0]).toMatchObject({ nodeKey: 'fetch', field: 'definition/nodes/0/inputs/payload' })
})

it('formal output prepares and executes through the existing request-only debug panel', async () => {
  const definition = debugDraft()
  definition.nodes[0] = { ...definition.nodes[0], type: 'output', config: {}, inputs: { report: { ref: ['input', 'query', 'text'] } }, outputs: [{ key: 'report', type: 'str', required: true, description: '' }] }
  prepare.definition = definition
  prepare.node_type = 'output'
  Object.assign(result, { node_type: 'output', outputs: { report: 'hi' } })
  result.nodes[0].node_type = 'output'
  const w = panel({ definition })
  expect(w.get('[data-testid="debug-prepare"]').attributes('disabled')).toBeUndefined()
  await ready(w)
  await execute(w)
  expect(calls.map(call => call.url)).toEqual(['/workflows/rich/nodes/fetch/debug/prepare', '/workflows/rich/nodes/fetch/debug'])
  expect(JSON.parse(calls[1].data).definition.nodes[0]).toEqual(definition.nodes[0])
  expect(w.text()).toContain('report')
})

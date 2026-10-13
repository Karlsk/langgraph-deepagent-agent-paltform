// @vitest-environment happy-dom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { VueFlow, type VueFlowStore } from '@vue-flow/core'
import { nextTick, type Component } from 'vue'
import { AxiosError, type InternalAxiosRequestConfig } from 'axios'
import request from '@/utils/request'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'
import WorkflowCanvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
import WorkflowActionsV2 from '@/views/workflow/WorkflowActionsV2.vue'
import WorkflowRunOverlay from '@/views/workflow/canvas/WorkflowRunOverlay.vue'
import { preparedFixture as debugPrepared } from '../fixtures/node-debug'
import { useWorkflowCapabilities } from '@/composables/useWorkflowCapabilities'
import { cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'
import { document as snippetDocument, exported, prepared } from '../fixtures/snippet'
const mocks = vi.hoisted(() => ({ error: vi.fn(), confirm: vi.fn(), route: { name: 'workflow-design', params: { workflowId: 'rich' } } }))
vi.mock('element-plus', () => ({ ElMessage: { error: mocks.error }, ElMessageBox: { confirm: mocks.confirm } }))
vi.mock('@/utils/authStorage', () => ({ getUserToken: () => 'offline', clearAuth: vi.fn() }))
vi.mock('@/composables/useAuth', () => ({ refreshUserToken: vi.fn(), resetAuthState: vi.fn() }))
let route: typeof mocks.route
vi.mock('vue-router', async () => { const { reactive } = await import('vue'); const r = reactive(mocks.route); return { useRoute: () => r, useRouter: () => ({ replace: vi.fn() }), onBeforeRouteLeave: vi.fn(), onBeforeRouteUpdate: vi.fn() } })
import { useRoute } from 'vue-router'
const adapter = request.defaults.adapter
const wrappers: VueWrapper[] = []
let style: HTMLStyleElement
const calls: InternalAxiosRequestConfig[] = []
function size(el: HTMLElement) { return el.classList.contains('vue-flow__node') ? { width: 100, height: 60 } : { width: 800, height: 600 } }
class LayoutObserver {
  constructor(private callback: ResizeObserverCallback) {}
  observe(el: HTMLElement) { const { width, height } = size(el); const sizes = [{ inlineSize: width, blockSize: height }]; queueMicrotask(() => this.callback([{ target: el, contentRect: el.getBoundingClientRect(), borderBoxSize: sizes, contentBoxSize: sizes, devicePixelContentBoxSize: sizes }], this as unknown as ResizeObserver)) }
  unobserve() {}; disconnect() {}
}
beforeEach(() => {
  vi.clearAllMocks(); calls.length = 0; style = window.document.createElement('style'); style.textContent = '.vue-flow__pane { z-index: 1; }'; window.document.head.append(style); route = useRoute() as unknown as typeof mocks.route; Object.assign(route, { name: 'workflow-design', params: { workflowId: 'rich' } })
  vi.stubGlobal('ResizeObserver', LayoutObserver)
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function(this: HTMLElement) { const { width, height } = size(this); return { x: 0, y: 0, left: 0, top: 0, right: width, bottom: height, width, height, toJSON: () => ({}) } as DOMRect })
  for (const name of ['offsetWidth', 'offsetHeight'] as const) vi.spyOn(HTMLElement.prototype, name, 'get').mockImplementation(function(this: HTMLElement) { return size(this)[name === 'offsetWidth' ? 'width' : 'height'] })
  request.defaults.adapter = async config => {
    calls.push(config)
    const data = config.url?.endsWith('/capabilities') ? { can_edit: true } : config.url?.endsWith('/snippet/prepare') ? prepared(JSON.parse(config.data).bindings.length > 0) : config.url?.endsWith('/snippet') ? exported() : config.url?.endsWith('/versions') ? { items: [], total: 0 } : config.url === '/workflows' || config.url?.startsWith('/apps') || config.url?.includes('providers') ? [] : cloneWorkflow(richWorkflow)
    return { config, status: 200, statusText: 'OK', headers: {}, data: JSON.stringify({ code: 200, message: 'ok', data }) }
  }
})
afterEach(() => { wrappers.splice(0).forEach(w => w.unmount()); request.defaults.adapter = adapter; vi.restoreAllMocks(); vi.unstubAllGlobals(); style.remove() })
async function mounted() { const w = mount(WorkflowDesignerView as Component, { attachTo: document.body, global: { stubs: { 'el-form': true, 'el-form-item': true, 'el-select': true, 'el-option': true, 'el-option-group': true, 'el-input-number': true, 'el-input': true, 'el-dialog': { props: ['modelValue'], template: '<section v-if="modelValue"><slot/><slot name="footer"/></section>' } } } }); wrappers.push(w); await flushPromises(); await vi.waitFor(() => expect(w.findComponent(VueFlow).emitted('init')).toBeTruthy()); return w }
async function key(type: string, value: string) { document.dispatchEvent(new KeyboardEvent(type, { key: value, code: value === 'Control' ? 'ControlLeft' : 'ShiftLeft', ctrlKey: value === 'Control', shiftKey: value === 'Shift', bubbles: true })); await nextTick() }

describe('actual designer, VueFlow and Axios snippet flow', () => {
  it('modifier multiselection excludes END, stays separate from focus, and does not dirty DSL', async () => {
    const w = await mounted(); await w.get('[data-id="fetch"]').trigger('click')
    await key('keydown', 'Control'); await w.get('[data-id="loop_a"]').trigger('click', { ctrlKey: true }); await w.get('[data-id="__io_output__:auto:loop_a"]').trigger('click', { ctrlKey: true }); await key('keyup', 'Control')
    expect(w.text()).not.toContain('未保存'); expect(w.findComponent(WorkflowCanvas).emitted('selection-change')?.at(-1)?.[0]).toEqual(['fetch', 'loop_a'])
    await w.get('[data-testid="snippet-copy-button"]').trigger('click'); await w.get('[data-testid="snippet-export"]').trigger('click'); await flushPromises()
    const call = calls.find(c => c.url?.endsWith('/snippet'))!
    expect(JSON.parse(call.data).node_keys).toEqual(['fetch', 'loop_a'])
    expect(w.text()).toContain('body_a'); expect(w.text()).toContain('pin fixed')
    expect(JSON.parse(call.data).definition).toEqual(richWorkflow)
  })
  it('box selection leaves config focus and draft separate, real drag changes layout only', async () => {
    const w = await mounted(); await w.get('[data-id="body_a"]').trigger('click')
    await key('keydown', 'Shift'); const pane = w.get('.vue-flow__pane')
    await pane.trigger('pointerdown', { clientX: 0, clientY: 0, button: 0, pointerId: 1 }); await pane.trigger('pointermove', { clientX: 140, clientY: 90, button: 0, pointerId: 1 }); await pane.trigger('pointerup', { clientX: 140, clientY: 90, button: 0, pointerId: 1 }); await key('keyup', 'Shift')
    expect(w.get('[data-testid="node-key"]').element).toHaveProperty('value', 'body_a')
    expect(w.text()).not.toContain('未保存')
    const flow = w.findComponent(VueFlow)
    const store = flow.emitted('init')![0][0] as VueFlowStore
    store.nodeDragThreshold.value = 0; store.autoPanOnNodeDrag.value = false; await store.setViewport({ x: 0, y: 0, zoom: 1 }); await nextTick()
    const first = w.get('[data-id="fetch"]').element
    for (const [target, type, x, y] of [[first, 'mousedown', 30, 30], [window, 'mousemove', 90, 70], [window, 'mousemove', 120, 100], [window, 'mouseup', 120, 100]] as const) {
      target.dispatchEvent(new MouseEvent(type, { clientX: x, clientY: y, button: 0, buttons: type === 'mouseup' ? 0 : 1, bubbles: true, cancelable: true, view: window })); await nextTick()
    }
    await flushPromises()
    expect(flow.emitted('nodeDragStop')).toHaveLength(1)
    expect(w.text()).toContain('未保存')
    // happy-dom 在真实拖拽后会短暂吞掉派发的 click，多等一轮宏任务再点工具栏。
    await flushPromises(); await flushPromises()
    await w.get('[data-testid="snippet-copy-button"]').trigger('click'); await w.get('[data-testid="snippet-export"]').trigger('click'); await flushPromises()
    expect(JSON.parse(calls.find(c => c.url?.endsWith('/snippet'))!.data).definition.ui_layout.nodes.fetch).toEqual({ x: 100, y: 90 })
  })
  it.each(['meta', 'json', 'node-json', 'key', 'form', 'edge'] as const)('locks copy while %s has unsynchronized input', async kind => {
    const w = await mounted(); await w.get('[data-id="fetch"]').trigger('click')
    if (kind === 'meta') { await w.get('[data-id="fetch"]').trigger('click'); w.findComponent(WorkflowCanvas).vm.$emit('select-node', null); await flushPromises(); await w.get('[data-testid="properties-button"]').trigger('click'); await w.get('[data-testid="meta-config"]').setValue('{') }
    if (kind === 'json') { w.findComponent(WorkflowCanvas).vm.$emit('select-node', null); await flushPromises(); await w.get('[data-testid="workflow-json"]').setValue('{') }
    if (kind === 'node-json') await w.get('[data-testid="node-json"]').setValue('{')
    if (kind === 'key') await w.get('[data-testid="node-key"]').setValue('new_key')
    if (kind === 'form') { const panel = w.findComponent({ name: 'NodeConfigPanel' }); panel.vm.$emit('draft-validity', true); await nextTick() }
    if (kind === 'edge') { w.findComponent(WorkflowCanvas).vm.$emit('select-node', null); w.findComponent(WorkflowCanvas).vm.$emit('select-edge', 'v2-edge-0'); await nextTick() }
    expect(w.get('[data-testid="snippet-copy-button"]').attributes('disabled')).toBeDefined()
    expect(calls.filter(c => c.url?.endsWith('/snippet'))).toHaveLength(0)
  })
  it.each([200, 422, 401])('staged name input invalidates pending snippet %s before change commits', async status => {
    const w = await mounted(); await w.get('[data-id="fetch"]').trigger('click')
    const normal = request.defaults.adapter as (config: InternalAxiosRequestConfig) => Promise<any>
    let release!: () => void
    let pending!: InternalAxiosRequestConfig
    request.defaults.adapter = async config => {
      if (!config.url?.endsWith('/snippet')) return normal(config)
      pending = config
      return new Promise((resolve, reject) => { release = () => {
        const response = { config, status, statusText: 'late', headers: {}, data: JSON.stringify({ code: status, message: 'old', data: exported() }) }
        if (status === 200) resolve(response)
        else reject(new AxiosError('old', 'ERR_BAD_REQUEST', config, undefined, response))
      } })
    }
    await w.get('[data-testid="snippet-copy-button"]').trigger('click'); await w.get('[data-testid="snippet-export"]').trigger('click'); await flushPromises()
    const name = w.get('[data-testid="node-name"]'); (name.element as HTMLInputElement).value = 'staged name'; await name.trigger('input')
    expect(pending.signal?.aborted).toBe(true)
    expect(w.get('[data-testid="snippet-copy-button"]').attributes('disabled')).toBeDefined()
    release(); await flushPromises(); expect(mocks.error).not.toHaveBeenCalled(); expect(w.find('[data-testid="snippet-copy-text"]').exists()).toBe(false)
    await name.trigger('change'); expect(w.get('[data-testid="snippet-copy-button"]').attributes('disabled')).toBeUndefined()
    request.defaults.adapter = normal
    await w.get('[data-testid="snippet-copy-button"]').trigger('click'); await w.get('[data-testid="snippet-export"]').trigger('click'); await flushPromises()
    expect(JSON.parse(calls.filter(c => c.url?.endsWith('/snippet')).at(-1)!.data).definition.nodes.find((n: any) => n.key === 'fetch').name).toBe('staged name')
  })
  it('staged source input consumes a ready preview without clearing the source form', async () => {
    const w = await mounted(); await w.get('[data-id="fetch"]').trigger('click'); await w.get('[data-testid="snippet-paste-button"]').trigger('click')
    await w.get('[data-testid="snippet-paste-text"]').setValue(JSON.stringify(snippetDocument())); await w.get('[data-testid="snippet-prepare"]').trigger('click'); await flushPromises()
    await w.get('[data-testid="snippet-binding-0"]').setValue(JSON.stringify(['input', 'query', 'text'])); await w.get('[data-testid="snippet-prepare"]').trigger('click'); await flushPromises()
    expect(w.get('[data-testid="snippet-apply"]').attributes('disabled')).toBeUndefined()
    const name = w.get('[data-testid="node-name"]'); (name.element as HTMLInputElement).value = 'uncommitted'; await name.trigger('input')
    expect(w.find('[data-testid="snippet-apply"]').exists()).toBe(false); expect((name.element as HTMLInputElement).value).toBe('uncommitted')
    expect(w.get('[data-testid="snippet-paste-button"]').attributes('disabled')).toBeDefined(); expect(w.find('[data-id="copied"]').exists()).toBe(false)
    await name.trigger('change'); expect(w.get('[data-testid="snippet-paste-button"]').attributes('disabled')).toBeUndefined()
  })
  it('synchronous input edits and native select/checkbox changes do not strand snippet readiness', async () => {
    const w = await mounted(); await w.get('[data-testid="properties-button"]').trigger('click')
    await w.get('[data-testid="meta-max-cycles"]').setValue('12')
    expect(w.get('[data-testid="snippet-paste-button"]').attributes('disabled')).toBeUndefined()
    await w.get('[data-testid="meta-kind"]').setValue('chat'); await w.get('[data-testid="meta-memory-enabled"]').setValue(true)
    expect(w.get('[data-testid="snippet-paste-button"]').attributes('disabled')).toBeUndefined()
  })
  it('gates a staged meta name until change and prunes a disconnected node form', async () => {
    const w = await mounted(); await w.get('[data-testid="properties-button"]').trigger('click'); const metaName = w.findComponent({ name: 'WorkflowMetaPanelV2' }).findAll('input')[0]!;
    (metaName.element as HTMLInputElement).value = 'staged workflow'; await metaName.trigger('input')
    expect(w.get('[data-testid="snippet-paste-button"]').attributes('disabled')).toBeDefined(); expect((metaName.element as HTMLInputElement).value).toBe('staged workflow')
    await metaName.trigger('change'); expect(w.get('[data-testid="snippet-paste-button"]').attributes('disabled')).toBeUndefined()
    await w.get('[data-id="fetch"]').trigger('click'); const name = w.get('[data-testid="node-name"]');
    (name.element as HTMLInputElement).value = 'staged'; await name.trigger('input'); expect(w.get('[data-testid="snippet-paste-button"]').attributes('disabled')).toBeDefined()
    await w.get('[data-id="body_a"]').trigger('click'); await nextTick(); expect(w.get('[data-testid="snippet-paste-button"]').attributes('disabled')).toBeUndefined()
  })
  it('keeps a staged output declaration key visible until the normal change handler commits it', async () => {
    const w = await mounted(); await w.get('[data-id="fetch"]').trigger('click')
    const field = w.findComponent({ name: 'NodeConfigPanel' }).findAll('input').find(item => item.attributes('data-testid')?.startsWith('field-') && item.attributes('data-testid')?.endsWith('-key'))!
    const input = field.element as HTMLInputElement; input.value = 'staged_output'; await field.trigger('input')
    expect(input.value).toBe('staged_output'); expect(w.get('[data-testid="snippet-paste-button"]').attributes('disabled')).toBeDefined()
    await field.trigger('change'); expect(w.get('[data-testid="snippet-paste-button"]').attributes('disabled')).toBeUndefined()
    await w.get('[data-testid="snippet-copy-button"]').trigger('click'); await w.get('[data-testid="snippet-export"]').trigger('click'); await flushPromises()
    expect(JSON.parse(calls.filter(c => c.url?.endsWith('/snippet')).at(-1)!.data).definition.nodes.find((n: any) => n.key === 'fetch').outputs[0].key).toBe('staged_output')
  })
  it('unmounts closed panel metadata and rejects an old callback after close and reopen', async () => {
    const w = await mounted(); expect(w.findComponent({ name: 'WorkflowSnippetDialog' }).exists()).toBe(false)
    await w.get('[data-testid="snippet-paste-button"]').trigger('click'); await w.get('[data-testid="snippet-paste-text"]').setValue(JSON.stringify(snippetDocument())); await w.get('[data-testid="snippet-prepare"]').trigger('click'); await flushPromises()
    expect(w.find('[data-testid="snippet-binding-0"]').exists()).toBe(true); await w.get('[data-testid="snippet-close"]').trigger('click')
    expect(w.findComponent({ name: 'WorkflowSnippetDialog' }).exists()).toBe(false)
    await w.get('[data-testid="snippet-paste-button"]').trigger('click'); expect((w.get('[data-testid="snippet-paste-text"]').element as HTMLTextAreaElement).value).toBe(''); expect(w.find('[data-testid="snippet-binding-0"]').exists()).toBe(false)
    await w.get('[data-testid="snippet-close"]').trigger('click'); await w.get('[data-id="fetch"]').trigger('click')
    const normal = request.defaults.adapter as (config: InternalAxiosRequestConfig) => Promise<any>
    let release!: () => void; let pending!: InternalAxiosRequestConfig
    request.defaults.adapter = async config => !config.url?.endsWith('/snippet') ? normal(config) : new Promise(resolve => { pending = config; release = () => resolve({ config, status: 200, statusText: 'old', headers: {}, data: JSON.stringify({ code: 200, message: 'old', data: exported() }) }) })
    await w.get('[data-testid="snippet-copy-button"]').trigger('click'); await w.get('[data-testid="snippet-export"]').trigger('click'); await flushPromises()
    await w.get('[data-testid="snippet-close"]').trigger('click'); expect(pending.signal?.aborted).toBe(true)
    await w.get('[data-testid="snippet-copy-button"]').trigger('click'); release(); await flushPromises(); expect(w.find('[data-testid="snippet-copy-text"]').exists()).toBe(false)
    request.defaults.adapter = normal; const write = vi.fn().mockRejectedValue(new Error('denied')); vi.stubGlobal('navigator', { clipboard: { writeText: write } })
    await w.get('[data-testid="snippet-export"]').trigger('click'); await flushPromises(); expect(write).not.toHaveBeenCalled()
    await w.get('[data-testid="snippet-copy-json"]').trigger('click'); await flushPromises(); expect(w.text()).toContain('手动复制'); expect(write).toHaveBeenCalledTimes(1)
  })
  it('same-name explicit binding produces a local append preserving entry and global fields', async () => {
    const w = await mounted(); await w.get('[data-testid="snippet-paste-button"]').trigger('click')
    await w.get('[data-testid="snippet-paste-text"]').setValue(JSON.stringify(snippetDocument())); await w.get('[data-testid="snippet-prepare"]').trigger('click'); await flushPromises()
    expect(w.get('[data-testid="snippet-apply"]').attributes('disabled')).toBeDefined()
    await w.get('[data-testid="snippet-binding-0"]').setValue(JSON.stringify(['input', 'query', 'text'])); await w.get('[data-testid="snippet-prepare"]').trigger('click'); await flushPromises()
    await w.get('[data-testid="snippet-apply"]').trigger('click'); await flushPromises()
    const applied = JSON.parse((w.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
    expect(applied.nodes).toHaveLength(4); expect(applied.entry_point).toBe('fetch'); expect(applied.secrets).toEqual(richWorkflow.secrets); expect(applied.edges).toEqual(richWorkflow.edges)
    expect(applied.ui_layout.nodes.copied).toMatchObject({ x: 400, y: 300, color: 'opaque' })
    expect(applied.nodes[3].outputs[0]).not.toHaveProperty('default'); expect(w.text()).toContain('未保存')
  })
  it('uses a panned and zoomed real viewport as the group anchor', async () => {
    const w = await mounted()
    const store = w.findComponent(VueFlow).emitted('init')![0][0] as VueFlowStore
    await store.setViewport({ x: 100, y: 50, zoom: 2 }); await nextTick()
    await w.get('[data-testid="snippet-paste-button"]').trigger('click')
    await w.get('[data-testid="snippet-paste-text"]').setValue(JSON.stringify(snippetDocument())); await w.get('[data-testid="snippet-prepare"]').trigger('click'); await flushPromises()
    await w.get('[data-testid="snippet-binding-0"]').setValue(JSON.stringify(['input', 'query', 'text'])); await w.get('[data-testid="snippet-prepare"]').trigger('click'); await flushPromises()
    await w.get('[data-testid="snippet-apply"]').trigger('click'); await flushPromises()
    const applied = JSON.parse((w.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
    expect(applied.ui_layout.nodes.copied).toEqual({ x: 150, y: 125, color: 'opaque' })
  })
  it('keeps old live and completed run identities and instances when appending a snippet', async () => {
    const w = await mounted()
    const instance = { instance_id: 'old:e1', execution_id: 'e1', run_id: 'old', node_key: 'fetch', node_type: 'llm', status: 'success', iteration_index: null, sub_run_id: null, canvas_key: 'fetch', parent_run_id: null, parent_node_key: null }
    w.findComponent(WorkflowActionsV2).vm.$emit('live', { instances: [instance], runId: 'old', workflowVersion: 7, active: false }); await nextTick()
    w.findComponent(WorkflowActionsV2).vm.$emit('executed', { run_id: 'old' }); await nextTick()
    w.findComponent(WorkflowRunOverlay).vm.$emit('loaded', [instance]); await nextTick()
    const before = w.findComponent(WorkflowRunOverlay).props()
    await w.get('[data-testid="snippet-paste-button"]').trigger('click')
    await w.get('[data-testid="snippet-paste-text"]').setValue(JSON.stringify(snippetDocument())); await w.get('[data-testid="snippet-prepare"]').trigger('click'); await flushPromises()
    await w.get('[data-testid="snippet-binding-0"]').setValue(JSON.stringify(['input', 'query', 'text'])); await w.get('[data-testid="snippet-prepare"]').trigger('click'); await flushPromises()
    await w.get('[data-testid="snippet-apply"]').trigger('click'); await flushPromises()
    expect(w.findComponent(WorkflowRunOverlay).props()).toEqual(before)
    expect(w.findComponent(WorkflowCanvas).props('executions')).toEqual([instance])
    expect(w.text()).toContain('old / e1')
  })
  it.each([200, 422])('keeps normal debug invalidation for a late %i preparation after snippet apply', async status => {
    const w = await mounted(); let release!: () => void; let debugConfig!: InternalAxiosRequestConfig
    const current = request.defaults.adapter as (config: InternalAxiosRequestConfig) => Promise<unknown>
    request.defaults.adapter = config => !config.url?.includes('/debug/prepare') ? current(config) as never : new Promise((resolve, reject) => { debugConfig = config; release = () => status === 200 ? resolve({ config, status: 200, statusText: '', headers: {}, data: { code: 200, message: 'ok', data: debugPrepared() } }) : reject(new AxiosError('late', undefined, config, undefined, { config, status, statusText: '', headers: {}, data: { code: status, message: 'late', data: null } })) })
    await w.get('[data-id="body_a"]').trigger('click'); await w.get('[data-testid="open-node-debug"]').trigger('click'); await w.get('[data-testid="debug-prepare"]').trigger('click'); await flushPromises()
    await w.get('[data-testid="snippet-paste-button"]').trigger('click')
    await w.get('[data-testid="snippet-paste-text"]').setValue(JSON.stringify(snippetDocument())); await w.get('[data-testid="snippet-prepare"]').trigger('click'); await flushPromises()
    await w.get('[data-testid="snippet-binding-0"]').setValue(JSON.stringify(['input', 'query', 'text'])); await w.get('[data-testid="snippet-prepare"]').trigger('click'); await flushPromises()
    await w.get('[data-testid="snippet-apply"]').trigger('click'); await flushPromises()
    expect(debugConfig.signal?.aborted).toBe(true); release(); await flushPromises()
    expect(w.find('[data-testid="node-debug-panel"]').exists()).toBe(true)
    expect(w.find('[data-testid="debug-execute"]').exists()).toBe(false); expect(w.find('[data-testid="debug-result"]').exists()).toBe(false)
    expect(mocks.error).not.toHaveBeenCalled()
  })
  it.each([200, 422, 401])('route switch invalidates late %i before shared request prompts', async status => {
    const w = await mounted(); let release!: () => void
    const current = request.defaults.adapter as (config: InternalAxiosRequestConfig) => Promise<unknown>
    request.defaults.adapter = config => !config.url?.endsWith('/snippet') ? current(config) as never : new Promise((resolve, reject) => { release = () => status === 200 ? resolve({ config, status: 200, statusText: '', headers: {}, data: { code: 200, message: 'ok', data: exported() } }) : reject(new AxiosError('late', undefined, config, undefined, { config, status, statusText: '', headers: {}, data: { code: status, message: 'late', data: null } })) })
    await w.get('[data-id="fetch"]').trigger('click'); await w.get('[data-testid="snippet-copy-button"]').trigger('click'); await w.get('[data-testid="snippet-export"]').trigger('click'); await flushPromises()
    route.params.workflowId = 'other'; await flushPromises(); release(); await flushPromises()
    expect(w.find('[data-testid="snippet-copy-text"]').exists()).toBe(false); expect(mocks.error).not.toHaveBeenCalled()
  })
  it('keeps authenticated management controls without a capability query', async () => {
    const w = await mounted(); await w.get('[data-id="fetch"]').trigger('click')
    await useWorkflowCapabilities().refresh(); await nextTick()
    expect(w.find('[data-testid="snippet-copy-button"]').exists()).toBe(true)
    expect(w.find('[data-testid="snippet-paste-button"]').exists()).toBe(true)
    expect(calls.some(config => config.url?.endsWith('/capabilities'))).toBe(false)
  })
})

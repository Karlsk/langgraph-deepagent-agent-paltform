// @vitest-environment happy-dom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { VueFlow } from '@vue-flow/core'
import { nextTick, type Component } from 'vue'
import type { InternalAxiosRequestConfig } from 'axios'
import request from '@/utils/request'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'
import { exportWorkflowSnippet, prepareWorkflowSnippet, runTask } from '@/api/workflow'
import type { WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import golden from '../fixtures/workflow-snippet.json'
const coordinator = vi.hoisted(() => ({ current: null as ReturnType<typeof import('@/composables/useWorkflowDesignerV2').useWorkflowDesignerV2> | null }))
vi.mock('@/composables/useWorkflowDesignerV2', async importOriginal => {
  const actual = await importOriginal<typeof import('@/composables/useWorkflowDesignerV2')>()
  return { ...actual, useWorkflowDesignerV2: () => { const state = actual.useWorkflowDesignerV2(); coordinator.current = state; return state } }
})
const mocks = vi.hoisted(() => ({ error: vi.fn(), route: { name: 'workflow-design', params: { workflowId: '' } } }))
vi.mock('element-plus', () => ({ ElMessage: { error: mocks.error }, ElMessageBox: { confirm: vi.fn() } }))
vi.mock('@/utils/authStorage', () => ({ getUserToken: () => 'offline', clearAuth: vi.fn() }))
vi.mock('@/composables/useAuth', () => ({ refreshUserToken: vi.fn(), resetAuthState: vi.fn() }))
vi.mock('vue-router', async () => { const { reactive } = await import('vue'); const r = reactive(mocks.route); return { useRoute: () => r, useRouter: () => ({ replace: vi.fn() }), onBeforeRouteLeave: vi.fn(), onBeforeRouteUpdate: vi.fn() } })
import { useRoute } from 'vue-router'
const originalAdapter = request.defaults.adapter
const wrappers: VueWrapper[] = []
const calls: InternalAxiosRequestConfig[] = []
let style: HTMLStyleElement
let selected: typeof golden.ordinary
let currentDefinition: unknown
function size(el: HTMLElement) { return el.classList.contains('vue-flow__node') ? { width: 100, height: 60 } : { width: 800, height: 600 } }
class LayoutObserver {
  constructor(private callback: ResizeObserverCallback) {}
  observe(el: HTMLElement) { const { width, height } = size(el); const sizes = [{ inlineSize: width, blockSize: height }]; queueMicrotask(() => this.callback([{ target: el, contentRect: el.getBoundingClientRect(), borderBoxSize: sizes, contentBoxSize: sizes, devicePixelContentBoxSize: sizes }], this as unknown as ResizeObserver)) }
  unobserve() {}; disconnect() {}
}

beforeEach(() => {
  vi.clearAllMocks(); calls.length = 0
  style = document.createElement('style'); style.textContent = '.vue-flow__pane { z-index: 1; }'; document.head.append(style)
  vi.stubGlobal('ResizeObserver', LayoutObserver)
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function(this: HTMLElement) { const { width, height } = size(this); return { x: 0, y: 0, left: 0, top: 0, right: width, bottom: height, width, height, toJSON: () => ({}) } as DOMRect })
  for (const name of ['offsetWidth', 'offsetHeight'] as const) vi.spyOn(HTMLElement.prototype, name, 'get').mockImplementation(function(this: HTMLElement) { return size(this)[name === 'offsetWidth' ? 'width' : 'height'] })
  request.defaults.adapter = async config => {
    calls.push(config)
    const raw = config.data ? JSON.parse(config.data) : null
    let envelope: unknown
    if (config.url?.endsWith('/capabilities')) envelope = { code: 200, message: 'success', data: { can_edit: true } }
    else if (config.url?.endsWith('/snippet/prepare')) {
      expect(raw.definition).toEqual(selected.target)
      expect(raw.snippet).toEqual(selected.export.data.snippet)
      envelope = !raw.bindings?.length && selected.bindings.length ? selected.missing : selected.prepare
    } else if (config.url?.endsWith('/snippet')) {
      expect(raw).toEqual({ definition: selected.source, node_keys: selected.selection })
      envelope = selected.export
    } else if (config.url === '/workflows/validate') { expect(raw).toEqual({ definition: selected.wired }); envelope = selected.validate }
    else if (config.method === 'put') { expect(raw).toEqual(selected.wired); envelope = selected.save; currentDefinition = selected.save.data }
    else if (config.url?.endsWith('/tasks')) { expect(raw).toEqual({}); envelope = selected.tasks }
    else if (config.url === '/workflows' || config.url?.includes('/runs') || config.url?.startsWith('/apps')) envelope = { code: 200, message: 'success', data: [] }
    else envelope = { code: 200, message: 'success', data: currentDefinition }
    return { config, status: 200, statusText: 'OK', headers: {}, data: JSON.stringify(envelope) }
  }
})
afterEach(() => { wrappers.splice(0).forEach(w => w.unmount()); request.defaults.adapter = originalAdapter; vi.restoreAllMocks(); vi.unstubAllGlobals(); style.remove() })
async function mounted(): Promise<VueWrapper> {
  const w = mount(WorkflowDesignerView as Component, { attachTo: document.body, global: { stubs: { 'el-form': true, 'el-form-item': true, 'el-select': true, 'el-option': true, 'el-option-group': true, 'el-input-number': true, 'el-input': true, 'el-dialog': { props: ['modelValue'], template: '<section v-if="modelValue"><slot/><slot name="footer"/></section>' } } } })
  wrappers.push(w); await flushPromises(); await vi.waitFor(() => expect(w.findComponent(VueFlow).emitted('init')).toBeTruthy()); return w
}
async function modifier(type: string): Promise<void> { document.dispatchEvent(new KeyboardEvent(type, { key: 'Control', code: 'ControlLeft', ctrlKey: type === 'keydown', bubbles: true })); await nextTick() }

describe('backend generated complete envelopes through actual Axios and mounted editor', () => {
  it('preserves absent/default null/nested/unknown static JSON over actual Axios and mounted application', async () => {
    const wire = golden.wire
    request.defaults.adapter = async config => ({ config, status: 200, statusText: 'OK', headers: {}, data: JSON.stringify(config.url?.endsWith('/snippet/prepare') ? wire.prepare : config.url?.endsWith('/snippet') ? wire.export : { code: 200, message: 'success', data: config.url?.endsWith('/capabilities') ? { can_edit: true } : wire.target }) })
    const exported = await exportWorkflowSnippet(wire.source.workflow_id, wire.source as unknown as WorkflowDefinitionV2DTO, wire.selection)
    expect(exported).toEqual(wire.export.data)
    const prepared = await prepareWorkflowSnippet(wire.target.workflow_id, wire.target as unknown as WorkflowDefinitionV2DTO, exported.snippet, [])
    expect(prepared).toEqual(wire.prepare.data)
    const route = useRoute() as unknown as typeof mocks.route; route.params.workflowId = wire.target.workflow_id
    const w = await mounted()
    await w.get('[data-testid="snippet-paste-button"]').trigger('click'); await w.get('[data-testid="snippet-paste-text"]').setValue(JSON.stringify(exported.snippet))
    await w.get('[data-testid="snippet-prepare"]').trigger('click'); await flushPromises(); await w.get('[data-testid="snippet-apply"]').trigger('click'); await flushPromises()
    const applied = JSON.parse(JSON.stringify(coordinator.current!.definition.value!))
    const node = applied.nodes.find((item: { key: string }) => item.key === 'fetch_copy')
    expect(node.outputs[0]).not.toHaveProperty('default'); expect(node.outputs[1]).toHaveProperty('default', null)
    expect(node.outputs[2].fields[0]).not.toHaveProperty('default'); expect(node.outputs[2].fields[1]).toHaveProperty('default', null)
    expect(node.outputs[2].fields[2].default).toBe('$${nodes.fetch.outputs.response}')
    expect(node.config).toEqual(wire.source.nodes[0]!.config)
  })
  it.each(['ordinary', 'loop', 'child'] as const)('%s selects, exports, explicitly binds, atomically applies, manually wires and formally runs', async name => {
    selected = golden[name] as unknown as typeof golden.ordinary
    currentDefinition = selected.source
    const route = useRoute() as unknown as typeof mocks.route
    route.params.workflowId = selected.source.workflow_id
    const w = await mounted()
    await w.get(`[data-id="${selected.selection[0]}"]`).trigger('click')
    if (selected.selection.length > 1) { await modifier('keydown'); for (const key of selected.selection.slice(1)) await w.get(`[data-id="${key}"]`).trigger('click', { ctrlKey: true }); await modifier('keyup') }
    await w.get('[data-testid="snippet-copy-button"]').trigger('click'); await w.get('[data-testid="snippet-export"]').trigger('click'); await flushPromises()
    const copied = (w.get('[data-testid="snippet-copy-text"]').element as HTMLTextAreaElement).value
    expect(JSON.parse(copied)).toEqual(selected.export.data.snippet)
    await w.get('[data-testid="snippet-close"]').trigger('click')
    currentDefinition = selected.target; route.params.workflowId = selected.target.workflow_id; await flushPromises()
    await w.get('[data-testid="snippet-paste-button"]').trigger('click'); await w.get('[data-testid="snippet-paste-text"]').setValue(copied)
    await w.get('[data-testid="snippet-prepare"]').trigger('click'); await flushPromises()
    if (selected.bindings.length) {
      expect(w.get('[data-testid="snippet-apply"]').attributes('disabled')).toBeDefined()
      for (let index = 0; index < selected.bindings.length; index++) await w.get(`[data-testid="snippet-binding-${index}"]`).setValue(JSON.stringify(selected.bindings[index]!.target))
      await w.get('[data-testid="snippet-prepare"]').trigger('click'); await flushPromises()
    }
    await w.get('[data-testid="snippet-apply"]').trigger('click'); await flushPromises()
    const applied = JSON.parse(JSON.stringify(coordinator.current!.definition.value!))
    expect(applied).toEqual(selected.applied)
    expect(applied.entry_point).toBe(selected.target.entry_point)
    expect(w.text()).toContain('未保存')
    // A real JSON editor edit supplies the external edges; prepare never manufactures them.
    await w.get('[data-testid="advanced-json-button"]').trigger('click'); await flushPromises(); await w.get('[data-testid="workflow-json"]').setValue(JSON.stringify(selected.wired)); await flushPromises(); await w.get('[data-testid="advanced-json-close"]').trigger('click'); await flushPromises()
    await w.get('[data-testid="preflight-button"]').trigger('click'); await flushPromises()
    await w.get('[data-testid="save-button"]').trigger('click'); await flushPromises()
    expect(calls.some(call => call.url === '/workflows/validate')).toBe(true)
    expect(calls.some(call => call.method === 'put')).toBe(true)
    const run = await runTask(selected.target.workflow_id, {})
    expect(run.outputs).toEqual(selected.tasks.data.outputs)
    expect(run.run_id).toBe('@formal_run_id')
  })
})

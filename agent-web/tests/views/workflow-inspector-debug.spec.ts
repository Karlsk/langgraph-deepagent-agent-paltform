// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { defineComponent, h, Teleport } from 'vue'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import Designer from '@/views/workflow/WorkflowDesignerView.vue'
import Canvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
import Workspace from '@/views/workflow/WorkflowWorkspace.vue'
import NodeDebugPanel from '@/views/workflow/panel/NodeDebugPanel.vue'
import { debugDraft, deferred, preparedFixture, resultFixture } from '../fixtures/node-debug'
import { cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'
import descriptors from '../fixtures/node-descriptors.json'
const api = vi.hoisted(() => ({ prepareNodeDebug: vi.fn(), executeNodeDebug: vi.fn(), getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), listNodeDescriptors: vi.fn(), publishWorkflow: vi.fn(), listWorkflowVersions: vi.fn() }))
const hooks = vi.hoisted(() => ({ leave: vi.fn(), update: vi.fn(), confirm: vi.fn(), replace: vi.fn() }))
const route = vi.hoisted(() => ({ name: 'workflow-design', params: { workflowId: 'rich' }, query: {} }))
vi.mock('@/api/workflow', () => api)
vi.mock('vue-router', () => ({ useRoute: () => route, useRouter: () => ({ replace: hooks.replace }), onBeforeRouteLeave: hooks.leave, onBeforeRouteUpdate: hooks.update }))
vi.mock('element-plus', () => ({ ElMessage: vi.fn(), ElMessageBox: { confirm: hooks.confirm } }))
vi.mock('@/views/workflow/canvas/WorkflowCanvas.vue', () => ({ default: { props: ['nodes', 'edges', 'readonly'], template: '<div data-testid="fake-canvas"><slot name="branches" /></div>' } }))
const Dialog = defineComponent({ inheritAttrs: false, props: ['modelValue'], emits: ['update:modelValue', 'closed'], setup(p, { slots, attrs }) { return () => h(Teleport, { to: 'body' }, h('section', { ...attrs, role: 'dialog', 'aria-hidden': !p.modelValue || undefined, style: { display: p.modelValue ? '' : 'none' } }, [slots.default?.(), slots.footer?.()])) } })
const wrappers: VueWrapper[] = []
beforeEach(() => { vi.clearAllMocks(); route.name = 'workflow-design'; route.params.workflowId = 'rich'; api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow)); api.listNodeDescriptors.mockResolvedValue(descriptors); api.validateWorkflow.mockImplementation(async ({ definition }) => ({ definition, catalog: {}, warnings: [] })); api.saveWorkflow.mockImplementation(async (_id, d) => ({ ...cloneWorkflow(d), version: 8 })); hooks.confirm.mockRejectedValue('cancel') })
afterEach(() => { wrappers.splice(0).forEach(w => w.unmount()); document.body.innerHTML = '' })
async function render() { const w = mount(Designer, { attachTo: document.body, global: { components: { ElDialog: Dialog } } }); wrappers.push(w); await flushPromises(); return w }

it('retains the same temporary debug request and sample while hiding or switching presentation', async () => {
 api.getWorkflow.mockResolvedValue(debugDraft()); api.prepareNodeDebug.mockResolvedValue(preparedFixture())
 const pending = deferred<ReturnType<typeof resultFixture>>(); api.executeNodeDebug.mockReturnValue(pending.promise)
 const w = await render(); const canvas = w.getComponent(Canvas)
 canvas.vm.$emit('select-node', 'fetch'); await flushPromises(); await w.get('[data-testid="open-node-debug"]').trigger('click'); await flushPromises()
 await w.get('[data-testid="debug-prepare"]').trigger('click'); await flushPromises(); await w.get('[data-testid="debug-binding-0"]').setValue('{"text":"keep"}')
 await w.get('[data-testid="debug-execute"]').trigger('click'); await flushPromises()
 const panel = w.getComponent(NodeDebugPanel).vm.$; const signal = api.executeNodeDebug.mock.calls[0][4] as AbortSignal
 w.getComponent(Workspace).vm.$emit('update:rightOpen', false); await flushPromises(); expect(signal.aborted).toBe(false)
 await w.get('[data-testid="properties-button"]').trigger('click'); await flushPromises()
 canvas.vm.$emit('select-node', 'fetch'); await flushPromises(); expect(w.getComponent(NodeDebugPanel).vm.$).toBe(panel)
 expect((w.get('[data-testid="debug-binding-0"]').element as HTMLTextAreaElement).value).toBe('{"text":"keep"}')
 pending.resolve(resultFixture()); await flushPromises(); expect(w.get('[data-testid="debug-result"]').text()).toContain('42')
 expect(w.get('[data-testid="debug-close"]').text()).toBe('停止接收')
 await w.get('[data-testid="debug-close"]').trigger('click'); await flushPromises(); expect(signal.aborted).toBe(true)
 expect(api.prepareNodeDebug).toHaveBeenCalledTimes(1); expect(api.executeNodeDebug).toHaveBeenCalledTimes(1)
})
it('keeps advanced node JSON raw text when its floating editor closes, then reopens its owner', async () => {
 const w = await render(); w.getComponent(Canvas).vm.$emit('select-node', 'fetch'); await flushPromises()
 expect(w.get('[data-testid="inspector-node"]').find('[data-testid="node-json"]').exists()).toBe(false)
 await w.get('[data-testid="node-advanced-json-button"]').trigger('click'); await flushPromises()
 const raw = document.querySelector<HTMLTextAreaElement>('[data-testid="node-json"]')!
 raw.value = '{ unfinished'; raw.dispatchEvent(new Event('input', { bubbles: true })); await flushPromises()
 document.querySelector<HTMLButtonElement>('[data-testid="node-advanced-json-close"]')!.click(); await flushPromises()
 expect(w.get('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
 await w.get('[data-testid="node-advanced-json-button"]').trigger('click'); await flushPromises()
 expect(document.querySelector<HTMLTextAreaElement>('[data-testid="node-json"]')!.value).toBe('{ unfinished')
})
it.each(['config/missing', 'inputs/0/default', 'inputs/0/type', 'features/memory/window'])('locates workflow issue %s in the visible property or IO form', async path => {
 const w = await render(); api.validateWorkflow.mockRejectedValueOnce({ response: { status: 422, data: { data: { metadata: { issues: [{ field: path, code: 'INVALID', message: 'fix here' }] } } } } })
 await w.get('[data-testid="preflight-button"]').trigger('click'); await flushPromises()
 await w.get('.designer-field-errors__item').trigger('click'); await flushPromises()
 const expected = path.startsWith('config') ? '[data-testid="meta-config"]' : path.startsWith('features') ? '[data-testid="meta-memory-window"]' : path.endsWith('type') ? '[data-testid="field-query-type"]' : '[data-testid="field-query-default"]'
 const field = w.get(expected)
 expect(field.isVisible()).toBe(true); expect(document.activeElement).toBe(field.element)
 expect(document.querySelector('[data-testid="workflow-advanced-json-dialog"]')?.getAttribute('aria-hidden')).toBe('true')
})

it('opens advanced node JSON for a node field the ordinary form cannot represent', async () => {
 const w = await render(); api.validateWorkflow.mockRejectedValueOnce({ response: { status: 422, data: { data: { metadata: { issues: [{ field: 'nodes/0/config/plugin_setting/count', code: 'INVALID', message: 'fix advanced value' }] } } } } })
 await w.get('[data-testid="preflight-button"]').trigger('click'); await flushPromises(); await w.get('.designer-field-errors__item').trigger('click'); await flushPromises()
 const field = document.querySelector<HTMLTextAreaElement>('[data-testid="node-json"]')!
 expect(field.value).toContain('plugin_setting'); expect(document.activeElement).toBe(field)
})

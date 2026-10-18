// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { defineComponent, h, Teleport } from 'vue'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import Designer from '@/views/workflow/WorkflowDesignerView.vue'
import Canvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
import Workspace from '@/views/workflow/WorkflowWorkspace.vue'
import NodeConfigPanel from '@/views/workflow/panel/NodeConfigPanel.vue'
import { cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'
import descriptors from '../fixtures/node-descriptors.json'
const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), listNodeDescriptors: vi.fn(), publishWorkflow: vi.fn(), listWorkflowVersions: vi.fn() }))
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
it('selects a node into the dock, hides without unmounting and reopens the same owner', async () => {
 const w = await render(); w.getComponent(Canvas).vm.$emit('select-node', 'fetch'); await flushPromises()
 const dock = w.get('[data-testid="workspace-right"]')
 expect(dock.find('[data-testid="node-name"]').exists()).toBe(true)
 expect(document.querySelector('[data-testid="node-config-dialog"]')).toBeNull()
 const panel = w.getComponent(NodeConfigPanel).vm.$
 await dock.get('[data-close]').trigger('click'); await flushPromises()
 expect(w.get('[data-testid="workspace-right"]').isVisible()).toBe(false)
 expect(w.getComponent(NodeConfigPanel).vm.$).toBe(panel)
 w.getComponent(Canvas).vm.$emit('select-node', 'fetch'); await flushPromises()
 expect(w.get('[data-testid="workspace-right"]').isVisible()).toBe(true)
 expect(w.getComponent(NodeConfigPanel).vm.$).toBe(panel)
 expect(api.saveWorkflow).not.toHaveBeenCalled()
})
it('keeps an invalid node mounted when close is refused, then explicitly hides with the raw draft', async () => {
 const doc = cloneWorkflow(richWorkflow); doc.nodes[0] = { ...doc.nodes[0], type: 'http', inputs: { url: 'https://example.test' }, config: { timeout: 10 } }; api.getWorkflow.mockResolvedValue(doc)
 const w = await render(); w.getComponent(Canvas).vm.$emit('select-node', 'fetch'); await flushPromises()
 await w.get('[data-testid="config-timeout"]').setValue('-')
 const panel = w.getComponent(NodeConfigPanel).vm.$
 w.getComponent(Workspace).vm.$emit('update:rightOpen', false); await flushPromises()
 expect(w.find('[data-testid="inspector-draft-decision"]').exists()).toBe(true)
 await w.get('[data-testid="inspector-continue"]').trigger('click'); await flushPromises()
 expect(w.getComponent(NodeConfigPanel).vm.$).toBe(panel)
 expect((w.get('[data-testid="config-timeout"]').element as HTMLInputElement).value).toBe('-')
 await w.get('[data-testid="keep-node-draft"]').trigger('click'); await flushPromises()
 expect(w.get('[data-testid="workspace-right"]').isVisible()).toBe(false)
 expect(w.get('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
})
it('does not open properties when the canvas blank is clicked', async () => {
 const w = await render(); w.getComponent(Canvas).vm.$emit('select-node', null); await flushPromises()
 expect(w.getComponent(Workspace).props('rightTitle')).toBe('图结构与问题')
 expect(api.saveWorkflow).not.toHaveBeenCalled()
})

it('guards a switch before unmount and keeps only raw drafts when preserving the old node', async () => {
 const doc = cloneWorkflow(richWorkflow)
 doc.nodes = ['fetch', 'other'].map(key => ({ key, name: 'Shared', type: 'http', inputs: { url: 'https://example.test' }, config: { timeout: 10 }, outputs: [], is_answer: false }))
 api.getWorkflow.mockResolvedValue(doc)
 const w = await render(); const canvas = w.getComponent(Canvas)
 canvas.vm.$emit('select-node', 'fetch'); await flushPromises()
 await w.get('[data-testid="config-timeout"]').setValue('-')
 const owner = w.getComponent(NodeConfigPanel).vm.$
 canvas.vm.$emit('select-node', 'other'); await flushPromises()
 expect(w.getComponent(NodeConfigPanel).vm.$).toBe(owner)
 await w.get('[data-testid="inspector-continue"]').trigger('click'); await flushPromises()
 expect((w.get('[data-testid="node-key"]').element as HTMLInputElement).value).toBe('fetch')
 canvas.vm.$emit('select-node', 'other'); await flushPromises()
 await w.get('[data-testid="inspector-keep"]').trigger('click'); await flushPromises()
 expect((w.get('[data-testid="node-key"]').element as HTMLInputElement).value).toBe('other')
 expect(w.findAllComponents(NodeConfigPanel)).toHaveLength(1)
 canvas.vm.$emit('select-node', 'fetch'); await flushPromises()
 expect((w.get('[data-testid="config-timeout"]').element as HTMLInputElement).value).toBe('-')
 expect(w.get('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
})
it('handles Escape through the draft guard without taking it from a native modal', async () => {
 const w = await render(); w.getComponent(Canvas).vm.$emit('select-node', 'fetch'); await flushPromises()
 const header = w.get('[data-testid="workspace-right"] [data-close]')
 await header.trigger('keydown', { key: 'Escape' }); await flushPromises()
 expect(w.get('[data-testid="workspace-right"]').isVisible()).toBe(false)
})
it('docks properties without a modal and preserves an invalid field on refused hide', async () => {
 const w = await render(); await w.get('[data-testid="properties-button"]').trigger('click'); await flushPromises()
 expect(w.get('[data-testid="workspace-right"]').find('[data-testid="meta-config"]').exists()).toBe(true)
 await w.get('[data-testid="meta-config"]').setValue('{bad')
 w.getComponent(Workspace).vm.$emit('update:rightOpen', false); await flushPromises()
 await w.get('[data-testid="inspector-continue"]').trigger('click'); await flushPromises()
 expect((w.get('[data-testid="meta-config"]').element as HTMLTextAreaElement).value).toBe('{bad')
 expect(w.get('[data-testid="save-button"]').attributes('disabled')).toBeDefined()
})
it('asks to apply a staged edge before switching and keeps edits when continuing', async () => {
 const w = await render(); await w.get('[data-testid="edge-select-v2-edge-0"]').trigger('click'); await flushPromises()
 expect(w.get('[data-testid="workspace-right"]').find('[data-testid="edge-label"]').exists()).toBe(true)
 await w.get('[data-testid="edge-label"]').setValue('staged')
 w.getComponent(Canvas).vm.$emit('select-node', 'fetch'); await flushPromises()
 await w.get('[data-testid="inspector-continue"]').trigger('click'); await flushPromises()
 expect((w.get('[data-testid="edge-label"]').element as HTMLInputElement).value).toBe('staged')
 w.getComponent(Canvas).vm.$emit('select-node', 'fetch'); await flushPromises()
 await w.get('[data-testid="inspector-apply"]').trigger('click'); await flushPromises()
 expect(w.get('[data-testid="inspector-node"]').isVisible()).toBe(true)
 await w.get('[data-testid="save-button"]').trigger('click'); await flushPromises()
 expect(api.saveWorkflow).toHaveBeenCalledWith('rich', expect.objectContaining({ edges: expect.arrayContaining([expect.objectContaining({ label: 'staged' })]) }))
})

it('does not disable document history merely because a valid settings dock is visible', async () => {
 const w = await render(); w.getComponent(Canvas).vm.$emit('select-node', 'fetch'); await flushPromises()
 await w.get('[data-testid="node-name"]').setValue('edited label'); await flushPromises()
 expect(w.get('[data-testid="editor-undo"]').attributes('disabled')).toBeUndefined()
 await w.get('[data-testid="editor-undo"]').trigger('click'); await flushPromises()
 expect((w.get('[data-testid="node-name"]').element as HTMLInputElement).value).toBe('Shared')
})
it('commits valid pending change-only text before switching its owner', async () => {
 const w = await render(); const canvas = w.getComponent(Canvas); canvas.vm.$emit('select-node', 'fetch'); await flushPromises()
 const name = w.get('[data-testid="node-name"]'); (name.element as HTMLInputElement).value = 'retained before switch'; await name.trigger('input')
 canvas.vm.$emit('select-node', 'body_a'); await flushPromises()
 await w.get('[data-testid="save-button"]').trigger('click'); await flushPromises()
 expect(api.saveWorkflow).toHaveBeenCalledWith('rich', expect.objectContaining({ nodes: expect.arrayContaining([expect.objectContaining({ key: 'fetch', name: 'retained before switch' })]) }))
})
it('brings the draft decision into view, focuses continue and restores the close trigger on cancellation', async () => {
 const doc = cloneWorkflow(richWorkflow); doc.nodes[0] = { ...doc.nodes[0], type: 'http', inputs: { url: 'https://example.test' }, config: { timeout: 10 } }; api.getWorkflow.mockResolvedValue(doc)
 const w = await render(); w.getComponent(Canvas).vm.$emit('select-node', 'fetch'); await flushPromises()
 await w.get('[data-testid="config-timeout"]').setValue('-')
 const close = w.get('[data-testid="workspace-right"] [data-close]').element as HTMLButtonElement; close.focus()
 await w.get('[data-testid="workspace-right"] [data-close]').trigger('click'); await flushPromises()
 expect(document.activeElement).toBe(w.get('[data-testid="inspector-continue"]').element)
 await w.get('[data-testid="inspector-continue"]').trigger('click'); await flushPromises()
 expect(document.activeElement).toBe(close)
})

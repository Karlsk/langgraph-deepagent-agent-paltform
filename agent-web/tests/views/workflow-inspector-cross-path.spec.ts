// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { VueFlow, useVueFlow } from '@vue-flow/core'
import { useRoute } from 'vue-router'
import Designer from '@/views/workflow/WorkflowDesignerView.vue'
import Workspace from '@/views/workflow/WorkflowWorkspace.vue'
import Actions from '@/views/workflow/WorkflowActionsV2.vue'
import { cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'
import descriptors from '../fixtures/node-descriptors.json'
const hooks = vi.hoisted(() => ({ leave: null as null | (() => Promise<boolean>), confirm: vi.fn() }))
const coordinator = vi.hoisted(() => ({ current: null as ReturnType<typeof import('@/composables/useWorkflowDesignerV2').useWorkflowDesignerV2> | null }))
vi.mock('@/composables/useWorkflowDesignerV2', async original => { const actual = await original<typeof import('@/composables/useWorkflowDesignerV2')>(); return { ...actual, useWorkflowDesignerV2: () => { const state = actual.useWorkflowDesignerV2(); coordinator.current = state; return state } } })
const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), listNodeDescriptors: vi.fn(), getWorkflowRunTree: vi.fn(), getWorkflowRun: vi.fn() }))
vi.mock('@/api/workflow', () => api)
vi.mock('element-plus', () => ({ ElMessage: Object.assign(vi.fn(), { warning: vi.fn() }), ElMessageBox: { confirm: hooks.confirm } }))
vi.mock('vue-router', async () => { const { reactive } = await import('vue'); const route = reactive({ name: 'workflow-design', params: { workflowId: 'rich' }, query: {} }); return { useRoute: () => route, useRouter: () => ({ replace: vi.fn() }), onBeforeRouteLeave: (fn: () => Promise<boolean>) => { hooks.leave = fn }, onBeforeRouteUpdate: vi.fn() } })
const wrappers: VueWrapper[] = []
beforeEach(() => { vi.clearAllMocks(); hooks.confirm.mockRejectedValue('cancel'); useRoute().params.workflowId = 'rich'; api.getWorkflow.mockImplementation(async id => ({ ...cloneWorkflow(richWorkflow), workflow_id: id })); api.listNodeDescriptors.mockResolvedValue(descriptors); api.validateWorkflow.mockImplementation(async ({ definition }) => ({ definition, catalog: {}, warnings: [] })); api.saveWorkflow.mockImplementation(async (_id, definition) => ({ ...cloneWorkflow(definition), version: 8 })) })
afterEach(() => { wrappers.splice(0).forEach(w => w.unmount()); delete document.documentElement.dataset.theme; document.body.innerHTML = '' })
async function render() { const w = mount(Designer, { attachTo: document.body, global: { stubs: { ElDialog: { props: ['modelValue'], template: '<section v-show="modelValue"><slot /><slot name="footer" /></section>' } } } }); wrappers.push(w); await flushPromises(); return w }
const read = () => cloneWorkflow(coordinator.current!.definition.value!)

it.each(['continue', 'discard', 'apply'] as const)('reveals the hidden edge owner before a %s switch decision', async choice => {
 const w = await render(); const before = read()
 await w.get('[data-testid="edge-select-v2-edge-0"]').trigger('click'); await flushPromises()
 await w.get('[data-testid="edge-label"]').setValue('hidden pending label')
 w.getComponent(Workspace).vm.$emit('update:rightOpen', false); await flushPromises()
 expect(w.getComponent(Workspace).props('rightOpen')).toBe(false)
 await w.get('[data-id="fetch"]').trigger('click'); await flushPromises()
 expect(w.getComponent(Workspace).props('rightOpen')).toBe(true)
 expect(w.get('[data-testid="inspector-draft-decision"]').element.closest('[inert]')).toBeNull()
 expect((w.get('[data-testid="edge-label"]').element as HTMLInputElement).value).toBe('hidden pending label')
 expect(read()).toEqual(before)
 await w.get(`[data-testid="inspector-${choice}"]`).trigger('click'); await flushPromises()
 expect(w.getComponent(Workspace).props('rightTitle')).toEqual(choice === 'continue' ? '条件边设置' : expect.stringContaining('节点 ·'))
 expect(read().edges[0].label).toBe(choice === 'apply' ? 'hidden pending label' : before.edges[0].label)
})
it('starts a new edge edit at the current revision after an idle panel spans a document change', async () => {
 const w = await render()
 await w.get('[data-testid="edge-select-v2-edge-0"]').trigger('click'); await flushPromises()
 await w.get('[data-testid="properties-button"]').trigger('click'); await flushPromises()
 await w.get('[data-testid="meta-max-cycles"]').setValue('23'); await flushPromises()
 expect(read().max_cycles).toBe(23)
 await w.get('[data-testid="node-config-close"]').trigger('click'); await flushPromises()
 await w.get('[data-testid="edge-select-v2-edge-0"]').trigger('click'); await flushPromises()
 await w.get('[data-testid="edge-label"]').setValue('fresh edit')
 await w.get('[data-testid="edge-confirm"]').trigger('click'); await flushPromises()
 expect(read().edges[0].label).toBe('fresh edit'); expect(read().max_cycles).toBe(23)
})
it('shows unapplied edge edits as unsaved without changing document dirty or history', async () => {
 const w = await render()
 await w.get('[data-testid="edge-select-v2-edge-0"]').trigger('click'); await flushPromises()
 await w.get('[data-testid="edge-label"]').setValue('only staged')
 expect(w.get('[data-testid="designer-save-state"]').text()).toBe('有未保存修改')
 expect(coordinator.current!.isDirty.value).toBe(false); expect(coordinator.current!.canUndo.value).toBe(false)
})

it('keeps document and real flow identity through every dock target and hide', async () => {
 const w = await render(); const before = read(); const flow = w.getComponent(VueFlow); const store = useVueFlow(String(flow.props('id')))
 store.viewport.value = { x: 90, y: -20, zoom: 0.9 }
 await w.get('[data-id="fetch"]').trigger('click'); await flushPromises()
 await w.get('[data-testid="properties-button"]').trigger('click'); await flushPromises()
 await w.get('[data-testid="results-button"]').trigger('click'); await flushPromises()
 w.getComponent(Workspace).vm.$emit('update:rightOpen', false); await flushPromises()
 expect(w.getComponent(VueFlow).vm.$).toBe(flow.vm.$); expect(store.viewport.value).toEqual({ x: 90, y: -20, zoom: 0.9 })
 expect(read()).toEqual(before); expect(coordinator.current!.isDirty.value).toBe(false); expect(coordinator.current!.canUndo.value).toBe(false)
})
it('applies a dock edge once, saves reloads and undoes the same declaration without changing Loop or layout', async () => {
 const w = await render(); const before = read()
 await w.get('[data-testid="edge-select-v2-edge-0"]').trigger('click'); await flushPromises(); await w.get('[data-testid="edge-label"]').setValue('updated route')
 await w.get('[data-testid="edge-confirm"]').trigger('click'); await flushPromises()
 expect(read().edges[0].label).toBe('updated route'); expect(read().ui_layout).toEqual(before.ui_layout); expect(read().nodes[1].config.body).toEqual(before.nodes[1].config.body)
 await w.get('[data-testid="save-button"]').trigger('click'); await flushPromises(); const saved = read()
 api.getWorkflow.mockResolvedValueOnce(saved); await coordinator.current!.load('rich', true); await flushPromises(); expect(read().edges).toEqual(saved.edges)
})
it('does not accept a stale draft confirmation after changing workflow', async () => {
 const w = await render(); await w.get('[data-id="fetch"]').trigger('click'); await flushPromises()
 await w.get('[data-testid="node-advanced-json-button"]').trigger('click'); await w.get('[data-testid="node-json"]').setValue('{ unfinished')
 await w.get('[data-testid="node-advanced-json-close"]').trigger('click')
 await w.get('[data-id="body_a"]').trigger('click'); await flushPromises(); const keep = w.get('[data-testid="inspector-keep"]').element as HTMLButtonElement
 useRoute().params.workflowId = 'next'; await flushPromises(); keep.click(); await flushPromises()
 expect(read().workflow_id).toBe('next'); expect(w.getComponent(Workspace).props('rightTitle')).toBe('图结构与问题')
 expect(w.find('[data-testid="inspector-draft-decision"]').exists()).toBe(false)
})
it('commits valid staged text before deciding whether navigation can leave', async () => {
 const w = await render(); await w.get('[data-id="fetch"]').trigger('click'); await flushPromises()
 const input = w.get('[data-testid="node-name"]'); (input.element as HTMLInputElement).value = 'unsaved staged name'; await input.trigger('input')
 expect(await hooks.leave!()).toBe(false)
 expect(read().nodes[0].name).toBe('unsaved staged name'); expect(hooks.confirm).toHaveBeenCalledTimes(1)
})
it('keeps the run host hidden when closing an invalid overlay inspector has not been accepted', async () => {
 const w = await render(); await w.get('[data-id="fetch"]').trigger('click'); await flushPromises()
 await w.get('[data-testid="node-advanced-json-button"]').trigger('click'); await w.get('[data-testid="node-json"]').setValue('{ unfinished'); await w.get('[data-testid="node-advanced-json-close"]').trigger('click')
 w.getComponent(Actions).vm.$emit('live', { instances: [], runId: 'run', workflowVersion: 7, active: true }); await flushPromises()
 w.getComponent(Workspace).vm.$emit('update:bottomOpen', true); await flushPromises()
 expect(w.find('[data-testid="inspector-draft-decision"]').exists()).toBe(true)
 expect(w.getComponent(Workspace).props('bottomOpen')).toBe(false)
 await w.get('[data-testid="inspector-continue"]').trigger('click'); await flushPromises(); expect(w.getComponent(Workspace).props('rightOpen')).toBe(true)
})

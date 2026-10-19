// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { VueFlow, useVueFlow } from '@vue-flow/core'
import { useRoute } from 'vue-router'
import Designer from '@/views/workflow/WorkflowDesignerView.vue'
import Workspace from '@/views/workflow/WorkflowWorkspace.vue'
import Actions from '@/views/workflow/WorkflowActionsV2.vue'
import Overlay from '@/views/workflow/canvas/WorkflowRunOverlay.vue'
import { cloneWorkflow } from '@/workflow/v2Model'
import { projectLiveInstance } from '@/workflow/v2RunOverlay'
import { richWorkflow } from '../fixtures/workflow-v2'
import descriptors from '../fixtures/node-descriptors.json'
const coordinator = vi.hoisted(() => ({ current: null as ReturnType<typeof import('@/composables/useWorkflowDesignerV2').useWorkflowDesignerV2> | null }))
vi.mock('@/composables/useWorkflowDesignerV2', async original => { const actual = await original<typeof import('@/composables/useWorkflowDesignerV2')>(); return { ...actual, useWorkflowDesignerV2: () => { const state = actual.useWorkflowDesignerV2(); coordinator.current = state; return state } } })
const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), listNodeDescriptors: vi.fn(), getWorkflowRunTree: vi.fn(), getWorkflowRun: vi.fn() }))
vi.mock('@/api/workflow', () => api)
vi.mock('element-plus', () => ({ ElMessage: Object.assign(vi.fn(), { warning: vi.fn() }), ElMessageBox: { confirm: vi.fn() } }))
vi.mock('vue-router', async () => { const { reactive } = await import('vue'); const route = reactive({ name: 'workflow-design', params: { workflowId: 'rich' }, query: {} }); return { useRoute: () => route, useRouter: () => ({ replace: vi.fn() }), onBeforeRouteLeave: vi.fn(), onBeforeRouteUpdate: vi.fn() } })
const wrappers: VueWrapper[] = []
beforeEach(() => { vi.clearAllMocks(); useRoute().params.workflowId = 'rich'; api.getWorkflow.mockImplementation(async id => ({ ...cloneWorkflow(richWorkflow), workflow_id: id })); api.listNodeDescriptors.mockResolvedValue(descriptors); api.validateWorkflow.mockImplementation(async ({ definition }) => ({ definition, catalog: {}, warnings: [] })); api.saveWorkflow.mockImplementation(async (_id, definition) => ({ ...cloneWorkflow(definition), version: 8 })) })
afterEach(() => { wrappers.splice(0).forEach(w => w.unmount()); delete document.documentElement.dataset.theme })
async function render() { const w = mount(Designer); wrappers.push(w); await flushPromises(); return w }
const read = () => cloneWorkflow(coordinator.current!.definition.value!)
it('preserves the real flow store, viewport, coordinates and clean history through panel and theme changes', async () => {
 const w = await render(); const flow = w.getComponent(VueFlow); const store = useVueFlow(String(flow.props('id')))
 store.viewport.value = { x: 123, y: -45, zoom: 0.75 }
 const before = read(); const workspace = w.getComponent(Workspace)
 workspace.vm.$emit('update:rightOpen', false); await flushPromises()
 document.documentElement.dataset.theme = 'dark'
 workspace.vm.$emit('update:rightOpen', true); await flushPromises()
 expect(w.getComponent(VueFlow).vm).toBe(flow.vm)
 expect(store.viewport.value).toEqual({ x: 123, y: -45, zoom: 0.75 })
 expect(read()).toEqual(before); expect(coordinator.current!.isDirty.value).toBe(false); expect(coordinator.current!.canUndo.value).toBe(false)
 expect(api.saveWorkflow).not.toHaveBeenCalled(); expect(api.validateWorkflow).not.toHaveBeenCalled()
})
it('retains edge declaration identity and a single undo across horizontal connections and save reload', async () => {
 const w = await render(); const original = read(); const flow = w.getComponent(VueFlow)
 flow.vm.$emit('connect', { source: 'fetch', target: 'loop_a', sourceHandle: null, targetHandle: null }); await flushPromises()
 expect(read().edges).toEqual([...original.edges, { source: 'fetch', target: 'loop_a', condition: null, label: null }])
 await w.get('[data-testid="editor-undo"]').trigger('click'); await flushPromises(); expect(read()).toEqual(original)
 await w.get('[data-testid="branch-down-0"]').trigger('click'); await flushPromises()
 const ordered = read().edges
 await w.get('[data-testid="save-button"]').trigger('click'); await flushPromises()
 expect(api.saveWorkflow.mock.calls.at(-1)?.[1].edges).toEqual(ordered)
 expect(read().ui_layout).toEqual(original.ui_layout)
 api.getWorkflow.mockResolvedValueOnce(read()); await coordinator.current!.load('rich', true); await flushPromises()
 expect(read().edges).toEqual(ordered); expect(read().ui_layout).toEqual(original.ui_layout)
})
it('retains every live invocation and the same overlay while hiding and reopening the bottom host', async () => {
 const w = await render(); const actions = w.getComponent(Actions); const workspace = w.getComponent(Workspace)
 const first = projectLiveInstance({ type: 'node_finished', run_id: 'root', execution_id: 'one', node_key: 'body_a', node_type: 'llm', status: 'failed', iteration_index: 0 })!
 const second = projectLiveInstance({ type: 'node_finished', run_id: 'root', execution_id: 'two', node_key: 'body_a', node_type: 'llm', status: 'success', iteration_index: 1, sub_run_id: 'child' })!
 const task=actions.props('taskController')!;task.definition.value=read();task.rootRunId.value='root';task.workflowVersion.value=7;task.instances.value=[first];await flushPromises()
 const overlay = w.getComponent(Overlay).vm.$; const before = read()
 expect(workspace.props('bottomOpen')).toBe(false)
 for (const open of [true, false, true]) { workspace.vm.$emit('update:bottomOpen', open); await flushPromises() }
 task.instances.value=[first,second];await flushPromises()
 expect(w.getComponent(Overlay).vm.$).toBe(overlay); expect(w.getComponent(Actions).vm.$).toBe(actions.vm.$)
 expect(w.findAll('[data-testid="live-instance"]').map(row => row.attributes('data-instance-id'))).toEqual(['root:one', 'root:two'])
 expect(w.text()).toContain('child'); expect(w.text()).toContain('失败 1')
 expect(api.getWorkflowRunTree).not.toHaveBeenCalled(); expect(read()).toEqual(before); expect(coordinator.current!.canUndo.value).toBe(false)
})
it('discards an old pending audit only when changing workflow, with no residue in the new host', async () => {
 let release!: (value: unknown) => void
 api.getWorkflowRunTree.mockReturnValueOnce(new Promise(resolve => { release = resolve }))
 api.getWorkflowRun.mockResolvedValueOnce({workflow_id:'rich',run_id:'old',root_run_id:'old',nodes:[],execution_logs:[]});const w = await render();const task=w.getComponent(Actions).props('taskController')!;task.definition.value=read();task.rootRunId.value='old';task.workflowVersion.value=7;await flushPromises()
 await w.get('[data-testid="load-overlay"]').trigger('click');await flushPromises()
 useRoute().params.workflowId = 'next'; await flushPromises()
 release([]); await flushPromises()
 expect(read().workflow_id).toBe('next'); expect(w.findComponent(Overlay).exists()).toBe(false)
 expect(w.getComponent(Workspace).props('bottomAvailable')).toBe(true) // current declarations remain available without a run
 expect(w.find('[data-testid="bottom-view-values"]').exists()).toBe(false)
 expect(coordinator.current!.isDirty.value).toBe(false)
})

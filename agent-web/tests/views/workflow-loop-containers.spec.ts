// @vitest-environment happy-dom
import { beforeEach, expect, it, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { VueFlow } from '@vue-flow/core'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'
import WorkflowCanvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
import { cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'
import descriptors from '../fixtures/node-descriptors.json'
const coordinator = vi.hoisted(() => ({ current: null as ReturnType<typeof import('@/composables/useWorkflowDesignerV2').useWorkflowDesignerV2> | null }))
vi.mock('@/composables/useWorkflowDesignerV2', async importOriginal => {
  const actual = await importOriginal<typeof import('@/composables/useWorkflowDesignerV2')>()
  return { ...actual, useWorkflowDesignerV2: () => { const state = actual.useWorkflowDesignerV2(); coordinator.current = state; return state } }
})
const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn(), listNodeDescriptors: vi.fn() }))
vi.mock('@/api/workflow', () => api)
vi.mock('vue-router', () => ({ useRoute: () => ({ name: 'workflow-design', params: { workflowId: 'rich' } }), useRouter: () => ({}), onBeforeRouteLeave: vi.fn(), onBeforeRouteUpdate: vi.fn() }))
vi.mock('element-plus', () => ({ ElMessage: Object.assign(vi.fn(), { warning: vi.fn() }), ElMessageBox: { confirm: vi.fn() } }))
beforeEach(() => { vi.resetAllMocks(); api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow)); api.getWorkflowCapabilities.mockResolvedValue({ can_edit: true }); api.listNodeDescriptors.mockResolvedValue(descriptors) })
const options = { global: { stubs: { ElDialog: { props: ['modelValue'], template: '<section v-if="modelValue"><slot /><slot name="footer" /></section>' } } } }
function read(_w: ReturnType<typeof mount>) { return JSON.parse(JSON.stringify(coordinator.current!.definition.value!)) }
it.each([false, true])('moves a Loop with its body once, including selected body=%s, without changing membership', async selectedBody => {
  const w = mount(WorkflowDesignerView, options); await flushPromises()
  expect(w.find('[data-testid="loop-container-loop_a"]').exists()).toBe(true)
  const canvas = w.getComponent(WorkflowCanvas); const origin = canvas.props('nodes').find(node => node.id === 'loop_a')!.position
  const changes = [{ id: 'loop_a', type: 'position', position: { x: origin.x + 100, y: origin.y + 100 }, dragging: false }]
  if (selectedBody) changes.push({ id: 'body_a', type: 'position', position: { x: 150, y: 160 }, dragging: false })
  w.getComponent(VueFlow).vm.$emit('nodesChange', changes); await flushPromises()
  expect(read(w).ui_layout.nodes.loop_a).toMatchObject({ x: 130, y: 140 })
  expect(read(w).ui_layout.nodes.body_a).toMatchObject({ x: 150, y: 160 })
  expect(read(w).nodes[1].config.body).toEqual(['body_a'])
  await w.get('[data-testid="editor-undo"]').trigger('click'); await flushPromises()
  expect(read(w)).toEqual(richWorkflow)
  w.unmount()
})
it('previews explicit form membership, cancel restores it, and confirmation is one undoable document', async () => {
  const initial = cloneWorkflow(richWorkflow); initial.nodes.push({ key: 'spare', type: 'python', name: 'Spare', inputs: {}, config: {}, outputs: [], is_answer: false })
  api.getWorkflow.mockResolvedValueOnce(initial)
  const w = mount(WorkflowDesignerView, options); await flushPromises()
  w.getComponent(WorkflowCanvas).vm.$emit('select-node', 'loop_a'); await flushPromises()
  await w.get('[data-testid="loop-member-spare"]').setValue(true); await flushPromises()
  expect(read(w).nodes[1].config.body).toEqual(['body_a'])
  expect(w.find('[data-testid="loop-membership-preview"]').exists()).toBe(true)
  await w.get('[data-testid="loop-membership-cancel"]').trigger('click'); await flushPromises()
  expect(read(w)).toEqual(initial)
  await w.get('[data-testid="loop-member-spare"]').setValue(true); await flushPromises()
  await w.get('[data-testid="loop-membership-confirm"]').trigger('click'); await flushPromises()
  expect(read(w).nodes[1].config.body).toEqual(['body_a', 'spare'])
  await w.get('[data-testid="node-config-close"]').trigger('click'); await flushPromises()
  await w.get('[data-testid="editor-undo"]').trigger('click'); await flushPromises()
  expect(read(w)).toEqual(initial)
  w.unmount()
})
it('ordinary movement retains membership; explicit adjustment previews leaving and cancellation restores positions', async () => {
  const w = mount(WorkflowDesignerView, options); await flushPromises()
  const flow = w.getComponent(VueFlow)
  flow.vm.$emit('nodesChange', [{ id: 'body_a', type: 'position', position: { x: 900, y: 900 }, dragging: false }]); await flushPromises()
  expect(read(w).nodes[1].config.body).toEqual(['body_a'])
  expect(read(w).ui_layout.nodes.body_a).toMatchObject({ x: 900, y: 900 })
  await w.get('[data-testid="editor-undo"]').trigger('click'); await flushPromises()
  await w.get('[data-testid="loop-adjust-loop_a"]').trigger('click'); await flushPromises()
  flow.vm.$emit('nodesChange', [{ id: 'body_a', type: 'position', position: { x: 900, y: 900 }, dragging: false }]); await flushPromises()
  expect(read(w)).toEqual(richWorkflow)
  expect(w.find('[data-testid="loop-membership-preview"]').exists()).toBe(true)
  await w.get('[data-testid="loop-membership-cancel"]').trigger('click'); await flushPromises()
  expect(read(w)).toEqual(richWorkflow)
  expect((w.getComponent(VueFlow).props('nodes') ?? []).find(node => node.id === 'body_a')?.position).toMatchObject({ x: 50, y: 60 })
  w.unmount()
})
it('explicit adjustment previews entry with layout and rejects a crossing execution edge', async () => {
  const initial = cloneWorkflow(richWorkflow); initial.nodes.push({ key: 'spare', type: 'python', name: 'Spare', inputs: {}, config: {}, outputs: [], is_answer: false })
  api.getWorkflow.mockResolvedValueOnce(initial)
  const w = mount(WorkflowDesignerView, options); await flushPromises()
  await w.get('[data-testid="loop-adjust-loop_a"]').trigger('click'); await flushPromises()
  const flow = w.getComponent(VueFlow)
  flow.vm.$emit('nodesChange', [{ id: 'spare', type: 'position', position: { x: 150, y: 80 }, dragging: false }]); await flushPromises()
  expect(read(w)).toEqual(initial)
  await w.get('[data-testid="loop-membership-confirm"]').trigger('click'); await flushPromises()
  expect(read(w).nodes[1].config.body).toEqual(['body_a', 'spare'])
  expect(read(w).ui_layout.nodes.spare).toEqual({ x: 150, y: 80 })
  await w.get('[data-testid="editor-undo"]').trigger('click'); await flushPromises()
  expect(read(w)).toEqual(initial)
  flow.vm.$emit('nodesChange', [{ id: 'fetch', type: 'position', position: { x: 100, y: 50 }, dragging: false }]); await flushPromises()
  expect(w.get('[data-testid="loop-membership-preview"]').text()).toContain('edges/0')
  expect(w.get('[data-testid="loop-membership-confirm"]').attributes('disabled')).toBeDefined()
  expect(read(w)).toEqual(initial)
  w.unmount()
})

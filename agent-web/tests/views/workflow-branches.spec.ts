// @vitest-environment happy-dom
import { beforeEach, expect, it, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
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
it('shows first-match branches, reorders declaration slots atomically and undoes once', async () => {
  const w = mount(WorkflowDesignerView, options); await flushPromises()
  expect(w.find('[data-testid="branch-panel"]').exists()).toBe(true)
  await w.get('[data-testid="branch-source"]').setValue('fetch')
  await w.get('[data-testid="branch-down-0"]').trigger('click'); await flushPromises()
  const read = () => JSON.parse((w.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value)
  expect(read().edges.map((e: { label: string }) => e.label)).toEqual(['no', 'yes', 'end'])
  expect(w.text()).toContain('first-match')
  expect(w.text()).toContain('未命中')
  await w.get('[data-testid="editor-undo"]').trigger('click'); await flushPromises()
  expect(read()).toEqual(richWorkflow)
  w.unmount()
})
it('does not apply a stale edge modal to a different declaration at the same index', async () => {
  const w = mount(WorkflowDesignerView, options); await flushPromises()
  expect(w.find('[data-testid="branch-panel"]').exists()).toBe(true)
  await w.get('[data-testid="branch-edit-0"]').trigger('click'); await flushPromises()
  await w.get('[data-testid="edge-label"]').setValue('Old dialog edit')
  const newer = cloneWorkflow(richWorkflow); newer.edges.reverse()
  // A late document update invalidates the already-open edge declaration.
  coordinator.current!.replaceDefinition(newer); await flushPromises()
  await w.get('[data-testid="edge-confirm"]').trigger('click'); await flushPromises()
  const projected = w.getComponent(WorkflowCanvas).props('edges')
  expect(projected.filter(edge => edge.id !== 'v2-io-entry-edge').map(edge => edge.data?.edge?.label)).toEqual(['end', 'no', 'yes'])
  expect(projected.some(edge => edge.data?.edge?.label === 'Old dialog edit')).toBe(false)
  w.unmount()
})
it('uses disambiguated display names in the ordinary edge selector', async () => {
  const w = mount(WorkflowDesignerView, options); await flushPromises()
  expect(w.get('[data-testid="edge-select-v2-edge-0"]').text()).toContain('Shared · future_plugin · fetch → Shared · loop · loop_a')
  w.unmount()
})

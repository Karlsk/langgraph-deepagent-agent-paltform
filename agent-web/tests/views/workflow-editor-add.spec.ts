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
const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn(), listNodeDescriptors: vi.fn(), validateWorkflow: vi.fn() }))
vi.mock('@/api/workflow', () => api)
vi.mock('@/api/provider', () => ({ listProviders: vi.fn().mockResolvedValue([]), listAllProviderModels: vi.fn().mockResolvedValue([]) }))
vi.mock('vue-router', () => ({ useRoute: () => ({ name: 'workflow-design', params: { workflowId: 'rich' } }), useRouter: () => ({}), onBeforeRouteLeave: vi.fn(), onBeforeRouteUpdate: vi.fn() }))
vi.mock('element-plus', () => ({ ElMessage: Object.assign(vi.fn(), { warning: vi.fn() }), ElMessageBox: { confirm: vi.fn() } }))
beforeEach(() => { vi.resetAllMocks(); api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow)); api.getWorkflowCapabilities.mockResolvedValue({ can_edit: true }); api.listNodeDescriptors.mockResolvedValue(descriptors) })
function documentOf(_w: ReturnType<typeof mount>) { return cloneWorkflow(coordinator.current!.definition.value!) }
it.each(['toolbar', 'context', 'adjacent'])('adds from %s with descriptor defaults, unique identity and selected configuration', async entry => {
  const w = mount(WorkflowDesignerView, { global: { stubs: { ElDialog: { props: ['modelValue'], template: '<section v-if="modelValue"><slot /><slot name="footer" /></section>' } } } }); await flushPromises()
  if (entry === 'toolbar') {
    expect(w.find('[data-testid="editor-add-node"]').exists()).toBe(true)
    await w.get('[data-testid="editor-add-node"]').trigger('click')
  } else if (entry === 'context') {
    w.getComponent(WorkflowCanvas).vm.$emit('pane-context-menu', { clientX: 10, clientY: 20, flowPosition: { x: 0, y: 0 } }); await flushPromises()
    await w.get('[data-testid="ctx-item-add-node"]').trigger('click')
  } else {
    expect(w.find('[data-testid="node-add-fetch"]').exists()).toBe(true)
    await w.get('[data-testid="node-add-fetch"]').trigger('click')
  }
  await w.get('[data-testid="node-picker-item-http"]').trigger('click'); await flushPromises()
  if (entry === 'adjacent') {
    expect(documentOf(w).nodes).toHaveLength(3)
    expect(w.get('[data-testid="add-preview-connect"]').attributes('disabled')).toBeDefined()
    await w.get('[data-testid="add-preview-confirm"]').trigger('click'); await flushPromises()
  }
  const after = documentOf(w)
  expect(after.nodes).toHaveLength(4)
  const added = after.nodes[3]
  expect(added.key).toMatch(/^[0-9a-f]{8}-[0-9a-f-]{27}$/)
  expect(added).toMatchObject({ type: 'http', name: 'HTTP 请求 1', is_answer: false })
  expect(after.edges).toEqual(richWorkflow.edges)
  expect((w.get('[data-testid="node-key"]').element as HTMLInputElement).value).toBe(added.key)
  expect(w.find('[data-testid="node-config-dialog"]').exists()).toBe(true)
  await w.get('[data-testid="node-config-close"]').trigger('click'); await flushPromises()
  await w.get('[data-testid="editor-undo"]').trigger('click'); await flushPromises()
  expect(documentOf(w)).toEqual(richWorkflow)
  w.unmount()
})
it('previews an explicit safe adjacent connection and cancels without a document change', async () => {
  const initial = cloneWorkflow(richWorkflow); initial.edges = []
  api.getWorkflow.mockResolvedValueOnce(initial)
  const w = mount(WorkflowDesignerView, { global: { stubs: { ElDialog: { props: ['modelValue'], template: '<section v-if="modelValue"><slot /><slot name="footer" /></section>' } } } }); await flushPromises()
  await w.get('[data-testid="node-add-fetch"]').trigger('click')
  await w.get('[data-testid="node-picker-item-http"]').trigger('click'); await flushPromises()
  expect(documentOf(w)).toEqual(initial)
  await w.get('[data-testid="add-preview-cancel"]').trigger('click')
  expect(documentOf(w)).toEqual(initial)
  await w.get('[data-testid="node-add-fetch"]').trigger('click')
  await w.get('[data-testid="node-picker-item-http"]').trigger('click'); await flushPromises()
  await w.get('[data-testid="add-preview-connect"]').setValue(true)
  await w.get('[data-testid="add-preview-confirm"]').trigger('click'); await flushPromises()
  const after = documentOf(w)
  expect(after.edges).toEqual([{ source: 'fetch', target: after.nodes[3].key, condition: null, label: null }])
  await w.get('[data-testid="node-config-close"]').trigger('click'); await flushPromises()
  await w.get('[data-testid="editor-undo"]').trigger('click'); await flushPromises()
  expect(documentOf(w)).toEqual(initial)
  w.unmount()
})

it('opens the current issue owner and highlights the bound field', async () => {
  const w = mount(WorkflowDesignerView, { attachTo: document.body, global: { stubs: { ElDialog: { props: ['modelValue'], template: '<section v-if="modelValue"><slot /><slot name="footer" /></section>' } } } }); await flushPromises()
  api.validateWorkflow.mockRejectedValueOnce({ response: { status: 422, data: { data: { metadata: { issues: [{ field: 'nodes/2/inputs/user_prompt', message: 'invalid input', code: 'REF_NOT_FOUND' }] } } } } })
  await w.get('[data-testid="preflight-button"]').trigger('click'); await flushPromises()
  await w.get('.designer-field-errors__item').trigger('click'); await flushPromises()
  expect((w.get('[data-testid="node-key"]').element as HTMLInputElement).value).toBe('body_a')
  const focused = w.get('[data-issue-focused]')
  expect(JSON.parse(focused.attributes('data-workflow-field-owner')!)).toEqual({ nodeKey: 'body_a', fieldPath: ['inputs', 'user_prompt'] })
  w.unmount()
})
it('does not install an adjacent proposal whose source revision changed', async () => {
  const w = mount(WorkflowDesignerView, { global: { stubs: { ElDialog: { props: ['modelValue'], template: '<section v-if="modelValue"><slot /><slot name="footer" /></section>' } } } }); await flushPromises()
  await w.get('[data-testid="node-add-fetch"]').trigger('click')
  await w.get('[data-testid="node-picker-item-http"]').trigger('click'); await flushPromises()
  coordinator.current!.replaceDefinition({ ...cloneWorkflow(richWorkflow), name: 'Later document' }); await flushPromises()
  await w.get('[data-testid="add-preview-confirm"]').trigger('click'); await flushPromises()
  expect(documentOf(w).nodes).toHaveLength(3)
  expect(documentOf(w).name).toBe('Later document')
  w.unmount()
})

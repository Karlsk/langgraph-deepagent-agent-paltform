// @vitest-environment happy-dom
import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import Designer from '@/views/workflow/WorkflowDesignerView.vue'
import Workspace from '@/views/workflow/WorkflowWorkspace.vue'
import Canvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
import { cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'
import descriptors from '../fixtures/node-descriptors.json'
const owner = vi.hoisted(() => ({ current: null as ReturnType<typeof import('@/composables/useWorkflowDesignerV2').useWorkflowDesignerV2> | null }))
vi.mock('@/composables/useWorkflowDesignerV2', async original => { const real = await original<typeof import('@/composables/useWorkflowDesignerV2')>(); return { ...real, useWorkflowDesignerV2: () => (owner.current = real.useWorkflowDesignerV2()) } })
const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), getWorkflowCatalog: vi.fn(), listNodeDescriptors: vi.fn(), saveWorkflow: vi.fn(), validateWorkflow: vi.fn(), streamTask: vi.fn(), getWorkflowRun: vi.fn(), getWorkflowRunTree: vi.fn() }))
vi.mock('@/api/workflow', () => api)
vi.mock('element-plus', () => ({ ElMessage: Object.assign(vi.fn(), { warning: vi.fn() }), ElMessageBox: { confirm: vi.fn() } }))
vi.mock('vue-router', async () => { const { reactive } = await import('vue'); const route = reactive({ name: 'workflow-design', params: { workflowId: 'rich' }, query: {} }); return { useRoute: () => route, useRouter: () => ({ replace: vi.fn() }), onBeforeRouteLeave: vi.fn(), onBeforeRouteUpdate: vi.fn() } })
vi.mock('@/views/workflow/canvas/WorkflowCanvas.vue', () => ({ default: { methods: { focusNode: vi.fn() }, props: ['nodes', 'edges'], template: '<div><slot name="branches" /></div>' } }))
let w: VueWrapper
beforeEach(() => { vi.clearAllMocks(); api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow)); api.listNodeDescriptors.mockResolvedValue(descriptors); api.getWorkflowCatalog.mockResolvedValue({ input: [{ path: ['input', 'query'], type: 'object', description: '' }], sys: [], config: [], state: [], nodes: {} }) })
afterEach(() => { w?.unmount() })
async function render() { w = mount(Designer, { global: { stubs: { ElDialog: { template: '<section><slot /><slot name="footer" /></section>' } } } }); await flushPromises(); return w }
it('opens declarations without any run while leaving document history and network actions unchanged', async () => {
  await render(); const before = JSON.stringify(owner.current!.definition.value)
  await w.get('[data-testid="workspace-bottom-toggle"]').trigger('click'); await flushPromises()
  expect(w.get('[data-testid="variable-inspector"]').isVisible()).toBe(true)
  expect(w.find('[data-testid="bottom-view-values"]').exists()).toBe(false)
  await w.get('[data-testid="inspection-search"]').setValue('query')
  expect(JSON.stringify(owner.current!.definition.value)).toBe(before)
  expect(owner.current!.isDirty.value).toBe(false); expect(owner.current!.canUndo.value).toBe(false)
  expect(api.getWorkflowCatalog).not.toHaveBeenCalled(); expect(api.streamTask).not.toHaveBeenCalled(); expect(api.saveWorkflow).not.toHaveBeenCalled()
})
it('invalidates authoritative declarations on an actual node draft change', async () => {
  await render(); await owner.current!.loadCatalog(); await flushPromises()
  w.getComponent(Workspace).vm.$emit('update:bottomOpen', true); await flushPromises()
  expect(w.get('[data-testid="inspection-authority"]').text()).toContain('权威')
  w.getComponent(Canvas).vm.$emit('select-node', 'fetch'); await flushPromises()
  await w.get('[data-testid="node-name"]').setValue('changed name'); await flushPromises()
  expect(w.get('[data-testid="inspection-authority"]').text()).toContain('暂定')
  expect(owner.current!.catalog.value).toBeNull()
})
it('uses the same explicit audit invocation selected by the run panel, without copying live outputs', async () => {
  api.streamTask.mockImplementation(async (_id, _inputs, receive) => {
    receive({ type: 'task_init', task_id: 'task', seq: 0, run_id: 'root', workflow_id: 'rich', workflow_version: 7 })
    receive({ type: 'node_finished', task_id: 'task', seq: 1, run_id: 'root', execution_id: 'live', node_key: 'fetch', node_type: 'future_plugin', outputs: { answer: 'LIVE_ONLY' } })
    return new Promise(() => {})
  })
  api.getWorkflowRunTree.mockResolvedValue([{ run_id: 'root', workflow_id: 'rich', workflow_version: 7, parent_run_id: null, parent_node_key: null, status: 'success' }])
  api.getWorkflowRun.mockResolvedValue({ id: 1, run_id: 'root', root_run_id: 'root', workflow_id: 'rich', workflow_version: 7, status: 'success', duration_ms: 0, node_count: 1, created_at: '', execution_logs: [], input_data: {}, output_data: { answer: 'ROOT_ONLY' }, nodes: [{ id: 11, run_id: 'root', node_key: 'fetch', node_type: 'future_plugin', status: 'success', iteration_index: 0, attempt: 1, sub_run_id: null, outputs: { answer: 'AUDIT_FIRST' } }] })
  await render(); await w.get('[data-testid="open-task"]').trigger('click'); await flushPromises()
  await w.get('[data-testid="task-input-query"]').setValue('{}'); await w.get('[data-testid="run-task"]').trigger('click'); await flushPromises()
  await w.get('[data-testid="load-run-audit"]').trigger('click'); await flushPromises()
  const auditButton = w.findAll('[data-testid="run-select-instance"]').find(b => b.text().includes('audit'))!
  await auditButton.trigger('click'); await flushPromises()
  await w.get('[data-testid="workspace-bottom-toggle"]').trigger('click'); await w.get('[data-testid="bottom-view-values"]').trigger('click'); await flushPromises()
  await w.get('[data-testid="inspect-expand-outputs"]').trigger('click')
  await w.findAll('[data-testid="inspect-select"]').find(b => b.attributes('data-path') === '["answer"]')!.trigger('click')
  expect(w.get('[data-testid="inspection-value"]').text()).toContain('AUDIT_FIRST')
  expect(w.get('[data-testid="variable-inspector"]').text()).not.toMatch(/ROOT_ONLY|LIVE_ONLY/)
  expect(api.streamTask).toHaveBeenCalledTimes(1); expect(api.saveWorkflow).not.toHaveBeenCalled()
})

it('invalidates authority on input-only field rename and rejects a late catalog response', async () => {
  await render(); await owner.current!.loadCatalog(); await flushPromises()
  w.getComponent(Workspace).vm.$emit('update:bottomOpen', true); await flushPromises()
  expect(w.get('[data-testid="inspection-authority"]').text()).toContain('权威')
  let resolve!: (value: unknown) => void
  api.getWorkflowCatalog.mockReturnValueOnce(new Promise(done => { resolve = done }))
  const pending = owner.current!.loadCatalog()
  w.getComponent(Canvas).vm.$emit('select-node', '__io_input__'); await flushPromises()
  const input = w.get('[data-testid="field-query-key"]')
  ;(input.element as HTMLInputElement).value = 'renamed'
  await input.trigger('input'); await flushPromises()
  expect(owner.current!.definition.value!.inputs[0]!.key).toBe('query')
  resolve({ input: [{ path: ['input', 'query'], type: 'object', description: '' }], sys: [], config: [], state: [], nodes: {} })
  expect(await pending).toBe(false); await flushPromises()
  expect(owner.current!.catalog.value).toBeNull()
  expect(w.get('[data-testid="inspection-authority"]').text()).toContain('暂定')
})

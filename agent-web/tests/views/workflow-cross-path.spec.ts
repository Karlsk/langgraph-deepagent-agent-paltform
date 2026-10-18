// @vitest-environment happy-dom
import descriptorsFixture from '../fixtures/node-descriptors.json'
import { mount, flushPromises } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'
import executableFixture from '../fixtures/workflow-executable-v2'
import type { WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { cloneWorkflow } from '@/workflow/v2Model'
import WorkflowCanvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'
const richWorkflow = executableFixture as WorkflowDefinitionV2DTO
const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), validateWorkflow: vi.fn(), saveWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn(), listNodeDescriptors: vi.fn(), listWorkflows: vi.fn(), listWorkflowVersions: vi.fn(), publishWorkflow: vi.fn(), streamTask: vi.fn(), fetchTaskStreamUpdates: vi.fn(), getWorkflowRunTree: vi.fn(), getWorkflowRun: vi.fn() }))
vi.mock('@/api/workflow', () => api)
vi.mock('vue-router', () => ({ useRoute: () => ({ name: 'workflow-design', params: { workflowId: 'cross_path' } }), useRouter: () => ({ push: vi.fn() }), onBeforeRouteLeave: vi.fn(), onBeforeRouteUpdate: vi.fn() }))
vi.mock('element-plus', () => ({ ElMessage: vi.fn(), ElMessageBox: { confirm: vi.fn() } }))
beforeEach(() => {
  vi.clearAllMocks()
  api.listNodeDescriptors.mockResolvedValue(structuredClone(descriptorsFixture))
  api.getWorkflowCapabilities.mockResolvedValue({ can_edit: true })
  api.listWorkflows.mockResolvedValue([])
  api.listWorkflowVersions.mockResolvedValue({ items: [], total: 0, page: 1, pageSize: 20 })
})
it('walks real designer/canvas DOM through edit, preview, save, publish, task and audit selection', async () => {
  let stored = cloneWorkflow(richWorkflow)
  // Same executable fixture as the guarded DB test; transport is mocked for DOM isolation.
  api.getWorkflow.mockImplementation(() => Promise.resolve(cloneWorkflow(stored)))
  api.validateWorkflow.mockImplementation(({ definition }) => Promise.resolve({ definition: cloneWorkflow(definition), catalog: { sys: [], input: [], config: [], state: [], nodes: {} }, warnings: [] }))
  api.saveWorkflow.mockImplementation((_id, def) => { stored = { ...cloneWorkflow(def), version: 8, status: 'draft' }; return Promise.resolve(cloneWorkflow(stored)) })
  api.publishWorkflow.mockImplementation(() => { stored = { ...stored, version: 9, status: 'published' }; return Promise.resolve({ version: 9, published_at: '2026-09-28' }) })
  api.streamTask.mockImplementation(async (_id, _inputs, onFrame) => {
    onFrame({ type: 'task_init', task_id: 'task-1', seq: 0, run_id: 'audit-root', workflow_id: 'cross_path', workflow_version: 9 })
    onFrame({ type: 'task_result', task_id: 'task-1', seq: 1, run_id: 'audit-root', workflow_version: 9, outputs: { value: [] }, duration_ms: 1 })
    onFrame({ type: 'done', task_id: 'task-1', seq: 2, status: 'success' })
  })
  api.getWorkflowRunTree.mockResolvedValue([{ run_id: 'audit-root', workflow_id: 'cross_path', workflow_version:9, parent_run_id: null, parent_node_key: null }])
  api.getWorkflowRun.mockResolvedValue({workflow_id:'cross_path',run_id:'audit-root',root_run_id:'audit-root',execution_logs:[], nodes: [{ id: 90, run_id: 'audit-root', node_key: 'route', node_type:'python', status: 'success', iteration_index: null, sub_run_id: null }] })
  const wrapper = mount(WorkflowDesignerView, { attachTo: document.body, global: { stubs: { ElDialog: { template: '<div><slot /></div>' } } } })
  await flushPromises()
  expect(wrapper.find('.vue-flow').exists()).toBe(true)
  // 画布展示名：call_child 的 name 是 'same name'，key 不再直接显示
  expect(wrapper.get('[data-testid="loop-boundary-loop"]').text()).toContain('same name')
  const edited = { ...cloneWorkflow(stored), description: 'DOM walk edit' }
  await wrapper.get('[data-testid="workflow-json"]').setValue(JSON.stringify(edited))
  await wrapper.get('[data-testid="preflight-button"]').trigger('click')
  await flushPromises()
  expect(api.saveWorkflow).not.toHaveBeenCalled()
  await wrapper.get('[data-testid="save-button"]').trigger('click')
  await flushPromises()
  expect(api.saveWorkflow).toHaveBeenCalledWith('cross_path', edited)
  expect(stored.nodes).toEqual(edited.nodes)
  expect(stored.edges).toEqual(edited.edges)
  expect(stored.ui_layout).toEqual(edited.ui_layout)
  await wrapper.get('[data-testid="publish-workflow"]').trigger('click')
  await flushPromises()
  expect(wrapper.text()).toContain('已发布 v9')
  await wrapper.get('[data-testid="open-task"]').trigger('click')
  await flushPromises()
  await wrapper.get('[data-testid="task-input-items"]').setValue('["a","b"]')
  await wrapper.get('[data-testid="run-task"]').trigger('click')
  await flushPromises()
  expect(api.streamTask).toHaveBeenCalledWith('cross_path', { items: ['a', 'b'] }, expect.any(Function), expect.anything())
  await wrapper.get('[data-testid="load-overlay"]').trigger('click')
  await flushPromises()
  await wrapper.get('[data-testid="audit-instance"]').trigger('click')
  await flushPromises()
  expect(wrapper.get('[data-testid="run-selected-identity"]').text()).toContain('audit-root / 90')
  expect(wrapper.findComponent(WorkflowCanvas).props('selectedExecutionKey')).toBe('route')
  expect(wrapper.findComponent(WorkflowCanvas).props('executions')).toHaveLength(1)
  api.streamTask.mockImplementationOnce(async (_id, _inputs, onFrame) => {
    onFrame({ type: 'task_init', task_id: 'task-2', seq: 0, run_id: 'next-run', workflow_id: 'cross_path', workflow_version: 9 })
  })
  await wrapper.get('[data-testid="run-task"]').trigger('click')
  await flushPromises()
  expect(wrapper.get('.run-overlay').text()).toContain('next-run')
  expect(wrapper.get('.run-overlay').text()).not.toContain('只读审计 · audit-root')
  expect(wrapper.findComponent(WorkflowCanvas).props('executions')).toHaveLength(0)
  expect(api.saveWorkflow).toHaveBeenCalledTimes(1)
  wrapper.unmount()
})

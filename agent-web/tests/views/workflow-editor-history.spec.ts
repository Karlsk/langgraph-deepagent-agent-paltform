// @vitest-environment happy-dom
import { beforeEach, expect, it, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { richWorkflow } from '../fixtures/workflow-v2'
import { cloneWorkflow } from '@/workflow/v2Model'
import descriptors from '../fixtures/node-descriptors.json'
import { debugDraft, preparedFixture, resultFixture } from '../fixtures/node-debug'
import { projectLiveInstance } from '@/workflow/v2RunOverlay'
import WorkflowActionsV2 from '@/views/workflow/WorkflowActionsV2.vue'
import WorkflowCanvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
import WorkflowWorkspace from '@/views/workflow/WorkflowWorkspace.vue'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'
const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn(), listNodeDescriptors: vi.fn(), prepareNodeDebug: vi.fn(), executeNodeDebug: vi.fn(), getWorkflowRunTree: vi.fn(), getWorkflowRun: vi.fn() }))
vi.mock('@/api/workflow', () => api)
vi.mock('vue-router', () => ({ useRoute: () => ({ name: 'workflow-design', params: { workflowId: 'rich' } }), useRouter: () => ({}), onBeforeRouteLeave: vi.fn(), onBeforeRouteUpdate: vi.fn() }))
vi.mock('element-plus', () => ({ ElMessage: vi.fn(), ElMessageBox: { confirm: vi.fn() } }))
vi.mock('@/views/workflow/canvas/WorkflowCanvas.vue', () => ({ default: { template: '<div tabindex="0" data-testid="history-canvas" />' } }))
beforeEach(() => { vi.resetAllMocks(); api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow)); api.getWorkflowCapabilities.mockResolvedValue({ can_edit: true }); api.listNodeDescriptors.mockResolvedValue(descriptors) })
it.each(['MacIntel', 'Linux x86_64'])('uses platform history keys and preserves native text undo on %s', async platform => {
  vi.spyOn(window.navigator, 'platform', 'get').mockReturnValue(platform)
  const w = mount(WorkflowDesignerView, { attachTo: document.body }); await flushPromises()
  const raw = w.get('[data-testid="workflow-json"]')
  await raw.setValue(JSON.stringify({ ...richWorkflow, name: 'Changed' }))
  const canvas = w.get('[data-testid="history-canvas"]')
  const keys = platform === 'MacIntel' ? { metaKey: true } : { ctrlKey: true }
  await canvas.trigger('keydown', { key: 'z', ...keys }); await flushPromises()
  expect(JSON.parse((raw.element as HTMLTextAreaElement).value).name).toBe('Rich')
  await canvas.trigger('keydown', { key: 'z', shiftKey: true, ...keys }); await flushPromises()
  expect(JSON.parse((raw.element as HTMLTextAreaElement).value).name).toBe('Changed')
  const native = new KeyboardEvent('keydown', { key: 'z', ...keys, bubbles: true, cancelable: true })
  raw.element.dispatchEvent(native); await flushPromises()
  expect(native.defaultPrevented).toBe(false)
  expect(JSON.parse((raw.element as HTMLTextAreaElement).value).name).toBe('Changed')
  await canvas.trigger('keydown', { key: 'z', isComposing: true, ...keys })
  expect(JSON.parse((raw.element as HTMLTextAreaElement).value).name).toBe('Changed')
  const composing = new Event('compositionstart', { bubbles: true })
  raw.element.dispatchEvent(composing); await flushPromises()
  expect(w.get('[data-testid="editor-undo"]').attributes('disabled')).toBeDefined()
  raw.element.dispatchEvent(new Event('compositionend', { bubbles: true })); await flushPromises()
  await w.get('[data-testid="editor-undo"]').trigger('click')
  expect(JSON.parse((raw.element as HTMLTextAreaElement).value).name).toBe('Rich')
  w.unmount(); vi.restoreAllMocks()
})

it('debug, live events and completed audit reads never create document history', async () => {
  api.getWorkflow.mockResolvedValueOnce(debugDraft())
  api.prepareNodeDebug.mockResolvedValue(preparedFixture())
  api.executeNodeDebug.mockResolvedValue(resultFixture())
  api.getWorkflowRunTree.mockResolvedValue([{ run_id: 'run', workflow_id: 'rich', workflow_version: 7, parent_run_id: null, parent_node_key: null, status: 'success' }])
  api.getWorkflowRun.mockResolvedValue({workflow_id:'rich',run_id:'run',root_run_id:'run',execution_logs:[], nodes: [{ id: 1, run_id: 'run', node_key: 'fetch', node_type: 'python', status: 'success', iteration_index: 0, sub_run_id: null }] })
  const w = mount(WorkflowDesignerView, { attachTo: document.body }); await flushPromises()
  const read = () => (w.get('[data-testid="workflow-json"]').element as HTMLTextAreaElement).value
  const original = read()
  w.getComponent(WorkflowCanvas).vm.$emit('select-node', 'fetch'); await flushPromises()
  await w.get('[data-testid="open-node-debug"]').trigger('click'); await flushPromises()
  await w.get('[data-testid="debug-prepare"]').trigger('click'); await flushPromises()
  await w.get('[data-testid="debug-binding-0"]').setValue('{"text":"sample"}')
  await w.get('[data-testid="debug-execute"]').trigger('click'); await flushPromises()
  expect(w.get('[data-testid="debug-result"]').text()).toContain('42')
  w.getComponent(WorkflowWorkspace).vm.$emit('update:rightOpen', false); await flushPromises()
  const execution = projectLiveInstance({ type: 'node_finished', run_id: 'run', execution_id: 'e1', node_key: 'fetch', node_type: 'python', status: 'success', iteration_index: 0 })!
  const task=w.getComponent(WorkflowActionsV2).props('taskController')!;task.definition.value=debugDraft();task.rootRunId.value='run';task.workflowVersion.value=7;task.instances.value=[execution];await flushPromises()
  await w.get('[data-testid="load-overlay"]').trigger('click'); await flushPromises()
  expect(w.findAll('[data-testid="audit-instance"]')).toHaveLength(1)
  expect(read()).toBe(original)
  expect(w.get('[data-testid="editor-undo"]').attributes('disabled')).toBeDefined()
  w.unmount()
})

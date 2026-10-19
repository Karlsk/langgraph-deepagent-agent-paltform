// @vitest-environment happy-dom
import { Window } from 'happy-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import type { StreamEvent } from '@/types'
import { installTheme, useTheme } from '@/composables/useTheme'
import { cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from '../fixtures/workflow-v2'
import descriptors from '../fixtures/node-descriptors.json'
import WorkflowDesignerView from '@/views/workflow/WorkflowDesignerView.vue'
import WorkflowCanvas from '@/views/workflow/canvas/WorkflowCanvas.vue'
import WorkflowWorkspace from '@/views/workflow/WorkflowWorkspace.vue'
import NodeConfigPanel from '@/views/workflow/panel/NodeConfigPanel.vue'
import WorkflowExecuteDialog from '@/views/workflow/WorkflowExecuteDialog.vue'
import WorkflowMonitoringView from '@/views/workflow/WorkflowMonitoringView.vue'
const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), getWorkflowCapabilities: vi.fn(), listNodeDescriptors: vi.fn(), listWorkflows: vi.fn(), getWorkflowStatistics: vi.fn(), streamTask: vi.fn(), fetchTaskStreamUpdates: vi.fn(), getWorkflowRunTree: vi.fn(), saveWorkflow: vi.fn() }))
const charts = vi.hoisted(() => ({ init: vi.fn(() => ({ setOption: vi.fn(), resize: vi.fn(), dispose: vi.fn() })), use: vi.fn() }))
vi.mock('@/api/workflow', () => api)
vi.mock('@/utils/authStorage', async original => ({ ...await original<typeof import('@/utils/authStorage')>(), getUser: () => ({ id: 5 }) }))
vi.mock('vue-router', () => ({ useRoute: () => ({ name: 'workflow-design', params: { workflowId: 'rich' } }), useRouter: () => ({}), onBeforeRouteLeave: vi.fn(), onBeforeRouteUpdate: vi.fn() }))
vi.mock('element-plus', () => ({ ElMessage: vi.fn(), ElMessageBox: { confirm: vi.fn() } }))
vi.mock('@/views/workflow/canvas/WorkflowCanvas.vue', () => ({ default: { template: '<div tabindex="0" data-testid="theme-canvas" />' } }))
vi.mock('echarts/core', () => charts)
vi.mock('echarts/charts', () => ({ LineChart: {} }))
vi.mock('echarts/components', () => ({ GridComponent: {}, TooltipComponent: {} }))
vi.mock('echarts/renderers', () => ({ CanvasRenderer: {} }))
let release: () => void
enableAutoUnmount(afterEach)
beforeEach(() => {
  vi.clearAllMocks()
  const browser = new Window({ url: 'http://localhost' })
  vi.stubGlobal('localStorage', browser.localStorage)
  vi.stubGlobal('sessionStorage', browser.sessionStorage)
  localStorage.setItem('agent-web.theme', 'light')
  release = installTheme()
  api.getWorkflow.mockResolvedValue(cloneWorkflow(richWorkflow))
  api.getWorkflowCapabilities.mockResolvedValue({ can_edit: true })
  api.listNodeDescriptors.mockResolvedValue(descriptors)
  api.listWorkflows.mockResolvedValue([{ workflow_id: 'rich', name: 'Rich', version: 7, kind: 'task', node_count: 3, entry_point: 'fetch' }])
})
afterEach(() => { release(); vi.useRealTimers(); vi.unstubAllGlobals() })
it('keeps the selected node, invalid raw text, focus and the one document edit across a theme switch', async () => {
  const w = mount(WorkflowDesignerView, { attachTo: document.body }); await flushPromises()
  const raw = w.get('[data-testid="workflow-json"]')
  const edited = { ...richWorkflow, description: 'edited' }
  await raw.setValue(JSON.stringify(edited)); await flushPromises()
  w.getComponent(WorkflowCanvas).vm.$emit('select-node', 'fetch'); await flushPromises()
  const panel = w.getComponent(NodeConfigPanel)
  const currentNode = panel.props('node')
  await raw.setValue('{"unfinished"')
  const input = raw.element as HTMLTextAreaElement
  input.focus(); input.setSelectionRange(2, 6)
  useTheme().toggleTheme(); await flushPromises()
  expect(raw.element).toBe(input)
  expect(input.value).toBe('{"unfinished"')
  expect(document.activeElement).toBe(input)
  expect([input.selectionStart, input.selectionEnd]).toEqual([2, 6])
  expect(w.getComponent(NodeConfigPanel).props('node')).toEqual(currentNode)
  expect(w.get('[data-testid="field-errors"]').text()).toContain('JSON')
  expect(w.get('[data-testid="designer-save-state"]').text()).toContain('未保存')
  expect(api.getWorkflow).toHaveBeenCalledTimes(1)
  expect(api.saveWorkflow).not.toHaveBeenCalled()
  await raw.setValue(JSON.stringify(edited)); await flushPromises()
  w.getComponent(WorkflowWorkspace).vm.$emit('update:rightOpen', false); await flushPromises()
  await w.get('[data-testid="editor-undo"]').trigger('click'); await flushPromises()
  expect(JSON.parse(input.value).description).toBe('description')
})
it('continues the same task and contiguous gap replay when the theme changes between frames', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  const init: StreamEvent = { type: 'task_init', task_id: 'task', seq: 0, run_id: 'root', workflow_version: 7 }
  const started: StreamEvent = { type: 'node_started', task_id: 'task', seq: 1, run_id: 'root', execution_id: 'e1', node_key: 'fetch', node_type: 'python' }
  const finished: StreamEvent = { type: 'node_finished', task_id: 'task', seq: 2, run_id: 'root', execution_id: 'e1', node_key: 'fetch', node_type: 'python', status: 'success', outputs: { answer: 'step' } }
  api.streamTask.mockImplementation(async (_id, _inputs, accept) => { accept(init); accept(finished); accept(finished) })
  api.fetchTaskStreamUpdates.mockResolvedValue({ status: 'success', replay_state: 'complete', events: [started, finished, { type: 'task_result', task_id: 'task', seq: 3, run_id: 'root', workflow_version: 7, outputs: { answer: 'final' } }, { type: 'done', task_id: 'task', seq: 4, status: 'success' }] })
  const w = mount(WorkflowExecuteDialog, { props: { modelValue: true, workflowId: 'rich' }, global: { stubs: { ElDialog: { template: '<div><slot /></div>' } } } }); await flushPromises()
  await w.get('[data-testid="task-input-query"]').setValue('{}')
  await w.get('[data-testid="run-task"]').trigger('click'); await flushPromises()
  useTheme().toggleTheme(); await flushPromises()
  await vi.advanceTimersByTimeAsync(1000); await flushPromises()
  expect(api.fetchTaskStreamUpdates).toHaveBeenCalledExactlyOnceWith('rich', 'task', 1, expect.any(AbortSignal))
  expect(api.streamTask).toHaveBeenCalledTimes(1)
  expect(api.getWorkflow).toHaveBeenCalledTimes(1)
  expect(w.text()).toContain('final')
  expect(w.emitted('executed')).toHaveLength(1)
  const live = w.emitted('live')?.at(-1)?.[0] as { instances: { instance_id: string; status: string }[] }
  expect(live.instances.map(row => [row.instance_id, row.status])).toEqual([['root:e1', 'success']])
})
it('keeps the same four chart hosts and data request while repeatedly switching the monitoring theme', async () => {
  api.getWorkflowStatistics.mockResolvedValue({ workflow_id: 'rich', days: 7, labels: ['2026-10-16'], runs: [1], active_users: [1], token_cost: [0], avg_runs_per_user: [1], totals: { runs: 1, active_users: 1, token_cost: 0, avg_runs_per_user: 1 } })
  const w = mount(WorkflowMonitoringView); await flushPromises()
  const hosts = w.findAll('[data-testid="echart-canvas"]').map(node => node.element)
  const initCount = charts.init.mock.calls.length
  const activeCharts = charts.init.mock.results.slice(-4).map(entry => entry.value)
  for (let n = 0; n < 4; n++) { useTheme().toggleTheme(); await flushPromises() }
  expect(w.findAll('[data-testid="echart-canvas"]').map(node => node.element)).toEqual(hosts)
  expect(hosts).toHaveLength(4)
  expect(w.findAll('[data-testid="echart-total"]').map(node => node.text())).toEqual(['1', '1', '0', '1'])
  expect(api.getWorkflowStatistics).toHaveBeenCalledExactlyOnceWith('rich', 7, expect.any(AbortSignal))
  expect(charts.init).toHaveBeenCalledTimes(initCount)
  for (const chart of activeCharts) { expect(chart.setOption).toHaveBeenCalledTimes(5); expect(chart.dispose).not.toHaveBeenCalled() }
})

// @vitest-environment happy-dom
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { beforeEach, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import WorkflowExecuteDialog from '@/views/workflow/WorkflowExecuteDialog.vue'
import { projectLiveInstance } from '@/workflow/v2RunOverlay'
import { richWorkflow } from '../fixtures/workflow-v2'
import type { StreamEvent } from '@/types'

const initialTaskFrame = JSON.parse(readFileSync(resolve(__dirname, '../fixtures/workflow-task-init.json'), 'utf8')) as StreamEvent

const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), streamTask: vi.fn(), fetchTaskStreamUpdates: vi.fn(), getWorkflowRunTree: vi.fn() }))
const auth = vi.hoisted(() => ({ ownerId: 5 }))
vi.mock('@/api/workflow', () => api)
vi.mock('@/utils/authStorage', () => ({ getUser: () => ({ id: auth.ownerId }) }))
const stubs = { ElDialog: { template: '<div><slot /></div>' } }
const frame = (seq: number, type: StreamEvent['type'], extra: Partial<StreamEvent> = {}): StreamEvent => ({ task_id: 'task-1', seq, type, ...extra })

beforeEach(() => {
  vi.clearAllMocks()
  sessionStorage.clear()
  api.getWorkflow.mockResolvedValue(richWorkflow)
  api.streamTask.mockResolvedValue(undefined)
  api.fetchTaskStreamUpdates.mockReset().mockResolvedValue({ events: [], status: 'running', next_cursor: 0, replay_state: 'pending' })
  api.getWorkflowRunTree.mockResolvedValue([])
})

it('replays a stored task from cursor zero only after authorized updates return', async () => {
  sessionStorage.setItem('workflow-task:rich', JSON.stringify({ taskId: 'task-1', workflowId: 'rich', runId: 'root', workflowVersion: 7, ownerId: 5 }))
  let authorize!: (value: unknown) => void
  api.fetchTaskStreamUpdates.mockReturnValue(new Promise(resolve => { authorize = resolve }))
  const wrapper = mount(WorkflowExecuteDialog, { props: { modelValue: true, workflowId: 'rich' }, global: { stubs } })
  await flushPromises()
  expect(api.fetchTaskStreamUpdates).toHaveBeenCalledWith('rich', 'task-1', 0, expect.any(AbortSignal))
  expect(wrapper.text()).not.toContain('private-output')
  authorize({ events: [
    { ...initialTaskFrame, type: 'task_init' },
    frame(1, 'task_result', { run_id: 'root', workflow_version: 7, outputs: { value: 'private-output' } }),
    frame(2, 'done', { status: 'success' }),
  ], status: 'done', replay_state: 'complete', next_cursor: 3 })
  await flushPromises()
  expect(wrapper.text()).toContain('private-output')
  wrapper.unmount()
})

it('uses the exact saved root only after authorized audit succeeds when replay expired', async () => {
  sessionStorage.setItem('workflow-task:rich', JSON.stringify({ taskId: 'expired', workflowId: 'rich', runId: 'root-exact', workflowVersion: 7, ownerId: 5 }))
  api.fetchTaskStreamUpdates.mockRejectedValue({ response: { status: 404 } })
  api.getWorkflowRunTree.mockResolvedValue([{ run_id: 'root-exact', workflow_id: 'rich', workflow_version: 7, status: 'success' }])
  const wrapper = mount(WorkflowExecuteDialog, { props: { modelValue: true, workflowId: 'rich' }, global: { stubs } })
  await flushPromises()
  expect(api.getWorkflowRunTree).toHaveBeenCalledWith('rich', 'root-exact', expect.any(AbortSignal))
  expect(wrapper.text()).toContain('过程补读不完整')
  expect(wrapper.text()).toContain('root-exact')
  expect(wrapper.find('h3').exists()).toBe(false)
  wrapper.unmount()
})

it('does not fetch or reveal another owner’s stored task', async () => {
  sessionStorage.setItem('workflow-task:rich', JSON.stringify({ taskId: 'other', workflowId: 'rich', runId: 'secret-root', workflowVersion: 7, ownerId: 99 }))
  const wrapper = mount(WorkflowExecuteDialog, { props: { modelValue: true, workflowId: 'rich' }, global: { stubs } })
  await flushPromises()
  expect(api.fetchTaskStreamUpdates).not.toHaveBeenCalled()
  expect(api.getWorkflowRunTree).not.toHaveBeenCalled()
  expect(wrapper.text()).not.toContain('secret-root')
  expect(sessionStorage.getItem('workflow-task:rich')).toBeNull()
  wrapper.unmount()
})

it('rejects a stored root pair that differs from the authorized replay', async () => {
  sessionStorage.setItem('workflow-task:rich', JSON.stringify({ taskId: 'task-1', workflowId: 'rich', runId: 'saved-root', workflowVersion: 7, ownerId: 5 }))
  api.fetchTaskStreamUpdates.mockResolvedValue({ events: [
    frame(0, 'task_init', { run_id: 'different-root', workflow_id: 'rich', workflow_version: 7 }),
    frame(1, 'task_result', { run_id: 'different-root', workflow_version: 7, outputs: { secret: true } }),
    frame(2, 'done', { status: 'success' }),
  ], status: 'done', replay_state: 'complete', next_cursor: 3 })
  const wrapper = mount(WorkflowExecuteDialog, { props: { modelValue: true, workflowId: 'rich' }, global: { stubs } })
  await flushPromises()
  expect(wrapper.text()).not.toContain('different-root')
  expect(wrapper.text()).not.toContain('secret')
  expect(sessionStorage.getItem('workflow-task:rich')).toBeNull()
  wrapper.unmount()
})

it('uses stable node location and distinct runtime identities for repeated, parallel, and child executions', () => {
  const first = projectLiveInstance(frame(1, 'node_started', { run_id: 'root', execution_id: 'e1', node_key: 'loop', node_type: 'loop', iteration_index: 0 }))
  const second = projectLiveInstance(frame(2, 'node_finished', { run_id: 'root', execution_id: 'e2', node_key: 'loop', node_type: 'loop', iteration_index: 1, status: 'success', duration_ms: 5, outputs: { value: 'safe' } }))
  const child = projectLiveInstance(frame(3, 'node_started', { run_id: 'child', execution_id: 'e1', node_key: 'loop', node_type: 'loop' }))
  expect(first).toMatchObject({ canvas_key: 'loop', instance_id: 'root:e1', status: 'running', iteration_index: 0 })
  expect(second).toMatchObject({ canvas_key: 'loop', instance_id: 'root:e2', status: 'success', duration_ms: 5, outputs: { value: 'safe' } })
  expect(child?.instance_id).toBe('child:e1')
})

it('places nested child execution on its root caller while preserving child lineage', async () => {
  api.streamTask.mockImplementation(async (_id, _inputs, onFrame) => {
    onFrame({ ...initialTaskFrame, type: 'task_init' })
    onFrame(frame(1, 'run_started', { run_id: 'child', parent_run_id: 'root', parent_node_key: 'caller', workflow_id: 'nested' }))
    onFrame(frame(2, 'run_started', { run_id: 'grandchild', parent_run_id: 'child', parent_node_key: 'nested', workflow_id: 'deep' }))
    onFrame(frame(3, 'node_finished', { run_id: 'grandchild', execution_id: 'e1', node_key: 'inside', node_type: 'http', status: 'success', sub_run_id: 'next', outputs: { safe: true } }))
    onFrame(frame(4, 'task_result', { run_id: 'root', workflow_version: 7, outputs: {} }))
    onFrame(frame(5, 'done', { status: 'success' }))
  })
  const wrapper = mount(WorkflowExecuteDialog, { props: { modelValue: true, workflowId: 'rich' }, global: { stubs } })
  await flushPromises()
  await wrapper.get('[data-testid="task-input-query"]').setValue('{}')
  await wrapper.get('[data-testid="run-task"]').trigger('click')
  await flushPromises()
  expect(wrapper.emitted('live')?.at(-1)?.[0]).toMatchObject({ instances: [expect.objectContaining({
    instance_id: 'grandchild:e1', canvas_key: 'caller', parent_run_id: 'child', parent_node_key: 'nested', sub_run_id: 'next',
  })] })
  wrapper.unmount()
})

it('streams task events into canvas instances and preserves full business outputs and audit link', async () => {
  api.streamTask.mockImplementation(async (_id, _inputs, onFrame) => {
    onFrame({ ...initialTaskFrame, type: 'task_init' })
    onFrame(frame(1, 'node_started', { run_id: 'root', execution_id: 'e1', node_key: 'first', node_type: 'llm' }))
    onFrame(frame(2, 'node_finished', { run_id: 'root', execution_id: 'e1', node_key: 'first', node_type: 'llm', status: 'success', duration_ms: 9, outputs: { short: 'safe' } }))
    onFrame(frame(3, 'task_result', { run_id: 'root', workflow_version: 7, duration_ms: 11, outputs: { full: 'business-output' } }))
    onFrame(frame(4, 'done', { status: 'success' }))
  })
  const wrapper = mount(WorkflowExecuteDialog, { props: { modelValue: true, workflowId: 'rich' }, global: { stubs } })
  await flushPromises()
  await wrapper.get('[data-testid="task-input-query"]').setValue('{}')
  await wrapper.get('[data-testid="run-task"]').trigger('click')
  await flushPromises()
  expect(api.streamTask).toHaveBeenCalledWith('rich', { query: {} }, expect.any(Function), expect.anything())
  expect(wrapper.emitted('live')?.at(-1)?.[0]).toMatchObject({ instances: [expect.objectContaining({ instance_id: 'root:e1', status: 'success' })] })
  expect(wrapper.text()).toContain('business-output')
  expect(wrapper.find('[data-testid="run-tree-link"]').exists()).toBe(true)
})

it('shows prestream field errors in the existing form', async () => {
  api.streamTask.mockRejectedValue({ response: { status: 422, data: { data: { metadata: { issues: [{ field: 'query/text', message: '必填字段' }] } } } } })
  const wrapper = mount(WorkflowExecuteDialog, { props: { modelValue: true, workflowId: 'rich' }, global: { stubs } })
  await flushPromises()
  await wrapper.get('[data-testid="task-input-query"]').setValue('{}')
  await wrapper.get('[data-testid="run-task"]').trigger('click')
  await flushPromises()
  expect(wrapper.text()).toContain('query/text')
  expect(wrapper.text()).toContain('必填字段')
})

it('fills a 10-to-12 gap from the last contiguous cursor and displays each instance once', async () => {
  vi.useFakeTimers()
  try {
    api.streamTask.mockImplementation(async (_id, _inputs, onFrame) => {
      onFrame({ ...initialTaskFrame, type: 'task_init' })
      for (let seq = 1; seq <= 10; seq++) onFrame(frame(seq, 'run_started', { run_id: 'root', workflow_id: 'rich' }))
      onFrame(frame(12, 'node_finished', { run_id: 'root', execution_id: 'e1', node_key: 'first', node_type: 'llm', status: 'success' }))
    })
    api.fetchTaskStreamUpdates.mockResolvedValue({ events: [
      frame(11, 'node_started', { run_id: 'root', execution_id: 'e1', node_key: 'first', node_type: 'llm' }),
      frame(12, 'node_finished', { run_id: 'root', execution_id: 'e1', node_key: 'first', node_type: 'llm', status: 'success' }),
      frame(13, 'task_result', { run_id: 'root', workflow_version: 7, outputs: { full: 'intact' } }),
      frame(14, 'done', { status: 'success' }),
    ], status: 'done', next_cursor: 15, replay_state: 'complete' })
    const wrapper = mount(WorkflowExecuteDialog, { props: { modelValue: true, workflowId: 'rich' }, global: { stubs } })
    await flushPromises()
    await wrapper.get('[data-testid="task-input-query"]').setValue('{}')
    await wrapper.get('[data-testid="run-task"]').trigger('click')
    await vi.advanceTimersByTimeAsync(1000)
    await flushPromises()
    expect(api.fetchTaskStreamUpdates).toHaveBeenCalledWith('rich', 'task-1', 11, expect.any(AbortSignal))
    expect(wrapper.emitted('live')?.at(-1)?.[0]).toMatchObject({ instances: [expect.objectContaining({ instance_id: 'root:e1', status: 'success' })] })
    expect(wrapper.text()).toContain('intact')
    wrapper.unmount()
  } finally { vi.useRealTimers() }
})

it('keeps incomplete replay as an audit recovery without guessing a final result', async () => {
  vi.useFakeTimers()
  try {
    api.streamTask.mockImplementation(async (_id, _inputs, onFrame) => { onFrame(frame(0, 'task_init', { run_id: 'root', workflow_id: 'rich' })) })
    api.fetchTaskStreamUpdates.mockReset().mockResolvedValue({ events: [], status: 'running', next_cursor: 1, replay_state: 'incomplete', replay_incomplete: true })
    const wrapper = mount(WorkflowExecuteDialog, { props: { modelValue: true, workflowId: 'rich' }, global: { stubs } })
    await flushPromises()
    await wrapper.get('[data-testid="task-input-query"]').setValue('{}')
    await wrapper.get('[data-testid="run-task"]').trigger('click')
    await vi.advanceTimersByTimeAsync(1000)
    await flushPromises()
    expect(wrapper.text()).toContain('过程补读不完整')
    expect(wrapper.find('h3').exists()).toBe(false)
    await wrapper.get('[data-testid="run-tree-link"]').trigger('click')
    expect(api.getWorkflowRunTree).toHaveBeenCalledWith('rich', 'root', expect.any(AbortSignal))
    wrapper.unmount()
  } finally { vi.useRealTimers() }
})

it('keeps contiguous full task outputs visible when done is unavailable and replay is incomplete', async () => {
  api.streamTask.mockImplementation(async (_id, _inputs, onFrame) => {
    onFrame({ ...initialTaskFrame, type: 'task_init' })
    onFrame(frame(1, 'task_result', { run_id: 'root', workflow_version: 7, outputs: { full: 'business-output' }, replay_incomplete: true }))
  })
  const wrapper = mount(WorkflowExecuteDialog, { props: { modelValue: true, workflowId: 'rich' }, global: { stubs } })
  await flushPromises()
  await wrapper.get('[data-testid="task-input-query"]').setValue('{}')
  await wrapper.get('[data-testid="run-task"]').trigger('click')
  await flushPromises()
  expect(wrapper.text()).toContain('business-output')
  expect(wrapper.text()).toContain('过程补读不完整')
  expect(wrapper.get('[data-testid="delivery-status"]').text()).toContain('交付终态未确认')
  expect(wrapper.find('[data-testid="run-tree-link"]').exists()).toBe(true)
  expect(wrapper.emitted('executed')?.[0]?.[0]).toMatchObject({ run_id: 'root', outputs: { full: 'business-output' } })
  wrapper.unmount()
})

it('ignores late callbacks and old poll completions after close and a new run of the same workflow', async () => {
  let oldFrame!: (event: ReturnType<typeof frame>) => void
  let resolveOldPoll!: (value: unknown) => void
  api.streamTask.mockImplementationOnce(async (_id, _inputs, onFrame) => {
    oldFrame = onFrame
    onFrame(frame(0, 'task_init', { run_id: 'old', workflow_id: 'rich' }))
  }).mockImplementationOnce(async (_id, _inputs, onFrame) => {
    onFrame({ ...frame(0, 'task_init', { run_id: 'new', workflow_id: 'rich' }), task_id: 'task-2' })
    onFrame({ ...frame(1, 'task_result', { run_id: 'new', workflow_version: 7, outputs: { fresh: true } }), task_id: 'task-2' })
    onFrame({ ...frame(2, 'done', { status: 'success' }), task_id: 'task-2' })
  })
  api.fetchTaskStreamUpdates.mockReturnValueOnce(new Promise(resolve => { resolveOldPoll = resolve }))
  vi.useFakeTimers()
  try {
    const wrapper = mount(WorkflowExecuteDialog, { props: { modelValue: true, workflowId: 'rich' }, global: { stubs } })
    await flushPromises()
    await wrapper.get('[data-testid="task-input-query"]').setValue('{}')
    await wrapper.get('[data-testid="run-task"]').trigger('click')
    await vi.advanceTimersByTimeAsync(1000)
    await wrapper.setProps({ modelValue: false })
    await wrapper.setProps({ modelValue: true })
    await flushPromises()
    await wrapper.get('[data-testid="task-input-query"]').setValue('{}')
    await wrapper.get('[data-testid="run-task"]').trigger('click')
    oldFrame(frame(1, 'task_result', { run_id: 'old', workflow_version: 7, outputs: { stale: true } }))
    resolveOldPoll({ events: [frame(1, 'task_result', { run_id: 'old', workflow_version: 7, outputs: { stale: true } })], status: 'done', replay_state: 'complete' })
    await flushPromises()
    expect(wrapper.text()).toContain('fresh')
    expect(wrapper.text()).not.toContain('stale')
    wrapper.unmount()
  } finally { vi.useRealTimers() }
})

it('keeps an A-to-B-to-A navigation generation separate from the original A stream', async () => {
  let oldFrame!: (event: StreamEvent) => void
  api.getWorkflow.mockImplementation(async id => ({ ...richWorkflow, workflow_id: id }))
  api.streamTask.mockImplementationOnce(async (_id, _inputs, onFrame) => {
    oldFrame = onFrame
    onFrame(frame(0, 'task_init', { run_id: 'old', workflow_id: 'rich' }))
  }).mockImplementationOnce(async (_id, _inputs, onFrame) => {
    onFrame({ ...frame(0, 'task_init', { run_id: 'new', workflow_id: 'rich' }), task_id: 'task-2' })
    onFrame({ ...frame(1, 'task_result', { run_id: 'new', workflow_version: 7, outputs: { fresh: true } }), task_id: 'task-2' })
    onFrame({ ...frame(2, 'done', { status: 'success' }), task_id: 'task-2' })
  })
  const wrapper = mount(WorkflowExecuteDialog, { props: { modelValue: true, workflowId: 'rich' }, global: { stubs } })
  await flushPromises()
  await wrapper.get('[data-testid="task-input-query"]').setValue('{}')
  await wrapper.get('[data-testid="run-task"]').trigger('click')
  await wrapper.setProps({ workflowId: 'other' })
  await wrapper.setProps({ workflowId: 'rich' })
  await flushPromises()
  await wrapper.get('[data-testid="task-input-query"]').setValue('{}')
  await wrapper.get('[data-testid="run-task"]').trigger('click')
  oldFrame(frame(1, 'task_result', { run_id: 'old', workflow_version: 7, outputs: { stale: true } }))
  oldFrame(frame(2, 'done', { status: 'success' }))
  await flushPromises()
  expect(wrapper.text()).toContain('fresh')
  expect(wrapper.text()).not.toContain('stale')
  wrapper.unmount()
})


it('restores a pending backend prefix and polls the next contiguous frame without rerunning', async () => {
  vi.useFakeTimers()
  sessionStorage.setItem('workflow-task:rich', JSON.stringify({ taskId: 'task-1', workflowId: 'rich', runId: 'root', workflowVersion: 7, ownerId: 5 }))
  api.fetchTaskStreamUpdates.mockResolvedValueOnce({ events: [initialTaskFrame], status: 'running', run_id: 'root', replay_state: 'pending', next_cursor: 1 })
    .mockResolvedValueOnce({ events: [
      frame(1, 'task_result', { run_id: 'root', workflow_version: 7, outputs: { value: 'completed-after-refresh' } }),
      frame(2, 'done', { status: 'success' }),
    ], run_id: 'root', status: 'done', replay_state: 'complete', next_cursor: 3 })
  const wrapper = mount(WorkflowExecuteDialog, { props: { modelValue: true, workflowId: 'rich' }, global: { stubs } })
  try {
    await flushPromises()
    expect(wrapper.emitted('live')?.at(-1)?.[0]).toMatchObject({ runId: 'root', workflowVersion: 7, active: true })
    await vi.advanceTimersByTimeAsync(1000)
    await flushPromises()
    expect(api.fetchTaskStreamUpdates).toHaveBeenLastCalledWith('rich', 'task-1', 1, expect.any(AbortSignal))
    expect(wrapper.text()).toContain('completed-after-refresh')
    expect(api.streamTask).not.toHaveBeenCalled()
  } finally { wrapper.unmount(); vi.useRealTimers() }
})

it.each([
  { task_id: 'different-task' }, { run_id: 'different-root' }, { workflow_version: 8 }, { workflow_id: 'different-workflow' },
])('rejects backend replay with mismatched saved identity %j', async mismatch => {
  sessionStorage.setItem('workflow-task:rich', JSON.stringify({ taskId: 'task-1', workflowId: 'rich', runId: 'root', workflowVersion: 7, ownerId: 5 }))
  api.fetchTaskStreamUpdates.mockResolvedValue({ events: [{ ...initialTaskFrame, ...mismatch }], status: 'running', run_id: 'root', replay_state: 'pending', next_cursor: 1 })
  const wrapper = mount(WorkflowExecuteDialog, { props: { modelValue: true, workflowId: 'rich' }, global: { stubs } })
  await flushPromises()
  expect(wrapper.emitted('live')).toBeUndefined()
  expect(sessionStorage.getItem('workflow-task:rich')).toBeNull()
  wrapper.unmount()
})

it('rejects a replay response whose authorized root disagrees with the saved root', async () => {
  sessionStorage.setItem('workflow-task:rich', JSON.stringify({ taskId: 'task-1', workflowId: 'rich', runId: 'root', workflowVersion: 7, ownerId: 5 }))
  api.fetchTaskStreamUpdates.mockResolvedValue({ events: [initialTaskFrame], status: 'running', run_id: 'other-root', replay_state: 'pending', next_cursor: 1 })
  const wrapper = mount(WorkflowExecuteDialog, { props: { modelValue: true, workflowId: 'rich' }, global: { stubs } })
  await flushPromises()
  expect(wrapper.emitted('live')).toBeUndefined()
  expect(sessionStorage.getItem('workflow-task:rich')).toBeNull()
  wrapper.unmount()
})

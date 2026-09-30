// @vitest-environment happy-dom
import { afterEach, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { ref } from 'vue'
import { useChatStream } from '@/composables/useChatStream'
import WorkflowExecuteDialog from '@/views/workflow/WorkflowExecuteDialog.vue'
import { richWorkflow } from '../fixtures/workflow-v2'
import type { StreamEvent } from '@/types'

const api = vi.hoisted(() => ({ getWorkflow: vi.fn(), streamTask: vi.fn(), fetchTaskStreamUpdates: vi.fn(), getWorkflowRunTree: vi.fn(), sseFetch: vi.fn() }))
vi.mock('@/api/workflow', () => api)
vi.mock('@/utils/sse', () => ({ sseFetch: api.sseFetch }))
vi.mock('@/utils/authStorage', () => ({ getUser: () => ({ id: 5 }) }))
vi.mock('@/api/chat', () => ({ fetchTaskUpdates: vi.fn(), fetchMessages: vi.fn(), fetchTaskStatus: vi.fn() }))
afterEach(() => { vi.clearAllMocks(); sessionStorage.clear() })

it('chat and task retain repeated-node identities through duplicate and reordered transport', async () => {
  const prefix: StreamEvent[] = [
    { type: 'task_init', task_id: 't', seq: 0, run_id: 'root', workflow_id: 'rich', workflow_version: 7 },
    { type: 'node_started', task_id: 't', seq: 1, run_id: 'root', execution_id: 'e1', node_key: 'repeat', node_type: 'llm', display_kind: 'llm' },
    { type: 'node_started', task_id: 't', seq: 2, run_id: 'root', execution_id: 'e2', node_key: 'repeat', node_type: 'llm', display_kind: 'llm' },
    { type: 'node_finished', task_id: 't', seq: 3, run_id: 'root', execution_id: 'e2', node_key: 'repeat', node_type: 'llm', display_kind: 'llm', status: 'success', outputs: { response: 'second-process' } },
    { type: 'node_finished', task_id: 't', seq: 4, run_id: 'root', execution_id: 'e1', node_key: 'repeat', node_type: 'llm', display_kind: 'llm', status: 'success', outputs: { response: 'first-process' } },
  ]
  const transport = [prefix[0]!, prefix[2]!, prefix[1]!, prefix[2]!, prefix[4]!, prefix[3]!]
  api.sseFetch.mockImplementation(async ({ onEvent }) => {
    for (const frame of [...transport,
      { type: 'answer_final', task_id: 't', seq: 5, content: 'authoritative-answer' },
      { type: 'done', task_id: 't', seq: 6, status: 'success' },
    ]) onEvent(JSON.stringify(frame))
  })
  const chat = useChatStream(ref('s'))
  await chat.send('question')
  expect(chat.items.value.filter(x => x.kind === 'workflow_node').map(x => x.executionId)).toEqual(['e2', 'e1'])
  expect(chat.items.value.filter(x => x.kind === 'message' && x.role === 'assistant').map(x => x.content)).toEqual(['authoritative-answer'])
  api.getWorkflow.mockResolvedValue(richWorkflow)
  api.streamTask.mockImplementation(async (_id, _inputs, onFrame) => {
    for (const frame of [...transport,
      { type: 'task_result', task_id: 't', seq: 5, run_id: 'root', workflow_version: 7, outputs: { full: 'authoritative-output' } },
      { type: 'done', task_id: 't', seq: 6, status: 'success' },
    ]) onFrame(frame)
  })
  const wrapper = mount(WorkflowExecuteDialog, { props: { modelValue: true, workflowId: 'rich' }, global: { stubs: { ElDialog: { template: '<div><slot /></div>' } } } })
  await flushPromises()
  await wrapper.get('[data-testid="task-input-query"]').setValue('{}')
  await wrapper.get('[data-testid="run-task"]').trigger('click')
  await flushPromises()
  const live = wrapper.emitted('live')?.at(-1)?.[0] as { instances: { instance_id: string; status: string }[] }
  expect(live.instances.map(x => [x.instance_id, x.status]).sort()).toEqual([['root:e1', 'success'], ['root:e2', 'success']])
  expect(wrapper.text()).toContain('authoritative-output')
  expect(wrapper.text()).not.toContain('first-process')
  wrapper.unmount()
  chat.stop()
})

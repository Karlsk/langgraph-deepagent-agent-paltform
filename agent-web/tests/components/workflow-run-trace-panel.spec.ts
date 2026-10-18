// @vitest-environment happy-dom
/**
 * WorkflowRunTracePanel 测试：单 run 概要、节点时间线排序/展开、运行树与降级。
 *
 * mock `@/api/workflow`（getWorkflowRun / getWorkflowRunTree），不触网。
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'

import WorkflowRunTracePanel from '@/views/workflow/panel/WorkflowRunTracePanel.vue'
import type { WorkflowNodeAudit, WorkflowRunDetail, WorkflowRunTreeRow } from '@/api/workflow'

const { apiMock } = vi.hoisted(() => ({ apiMock: { getWorkflowRun: vi.fn(), getWorkflowRunTree: vi.fn() } }))
vi.mock('@/api/workflow', () => apiMock)

function node(id: number, key: string, startedAt: string | null, extra: Partial<WorkflowNodeAudit> = {}): WorkflowNodeAudit {
  return {
    id, run_id: 'r-root', node_key: key, node_type: 'llm', status: 'success',
    iteration_index: null, sub_run_id: null, attempt: 1, inputs: { ask: key }, outputs: { ok: true },
    error: null, started_at: startedAt, finished_at: startedAt, duration_ms: 42, tokens: null, meta: {},
    ...extra,
  }
}

function detail(overrides: Partial<WorkflowRunDetail> = {}): WorkflowRunDetail {
  return {
    id: 11, workflow_id: 'rich', run_id: 'r-root', status: 'success', duration_ms: 1250,
    node_count: 2, error_message: null, created_by: 'owner-a', created_at: '2026-09-26T10:00:00+00:00',
    root_run_id: 'r-root', parent_run_id: null, parent_node_key: null, session_id: null,
    trace_id: 'trace-1', workflow_version: 7, kind: 'task', mode: 'release', trigger: 'api',
    input_data: { question: 'hello' }, output_data: { answer: 'hi' }, output_json: '{"answer":"hi"}', execution_logs: [],
    nodes: [node(2, 'summarize', '2026-09-26T10:00:02+00:00'), node(1, 'fetch', '2026-09-26T10:00:01+00:00')],
    ...overrides,
  }
}

function treeRow(runId: string, parentId: string | null, extra: Partial<WorkflowRunTreeRow> = {}): WorkflowRunTreeRow {
  return {
    run_id: runId, workflow_id: 'rich', workflow_version: 7, parent_run_id: parentId,
    parent_node_key: parentId ? 'call_sub' : null, status: 'success', ...extra,
  }
}

function mountPanel(runId: string | null = 'r-root'): VueWrapper {
  return mount(WorkflowRunTracePanel, { props: { workflowId: 'rich', runId } })
}

function nodeKeys(wrapper: VueWrapper): string[] {
  return wrapper.get('[data-testid="trace-node-list"]').findAll('li')
    .map((item) => item.get('[data-testid="trace-node-key"]').text())
}

beforeEach(() => {
  vi.clearAllMocks()
  apiMock.getWorkflowRun.mockResolvedValue(detail())
  apiMock.getWorkflowRunTree.mockResolvedValue([treeRow('r-root', null)])
})

describe('WorkflowRunTracePanel 概要', () => {
  it('未选中 run 时给占位提示且不请求', async () => {
    const wrapper = mountPanel(null)
    await flushPromises()

    expect(wrapper.get('[data-testid="trace-empty"]').text()).toContain('选择左侧一条运行记录')
    expect(apiMock.getWorkflowRun).not.toHaveBeenCalled()
  })

  it('挂载即读详情，展示状态 / run id / 耗时与输入输出', async () => {
    const wrapper = mountPanel()
    await flushPromises()

    expect(apiMock.getWorkflowRun).toHaveBeenCalledWith('rich', 'r-root', expect.any(AbortSignal))
    expect(wrapper.get('[data-testid="trace-run-id"]').text()).toBe('r-root')
    expect(wrapper.get('[data-testid="trace-status"]').text()).toBe('成功')
    expect(wrapper.get('[data-testid="trace-duration"]').text()).toBe('1.25s')
    expect(wrapper.get('[data-testid="trace-input"]').text()).toContain('"question": "hello"')
    expect(wrapper.get('[data-testid="trace-output"]').text()).toContain('"answer": "hi"')
    expect(wrapper.get('[data-testid="trace-meta"]').text()).toContain('v7')
    expect(wrapper.get('[data-testid="trace-meta"]').text()).toContain('trace-1')
  })

  it('失败 run 展示错误原因', async () => {
    apiMock.getWorkflowRun.mockResolvedValue(detail({ status: 'failed', error_message: 'upstream timeout 504' }))
    const wrapper = mountPanel()
    await flushPromises()

    expect(wrapper.get('[data-testid="trace-status"]').text()).toBe('失败')
    expect(wrapper.get('[data-testid="trace-error-message"]').text()).toContain('upstream timeout 504')
  })

  it('详情读取失败 → 错误态', async () => {
    apiMock.getWorkflowRun.mockRejectedValue(new Error('503'))
    const wrapper = mountPanel()
    await flushPromises()

    expect(wrapper.find('[data-testid="trace-error"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="trace-run-id"]').exists()).toBe(false)
  })

  it('runId 切换重新读取详情', async () => {
    const wrapper = mountPanel()
    await flushPromises()
    apiMock.getWorkflowRun.mockResolvedValue(detail({ run_id: 'r-next', root_run_id: 'r-next' }))
    await wrapper.setProps({ runId: 'r-next' })
    await flushPromises()

    expect(apiMock.getWorkflowRun).toHaveBeenLastCalledWith('rich', 'r-next', expect.any(AbortSignal))
    expect(wrapper.get('[data-testid="trace-run-id"]').text()).toBe('r-next')
  })
})

describe('WorkflowRunTracePanel 节点时间线', () => {
  it('按 started_at 排序，缺时间的节点排最后', async () => {
    apiMock.getWorkflowRun.mockResolvedValue(detail({
      nodes: [
        node(3, 'no-clock', null),
        node(2, 'summarize', '2026-09-26T10:00:02+00:00'),
        node(1, 'fetch', '2026-09-26T10:00:01+00:00'),
      ],
    }))
    const wrapper = mountPanel()
    await flushPromises()

    expect(nodeKeys(wrapper)).toEqual(['fetch', 'summarize', 'no-clock'])
  })

  it('展开节点显示输入 / 输出 / 错误 / Token', async () => {
    apiMock.getWorkflowRun.mockResolvedValue(detail({
      nodes: [node(1, 'fetch', '2026-09-26T10:00:01+00:00', {
        status: 'failed', attempt: 2, iteration_index: 3, error: 'sandbox denied',
        tokens: { total: 128, prompt: 100 },
      })],
    }))
    const wrapper = mountPanel()
    await flushPromises()

    expect(wrapper.find('[data-testid="trace-node-body-0"]').exists()).toBe(false)
    const row = wrapper.get('[data-testid="trace-node-0"]')
    expect(row.text()).toContain('第 2 次')
    expect(row.text()).toContain('循环 #3')
    expect(row.text()).toContain('失败')

    await wrapper.get('[data-testid="trace-node-toggle-0"]').trigger('click')
    expect(wrapper.get('[data-testid="trace-node-toggle-0"]').attributes('aria-expanded')).toBe('true')
    const body = wrapper.get('[data-testid="trace-node-body-0"]')
    expect(body.text()).toContain('"ask": "fetch"')
    expect(body.get('[data-testid="trace-node-error-0"]').text()).toContain('sandbox denied')
    expect(body.get('[data-testid="trace-node-tokens"]').text()).toContain('"total": 128')
  })

  it('再次点击收起节点', async () => {
    const wrapper = mountPanel()
    await flushPromises()
    await wrapper.get('[data-testid="trace-node-toggle-0"]').trigger('click')
    expect(wrapper.find('[data-testid="trace-node-body-0"]').exists()).toBe(true)
    await wrapper.get('[data-testid="trace-node-toggle-0"]').trigger('click')
    expect(wrapper.find('[data-testid="trace-node-body-0"]').exists()).toBe(false)
  })

  it('没有节点审计行但有旧 execution_logs 时回落到日志列表', async () => {
    apiMock.getWorkflowRun.mockResolvedValue(detail({
      nodes: [],
      execution_logs: [{
        node_name: 'legacy', node_type: 'http', timestamp: '2026-09-26T10:00:01+00:00',
        input_data: {}, output_data: {}, execution_time_ms: 30, error: 'boom',
      }],
    }))
    const wrapper = mountPanel()
    await flushPromises()

    expect(wrapper.find('[data-testid="trace-node-list"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="trace-log-list"]').text()).toContain('legacy')
    expect(wrapper.get('[data-testid="trace-log-list"]').text()).toContain('boom')
  })

  it('既无节点也无日志 → 空态提示', async () => {
    apiMock.getWorkflowRun.mockResolvedValue(detail({ nodes: [], execution_logs: [] }))
    const wrapper = mountPanel()
    await flushPromises()

    expect(wrapper.get('[data-testid="trace-nodes-empty"]').text()).toContain('没有节点审计记录')
  })
})

describe('WorkflowRunTracePanel 运行树', () => {
  it('子运行存在时按父子层级渲染树', async () => {
    apiMock.getWorkflowRunTree.mockResolvedValue([
      treeRow('r-root', null),
      treeRow('r-child', 'r-root', { workflow_id: 'sub' }),
      treeRow('r-grandchild', 'r-child'),
    ])
    const wrapper = mountPanel()
    await flushPromises()

    expect(apiMock.getWorkflowRunTree).toHaveBeenCalledWith('rich', 'r-root', expect.any(AbortSignal))
    expect(wrapper.find('[data-testid="trace-tree"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="trace-tree-r-child"]').attributes('data-depth')).toBe('1')
    expect(wrapper.get('[data-testid="trace-tree-r-grandchild"]').attributes('data-depth')).toBe('2')
    expect(wrapper.get('[data-testid="trace-tree-r-child"]').text()).toContain('via call_sub')
    expect(wrapper.get('[data-testid="trace-tree-r-child"]').text()).toContain('sub')
  })

  it('子 run 用 root_run_id 请求整棵树', async () => {
    apiMock.getWorkflowRun.mockResolvedValue(detail({
      run_id: 'r-child', root_run_id: 'r-root', parent_run_id: 'r-root', parent_node_key: 'call_sub',
    }))
    apiMock.getWorkflowRunTree.mockResolvedValue([treeRow('r-root', null), treeRow('r-child', 'r-root')])
    const wrapper = mountPanel('r-child')
    await flushPromises()

    expect(apiMock.getWorkflowRunTree).toHaveBeenCalledWith('rich', 'r-root', expect.any(AbortSignal))
    expect(wrapper.find('[data-testid="trace-tree"]').exists()).toBe(true)
  })

  it('单根运行不渲染树', async () => {
    const wrapper = mountPanel()
    await flushPromises()

    expect(wrapper.find('[data-testid="trace-tree"]').exists()).toBe(false)
  })

  it('运行树读取失败不影响本次轨迹', async () => {
    apiMock.getWorkflowRunTree.mockRejectedValue(new Error('404'))
    const wrapper = mountPanel()
    await flushPromises()

    expect(wrapper.get('[data-testid="trace-run-id"]').text()).toBe('r-root')
    expect(wrapper.find('[data-testid="trace-tree"]').exists()).toBe(false)
  })
})
it('retains the tree while a selected child is loading or failed and permits returning to the cached root',async()=>{
 apiMock.getWorkflowRunTree.mockResolvedValue([treeRow('r-root',null),treeRow('child','r-root',{workflow_id:'nested'})]);const w=mountPanel();await flushPromises();let fail!:(e:unknown)=>void;apiMock.getWorkflowRun.mockReturnValueOnce(new Promise((_r,j)=>{fail=j}));await w.get('[data-testid="trace-tree-child"]').get('button').trigger('click');expect(w.find('[data-testid="trace-tree"]').exists()).toBe(true);fail(new Error('503'));await flushPromises();expect(w.find('[data-testid="trace-tree"]').exists()).toBe(true);await w.get('[data-testid="trace-tree-r-root"]').get('button').trigger('click');await flushPromises();expect(w.get('[data-testid="trace-run-id"]').text()).toBe('r-root');w.unmount()
})

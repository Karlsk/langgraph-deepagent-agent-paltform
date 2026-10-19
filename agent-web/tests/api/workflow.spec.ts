/**
 * src/api/workflow.ts API 模块契约测试：
 * - mock `@/utils/request` 的 get/post/put/del，断言 5 个 workflow 接口
 *   的 URL / params / payload / timeout 形态与返回类型；
 * - 不发起真实网络请求（vi.mock 在模块加载时替换依赖）。
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'

import {
  deleteWorkflow,
  prepareNodeDebug,
  executeNodeDebug,
  runTask,
  streamTask,
  fetchTaskStreamUpdates,
  publishWorkflow,
  getWorkflowRunTree,
  getWorkflowRun,
  listWorkflowRuns,
  getWorkflowStatistics,
  getWorkflowVersionContract,
  getWorkflow,
  getWorkflowCapabilities,
  listWorkflows,
  listWorkflowVersions,
  saveWorkflow,
  validateWorkflow,
  type WorkflowCapabilities,
  type WorkflowTaskResult,
  type WorkflowSummary,
} from '@/api/workflow'
import { richWorkflow } from '../fixtures/workflow-v2'
import { cloneWorkflow, type WorkflowDefinitionV2DTO } from '@/workflow/v2Model'

const requestMock = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  put: vi.fn(),
  del: vi.fn(),
}))
const sseMock = vi.hoisted(() => vi.fn())

vi.mock('@/utils/request', () => requestMock)
vi.mock('@/utils/sse', () => ({ sseFetch: sseMock }))

beforeEach(() => {
  vi.clearAllMocks()
})

function summaryFixture(overrides: Partial<WorkflowSummary> = {}): WorkflowSummary {
  return {
    workflow_id: 'demo-flow',
    node_count: 3,
    entry_point: 'start',
    description: 'Demo workflow',
    ...overrides,
  }
}

function definitionFixture(overrides: Partial<WorkflowDefinitionV2DTO> = {}): WorkflowDefinitionV2DTO {
  return cloneWorkflow({ ...richWorkflow, workflow_id: 'demo-flow', ...overrides })
}

describe('@/api/workflow 列表与详情', () => {
  it('listWorkflows: GET /workflows → 返回解包后数组', async () => {
    const rows = [summaryFixture(), summaryFixture({ workflow_id: 'another-flow' })]
    requestMock.get.mockResolvedValueOnce(rows)

    await expect(listWorkflows()).resolves.toEqual(rows)
    expect(requestMock.get).toHaveBeenCalledWith('/workflows')
  })

  it('getWorkflow: 默认 format=json → GET /workflows/{id}', async () => {
    const def = definitionFixture()
    requestMock.get.mockResolvedValueOnce(def)

    await expect(getWorkflow('demo-flow')).resolves.toEqual(def)
    expect(requestMock.get).toHaveBeenCalledWith('/workflows/demo-flow', {
      params: { format: 'json' },
    })
  })

  it('getWorkflow: format=yaml → params 携带 format=yaml', async () => {
    const yamlPayload = { yaml_text: 'workflow_id: demo-flow\n' }
    requestMock.get.mockResolvedValueOnce(yamlPayload)

    await expect(getWorkflow('demo-flow', 'yaml')).resolves.toEqual(yamlPayload)
    expect(requestMock.get).toHaveBeenCalledWith('/workflows/demo-flow', {
      params: { format: 'yaml' },
    })
  })
})

describe('@/api/workflow 写路径（spec-16 预留）', () => {
  it('validateWorkflow: POST /workflows/validate sends the current definition wrapper', async () => {
    const preview = { definition: richWorkflow, catalog: {}, warnings: [] }
    requestMock.post.mockResolvedValueOnce(preview)
    await expect(validateWorkflow({ definition: richWorkflow })).resolves.toBe(preview)
    expect(requestMock.post).toHaveBeenCalledWith('/workflows/validate', { definition: richWorkflow })
  })
  it('saveWorkflow: PUT /workflows/{id} 全量 body', async () => {
    const def = definitionFixture()
    requestMock.put.mockResolvedValueOnce(def)

    await expect(saveWorkflow('demo-flow', def)).resolves.toEqual(def)
    expect(requestMock.put).toHaveBeenCalledWith('/workflows/demo-flow', def)
  })

  it('deleteWorkflow: DEL /workflows/{id}', async () => {
    requestMock.del.mockResolvedValueOnce(null)

    await expect(deleteWorkflow('demo-flow')).resolves.toBeNull()
    expect(requestMock.del).toHaveBeenCalledWith('/workflows/demo-flow')
  })
})

describe('@/api/workflow 执行', () => {
  it('streams task through shared SSE and replays through authorized updates route', async () => {
    sseMock.mockImplementation(async options => options.onEvent('{"type":"task_init","task_id":"t1","seq":0}'))
    const frames: unknown[] = []
    const abort = new AbortController()
    await streamTask('with space', { key: 1 }, event => frames.push(event), abort.signal)
    expect(sseMock).toHaveBeenCalledWith(expect.objectContaining({ url: '/api/v1/workflows/with%20space/tasks/stream', body: { key: 1 }, signal: abort.signal }))
    expect(frames).toEqual([{ type: 'task_init', task_id: 't1', seq: 0 }])
    requestMock.get.mockResolvedValueOnce({ events: [] })
    await fetchTaskStreamUpdates('with space', 't1', 11)
    expect(requestMock.get).toHaveBeenCalledWith('/workflows/with%20space/tasks/updates', { params: { task_id: 't1', cursor: 11 } })
  })
  it('runTask: POST /workflows/{id}/tasks 携带 input + timeout 600s', async () => {
    const result: WorkflowTaskResult = { outputs: { answer: 'hi' }, output_json: '{"answer":"hi"}', run_id: 'run-1', workflow_version: 4, duration_ms: 120 }
    requestMock.post.mockResolvedValueOnce(result)

    const input = { messages: ['hello'] }
    await expect(runTask('demo-flow', input)).resolves.toEqual(result)
    expect(requestMock.post).toHaveBeenCalledWith(
      '/workflows/demo-flow/tasks',
      input,
      { timeout: 600000 },
    )
  })
})

describe('@/api/workflow 能力查询（spec-19）', () => {
  it('getWorkflowCapabilities: GET /workflows/capabilities → 返回 { can_edit: boolean }', async () => {
    const caps: WorkflowCapabilities = { can_edit: true }
    requestMock.get.mockResolvedValueOnce(caps)

    await expect(getWorkflowCapabilities()).resolves.toEqual(caps)
    expect(requestMock.get).toHaveBeenCalledWith('/workflows/capabilities')
  })
})

it('GET catalog returns the typed server directory', async () => {
  const { getWorkflowCatalog } = await import('@/api/workflow')
  await getWorkflowCatalog('my flow')
  expect(requestMock.get).toHaveBeenCalledWith('/workflows/my%20flow/catalog')
})

it('reads immutable version summaries using encoded id and stable page parameters', async () => {
  const result = { items: [{ version: 2, kind: 'task', status: 'draft', created_at: '2026-09-28', comment: null }], total: 1, page: 2, pageSize: 20 }
  requestMock.get.mockResolvedValueOnce(result)
  expect(await listWorkflowVersions('id/test', 2)).toEqual(result)
  expect(requestMock.get).toHaveBeenCalledWith('/workflows/id%2Ftest/versions', { params: { page: 2, pageSize: 20 } })
})


describe('P5 editor endpoint shapes', () => {
  it('publishes optional comment and preserves no_change response', async () => {
    const response = { version: 9, published_at: 'now', no_change: true }
    requestMock.post.mockResolvedValue(response)
    await expect(publishWorkflow('flow/id')).resolves.toEqual(response)
    expect(requestMock.post).toHaveBeenLastCalledWith('/workflows/flow%2Fid/publish', undefined)
    await publishWorkflow('flow/id', 'comment')
    expect(requestMock.post).toHaveBeenLastCalledWith('/workflows/flow%2Fid/publish', { comment: 'comment' })
  })
  it('loads audit tree through the shared authenticated request layer', async () => {
    requestMock.get.mockResolvedValue([])
    await getWorkflowRunTree('flow/id', 'root')
    expect(requestMock.get).toHaveBeenCalledWith('/workflows/flow%2Fid/runs', { params: { root_run_id: 'root' } })
  })
})


it('executeNodeDebug uses explicit timeout and no auth replay', async () => {
  const request = { definition: richWorkflow, definition_hash: '0'.repeat(64), bindings: [], context: {} }
  await executeNodeDebug('demo', 'emit', request, 600)
  expect(requestMock.post).toHaveBeenCalledTimes(1)
  expect(requestMock.post).toHaveBeenCalledWith('/workflows/demo/nodes/emit/debug', request,
    expect.objectContaining({ timeout: 615000, allowAuthReplay: false }))
})
it('prepare sends full unsaved draft and cancellation signal through the shared client', async () => {
  const controller = new AbortController()
  await prepareNodeDebug('id/test', 'node/key', richWorkflow, controller.signal)
  expect(requestMock.post).toHaveBeenCalledWith('/workflows/id%2Ftest/nodes/node%2Fkey/debug/prepare', { definition: richWorkflow }, expect.objectContaining({ signal: controller.signal, allowAuthReplay: false }))
})

it('keeps all audit filters and encodes workflow identity without changing their wire names', async () => {
  requestMock.get.mockResolvedValueOnce({ items: [], total: 0, page: 2, pageSize: 10 })
  await listWorkflowRuns('flow/id', { page: 2, pageSize: 10, status: 'failed', q: 'sample', startTime: 'start', endTime: 'end' })
  expect(requestMock.get).toHaveBeenCalledWith('/workflows/flow%2Fid/runs', {
    params: { page: 2, pageSize: 10, status: 'failed', q: 'sample', start_time: 'start', end_time: 'end' },
  })
})

it('loads the exact run and propagates a missing or unauthorized audit error', async () => {
  const error = new Error('audit unavailable')
  requestMock.get.mockRejectedValueOnce(error)
  await expect(getWorkflowRun('flow/id', 'run/id')).rejects.toBe(error)
  expect(requestMock.get).toHaveBeenCalledWith('/workflows/flow%2Fid/runs/run%2Fid')
})

it('keeps the requested statistics window', async () => {
  await getWorkflowStatistics('flow/id', 30)
  expect(requestMock.get).toHaveBeenCalledWith('/workflows/flow%2Fid/statistics', { params: { days: 30 } })
})

it('requests the exact immutable version contract without falling back after failure', async () => {
  const error = new Error('invalid snapshot')
  requestMock.get.mockRejectedValueOnce(error)
  await expect(getWorkflowVersionContract('flow/id', 7)).rejects.toBe(error)
  expect(requestMock.get).toHaveBeenCalledExactlyOnceWith('/workflows/flow%2Fid/versions/7/contract')
})

it('forwards cancellation for version reads without expanding wire parameters', async () => {
 const signal = new AbortController().signal
 requestMock.get.mockResolvedValue({ items: [], total: 0, page: 2, pageSize: 20 })
 await listWorkflowVersions('a/b', 2, 20, signal)
 expect(requestMock.get).toHaveBeenCalledWith('/workflows/a%2Fb/versions', { params: { page: 2, pageSize: 20 }, signal })
})

it('forwards an optional log request signal without changing query fields', async () => {
  const abort = new AbortController()
  await listWorkflowRuns('flow/id', { page: 2, pageSize: 20, q: 'literal' }, abort.signal)
  expect(requestMock.get).toHaveBeenCalledWith('/workflows/flow%2Fid/runs', {
    params: { page: 2, pageSize: 20, status: undefined, q: 'literal', start_time: undefined, end_time: undefined }, signal: abort.signal,
  })
})

it('forwards a statistics AbortSignal as local request config with days unchanged', async () => {
  const signal = new AbortController().signal
  await getWorkflowStatistics('id/中文', 30, signal)
  expect(requestMock.get).toHaveBeenCalledWith('/workflows/id%2F%E4%B8%AD%E6%96%87/statistics', { params: { days: 30 }, signal })
})

// @vitest-environment happy-dom
/**
 * useWorkflowRuns 测试：筛选 → 查询参数映射、分页、选中态与失败降级。
 *
 * mock `@/api/workflow`，不触网；「近 N 天」窗口用注入时钟固定。
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope } from 'vue'

import { useWorkflowRuns } from '@/composables/useWorkflowRuns'
import type { WorkflowRunSummary } from '@/api/workflow'

const { apiMock } = vi.hoisted(() => ({ apiMock: { listWorkflowRuns: vi.fn() } }))
vi.mock('@/api/workflow', () => apiMock)

const NOW = Date.UTC(2026, 8, 26, 12, 0, 0)

function run(runId: string, overrides: Partial<WorkflowRunSummary> = {}): WorkflowRunSummary {
  return {
    id: 1, workflow_id: 'rich', run_id: runId, status: 'success', duration_ms: 12.5,
    node_count: 2, error_message: null, created_by: 'owner-a', created_at: '2026-09-26T10:00:00+00:00',
    ...overrides,
  }
}

function pageResult(items: WorkflowRunSummary[], total: number, page: number, pageSize = 20) {
  return { items, total, page, pageSize }
}

const scopes: ReturnType<typeof effectScope>[] = []

function setup(workflowId = 'rich', options: Parameters<typeof useWorkflowRuns>[1] = {}) {
  const scope = effectScope()
  scopes.push(scope)
  return scope.run(() => useWorkflowRuns(() => workflowId, { now: () => NOW, ...options }))!
}

beforeEach(() => {
  vi.clearAllMocks()
  apiMock.listWorkflowRuns.mockResolvedValue(pageResult([run('r-1'), run('r-2')], 2, 1))
})

afterEach(() => {
  scopes.splice(0).forEach((scope) => scope.stop())
})

describe('useWorkflowRuns 查询映射', () => {
  it('默认无筛选时不发送 status / q / start_time', () => {
    const state = setup()
    expect(state.buildQuery(1)).toEqual({ page: 1, pageSize: 20 })
  })

  it('状态与关键字都写入查询，关键字先 trim', async () => {
    const state = setup()
    state.filters.status = 'failed'
    state.filters.term = '  upstream timeout  '
    expect(state.buildQuery(3)).toMatchObject({ page: 3, status: 'failed', q: 'upstream timeout' })
    state.filters.term = '   '
    expect(state.buildQuery(1).q).toBeUndefined()
  })

  it.each([['1d', 1], ['7d', 7], ['30d', 30]] as const)('近 %s 天换算成 start_time 窗口', (range, days) => {
    const state = setup()
    state.filters.range = range
    expect(state.buildQuery(1).startTime).toBe(new Date(NOW - days * 86_400_000).toISOString())
  })

  it('自定义 pageSize 透传', () => {
    expect(setup('rich', { pageSize: 5 }).buildQuery(2)).toMatchObject({ page: 2, pageSize: 5 })
  })
})

describe('useWorkflowRuns 加载与选中', () => {
  it('load 用当前 workflowId 请求并回填行 / 总数 / 页码，自动选中首行', async () => {
    const state = setup()
    await state.load()

    expect(apiMock.listWorkflowRuns).toHaveBeenCalledWith('rich', { page: 1, pageSize: 20 })
    expect(state.rows.value.map((row) => row.run_id)).toEqual(['r-1', 'r-2'])
    expect(state.total.value).toBe(2)
    expect(state.page.value).toBe(1)
    expect(state.selectedRunId.value).toBe('r-1')
    expect(state.selected.value?.run_id).toBe('r-1')
    expect(state.loading.value).toBe(false)
  })

  it('空结果清空选中', async () => {
    apiMock.listWorkflowRuns.mockResolvedValue(pageResult([], 0, 1))
    const state = setup()
    await state.load()

    expect(state.rows.value).toEqual([])
    expect(state.selectedRunId.value).toBeNull()
    expect(state.selected.value).toBeNull()
  })

  it('select 手动切换，reload 后仍在当前页则保留', async () => {
    const state = setup()
    await state.load()
    state.select('r-2')
    await state.refresh()

    expect(state.selectedRunId.value).toBe('r-2')
    expect(apiMock.listWorkflowRuns).toHaveBeenLastCalledWith('rich', { page: 1, pageSize: 20 })
  })

  it('选中项从结果里消失时回落到首行', async () => {
    const state = setup()
    await state.load()
    state.select('r-2')
    apiMock.listWorkflowRuns.mockResolvedValue(pageResult([run('r-9')], 1, 1))
    await state.refresh()

    expect(state.selectedRunId.value).toBe('r-9')
  })

  it('翻页读取服务端页码并给出总页数', async () => {
    apiMock.listWorkflowRuns.mockResolvedValue(pageResult([run('r-21')], 45, 3, 20))
    const state = setup()
    await state.load(3)

    expect(apiMock.listWorkflowRuns).toHaveBeenCalledWith('rich', { page: 3, pageSize: 20 })
    expect(state.page.value).toBe(3)
    expect(state.pageCount.value).toBe(3)
  })

  it('apply 把筛选变更重置回第一页', async () => {
    const state = setup()
    await state.load(2)
    state.filters.status = 'running'
    await state.apply()

    expect(apiMock.listWorkflowRuns).toHaveBeenLastCalledWith('rich', { page: 1, pageSize: 20, status: 'running' })
    expect(state.page.value).toBe(1)
  })

  it('加载失败保留旧行、记录错误且不动页码', async () => {
    const state = setup()
    await state.load()
    apiMock.listWorkflowRuns.mockRejectedValue(new Error('503 database unavailable'))
    await state.load(2)

    expect(state.error.value).toBeInstanceOf(Error)
    expect(state.rows.value.map((row) => row.run_id)).toEqual(['r-1', 'r-2'])
    expect(state.page.value).toBe(1)
    expect(state.loading.value).toBe(false)
  })
})

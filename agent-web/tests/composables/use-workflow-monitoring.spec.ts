// @vitest-environment happy-dom
/**
 * useWorkflowMonitoring 测试：窗口参数、列式序列展开与失败降级。
 *
 * mock `@/api/workflow`，不触网。
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, ref } from 'vue'
import { flushPromises } from '@vue/test-utils'

import { useWorkflowMonitoring } from '@/composables/useWorkflowMonitoring'
import type { WorkflowStatistics } from '@/api/workflow'

const { apiMock } = vi.hoisted(() => ({ apiMock: { getWorkflowStatistics: vi.fn() } }))
vi.mock('@/api/workflow', () => apiMock)

function stats(days = 7, overrides: Partial<WorkflowStatistics> = {}): WorkflowStatistics {
  return {
    workflow_id: 'rich',
    days,
    labels: ['2026-09-24', '2026-09-25', '2026-09-26'],
    runs: [2, 0, 1],
    active_users: [2, 0, 1],
    token_cost: [150, 0, 30],
    avg_runs_per_user: [1, 0, 1],
    totals: { runs: 3, active_users: 2, token_cost: 180, avg_runs_per_user: 1.5 },
    ...overrides,
  }
}

const scopes: ReturnType<typeof effectScope>[] = []

function setup(workflowId = 'rich') {
  const scope = effectScope()
  scopes.push(scope)
  return scope.run(() => useWorkflowMonitoring(() => workflowId))!
}

beforeEach(() => {
  vi.clearAllMocks()
  apiMock.getWorkflowStatistics.mockResolvedValue(stats())
})

afterEach(() => {
  scopes.splice(0).forEach((scope) => scope.stop())
})

describe('useWorkflowMonitoring 加载', () => {
  it('默认按 7 天窗口请求当前工作流', async () => {
    const state = setup()
    expect(state.days.value).toBe(7)
    expect(state.labels.value).toEqual([])

    await state.load()
    expect(apiMock.getWorkflowStatistics).toHaveBeenCalledWith('rich', 7, expect.any(AbortSignal))
    expect(state.labels.value).toEqual(['2026-09-24', '2026-09-25', '2026-09-26'])
  })

  it('切换窗口后按新的天数重新请求', async () => {
    const state = setup('rich')
    await state.load()
    await state.setRange(30)

    expect(state.days.value).toBe(30)
    expect(apiMock.getWorkflowStatistics).toHaveBeenLastCalledWith('rich', 30, expect.any(AbortSignal))
  })

  it('把列式响应展开成四张卡片，卡片标题与单位固定', async () => {
    const state = setup()
    await state.load()

    expect(state.series.value.map((item) => item.key)).toEqual([
      'runs', 'active_users', 'token_cost', 'avg_runs_per_user',
    ])
    expect(state.series.value.map((item) => item.title)).toEqual([
      '运行次数', '活跃用户', 'Token 消耗', '人均调用次数',
    ])
    expect(state.series.value[2]).toMatchObject({ unit: 'tokens', values: [150, 0, 30], total: 180 })
  })

  it('未加载时序列为空数组而不是 undefined，视图可直接渲染空态', () => {
    const state = setup()
    expect(state.series.value).toHaveLength(4)
    expect(state.series.value.every((item) => item.values.length === 0 && item.total === 0)).toBe(true)
  })
})

describe('useWorkflowMonitoring 失败降级', () => {
  it('请求失败时保留旧数据并暴露 error', async () => {
    const state = setup()
    await state.load()
    apiMock.getWorkflowStatistics.mockRejectedValue(new Error('boom'))

    expect(await state.load()).toBeNull()
    expect(state.error.value).toBeInstanceOf(Error)
    expect(state.loading.value).toBe(false)
    expect(state.labels.value).toEqual(['2026-09-24', '2026-09-25', '2026-09-26'])
  })
})

it('isolates A to B to A statistics and prevents old responses from overwriting the current owner', async () => {
  const id = ref('A'), scope = effectScope(); scopes.push(scope)
  apiMock.getWorkflowStatistics.mockImplementation(async (workflow: string, days: number) => stats(days, { workflow_id: workflow, totals: { runs: 3, active_users: 2, token_cost: workflow === 'B' ? 200 : 100, avg_runs_per_user: 1.5 } }))
  let finish!: (value: unknown) => void
  apiMock.getWorkflowStatistics.mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
  const state = scope.run(() => useWorkflowMonitoring(() => id.value))!
  const old = state.load(); id.value = 'B'; await flushPromises()
  expect(state.series.value[2]!.total).toBe(200)
  id.value = 'A'; expect(state.labels.value).toEqual([]); await flushPromises()
  finish(stats(7, { workflow_id: 'A', totals: { runs: 99, active_users: 99, token_cost: 999, avg_runs_per_user: 1 } })); await old
  expect(state.series.value[2]!.total).toBe(100)
})
it('rejects an old range error and finally while the latest range is still pending', async () => {
  const state = setup(); await state.load()
  let fail!: (reason: unknown) => void, finish!: (value: unknown) => void
  apiMock.getWorkflowStatistics.mockReturnValueOnce(new Promise((_resolve, reject) => { fail = reject }))
  const old = state.load()
  apiMock.getWorkflowStatistics.mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
  const latest = state.setRange(30)
  expect(state.labels.value).toEqual([])
  fail(new Error('old')); await old
  expect(state.loading.value).toBe(true); expect(state.error.value).toBeNull()
  finish(stats(30)); await latest
  expect(state.labels.value).toHaveLength(3)
  expect(state.series.value[1]!.total).toBe(2); expect(state.series.value[3]!.total).toBe(1.5)
})
it('coalesces pending statistics reads and aborts all deliveries when disposed', async () => {
  const scope = effectScope(); scopes.push(scope)
  const state = scope.run(() => useWorkflowMonitoring(() => 'rich'))!
  let finish!: (value: unknown) => void
  apiMock.getWorkflowStatistics.mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
  const a = state.load(), b = state.load()
  expect(apiMock.getWorkflowStatistics).toHaveBeenCalledTimes(1)
  const signal = apiMock.getWorkflowStatistics.mock.calls[0]?.[2] as AbortSignal | undefined
  scope.stop(); finish(stats()); await Promise.all([a, b])
  expect(signal?.aborted).toBe(true); expect(state.labels.value).toEqual([])
})

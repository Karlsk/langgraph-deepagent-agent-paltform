// @vitest-environment happy-dom
/**
 * useWorkflowMonitoring 测试：窗口参数、列式序列展开与失败降级。
 *
 * mock `@/api/workflow`，不触网。
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope } from 'vue'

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
    expect(apiMock.getWorkflowStatistics).toHaveBeenCalledWith('rich', 7)
    expect(state.labels.value).toEqual(['2026-09-24', '2026-09-25', '2026-09-26'])
  })

  it('切换窗口后按新的天数重新请求', async () => {
    const state = setup('rich')
    await state.load()
    await state.setRange(30)

    expect(state.days.value).toBe(30)
    expect(apiMock.getWorkflowStatistics).toHaveBeenLastCalledWith('rich', 30)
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

// @vitest-environment happy-dom
/**
 * WorkflowMonitoringView「监测」页测试：页壳、窗口切换、四张指标卡与三态。
 *
 * mock `@/api/workflow`（共享页壳由 App 集成测试覆盖，getWorkflowStatistics 供图表）与
 * `echarts/*`（只验挂载，不做真实 canvas 渲染）；真实 RouterLink + memory router。
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { RouterLink, createMemoryHistory, createRouter } from 'vue-router'

import { installTheme, useTheme } from '@/composables/useTheme'
import * as echarts from 'echarts/core'
import WorkflowMonitoringView from '@/views/workflow/WorkflowMonitoringView.vue'
import type { WorkflowStatistics } from '@/api/workflow'

const { apiMock } = vi.hoisted(() => ({
  apiMock: { listWorkflows: vi.fn(), getWorkflowStatistics: vi.fn() },
}))
vi.mock('@/api/workflow', () => apiMock)
vi.mock('echarts/core', () => ({
  use: vi.fn(),
  init: vi.fn(() => ({ setOption: vi.fn(), resize: vi.fn(), dispose: vi.fn() })),
}))
vi.mock('echarts/charts', () => ({ LineChart: {} }))
vi.mock('echarts/components', () => ({ GridComponent: {}, TooltipComponent: {} }))
vi.mock('echarts/renderers', () => ({ CanvasRenderer: {} }))

function stats(days: number, overrides: Partial<WorkflowStatistics> = {}): WorkflowStatistics {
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

async function mountView(workflowId = 'rich'): Promise<VueWrapper> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/workflow', name: 'workflow', component: { template: '<div />' } },
      { path: '/workflow/:workflowId/:section', name: 'workflow-section', component: { template: '<div />' } },
    ],
  })
  await router.push(`/workflow/${workflowId}/monitoring`)
  await router.isReady()
  const wrapper = mount(WorkflowMonitoringView, {
    global: { plugins: [router], stubs: { 'router-link': RouterLink } },
  })
  await flushPromises()
  return wrapper
}

function cardKeys(wrapper: VueWrapper): string[] {
  return wrapper
    .findAll('[data-testid^="monitoring-card-"]')
    .map((node) => String(node.attributes('data-testid')).replace('monitoring-card-', ''))
}

beforeEach(() => {
  vi.clearAllMocks()
  apiMock.listWorkflows.mockResolvedValue([
    { workflow_id: 'rich', name: 'Rich 巡检', kind: 'task', node_count: 2, entry_point: 'fetch', status: 'published', version: 7 },
  ])
  apiMock.getWorkflowStatistics.mockImplementation(async (_id: string, days: number) => stats(days))
})

describe('WorkflowMonitoringView 首屏', () => {
  it('按 7 天窗口拉取统计', async () => {
    const wrapper = await mountView()

    expect(apiMock.getWorkflowStatistics).toHaveBeenCalledWith('rich', 7, expect.any(AbortSignal))
    expect(wrapper.get('[data-testid="monitoring-range-7"]').attributes('aria-pressed')).toBe('true')
  })

  it('渲染四张指标卡，合计值来自 totals', async () => {
    const wrapper = await mountView()

    expect(cardKeys(wrapper)).toEqual(['runs', 'active_users', 'token_cost', 'avg_runs_per_user'])
    expect(wrapper.findAll('[data-testid="echart-canvas"]')).toHaveLength(4)
    const totals = wrapper.findAll('[data-testid="echart-total"]').map((node) => node.text())
    expect(totals).toEqual(['3', '2', '180', '1.5'])
    expect(wrapper.get('[data-testid="monitoring-card-runs"]').text()).toContain('运行次数')
    expect(wrapper.get('[data-testid="monitoring-card-token_cost"]').text()).toContain('Token 消耗')
  })

  it('窗口内没有运行时给出空态提示而不是空白图表', async () => {
    apiMock.getWorkflowStatistics.mockResolvedValue(
      stats(7, {
        labels: [],
        runs: [],
        active_users: [],
        token_cost: [],
        avg_runs_per_user: [],
        totals: { runs: 0, active_users: 0, token_cost: 0, avg_runs_per_user: 0 },
      }),
    )
    const wrapper = await mountView()

    expect(wrapper.find('[data-testid="monitoring-empty"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="monitoring-error"]').exists()).toBe(false)
  })
})

describe('WorkflowMonitoringView 交互', () => {
  it('切到近 30 天按新窗口重新请求并更新选中态', async () => {
    const wrapper = await mountView()
    await wrapper.get('[data-testid="monitoring-range-30"]').trigger('click')
    await flushPromises()

    expect(apiMock.getWorkflowStatistics).toHaveBeenLastCalledWith('rich', 30, expect.any(AbortSignal))
    expect(wrapper.get('[data-testid="monitoring-range-30"]').attributes('aria-pressed')).toBe('true')
    expect(wrapper.get('[data-testid="monitoring-range-7"]').attributes('aria-pressed')).toBe('false')
  })

  it('刷新按钮保持当前窗口重新请求', async () => {
    const wrapper = await mountView()
    await wrapper.get('[data-testid="monitoring-range-30"]').trigger('click')
    await flushPromises()
    await wrapper.get('[data-testid="monitoring-refresh"]').trigger('click')
    await flushPromises()

    expect(apiMock.getWorkflowStatistics).toHaveBeenLastCalledWith('rich', 30, expect.any(AbortSignal))
    expect(apiMock.getWorkflowStatistics).toHaveBeenCalledTimes(3)
  })
})

describe('WorkflowMonitoringView 失败降级', () => {
  it('统计请求失败时展示错误提示且不渲染图表', async () => {
    apiMock.getWorkflowStatistics.mockRejectedValue(new Error('boom'))
    const wrapper = await mountView()

    expect(wrapper.find('[data-testid="monitoring-error"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="monitoring-grid"]').exists()).toBe(false)
  })
})

it('keeps four chart instances and the statistics request count across theme changes and a refresh failure', async () => {
  const release = installTheme(), theme = useTheme(), original = theme.theme.value
  const w = await mountView()
  const instances = vi.mocked(echarts.init).mock.results.slice(-4).map(result => result.value)
  const calls = apiMock.getWorkflowStatistics.mock.calls.length
  try {
    theme.toggleTheme(); await flushPromises()
    expect(apiMock.getWorkflowStatistics).toHaveBeenCalledTimes(calls)
    expect(vi.mocked(echarts.init)).toHaveBeenCalledTimes(4)
    expect(instances.every(instance => !vi.mocked(instance.dispose).mock.calls.length)).toBe(true)
    apiMock.getWorkflowStatistics.mockRejectedValueOnce(new Error('503'))
    await w.get('[data-testid="monitoring-refresh"]').trigger('click'); await flushPromises()
    expect(w.find('[data-testid="monitoring-error"]').exists()).toBe(true)
    expect(w.findAll('[data-testid="echart-total"]').map(row => row.text())).toEqual(['3', '2', '180', '1.5'])
    expect(instances.every(instance => !vi.mocked(instance.dispose).mock.calls.length)).toBe(true)
  } finally { w.unmount(); if (theme.theme.value !== original) theme.toggleTheme(); release() }
  expect(instances.every(instance => vi.mocked(instance.dispose).mock.calls.length === 1)).toBe(true)
})

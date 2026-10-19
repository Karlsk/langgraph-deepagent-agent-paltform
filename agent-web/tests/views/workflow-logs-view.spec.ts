// @vitest-environment happy-dom
/**
 * WorkflowLogsView「日志」页测试：筛选条、run 列表、分页与右侧轨迹联动。
 *
 * mock `@/api/workflow`（共享页壳由 App 集成测试覆盖，listWorkflowRuns 供列表，
 * getWorkflowRun/getWorkflowRunTree 供轨迹面板）；真实 RouterLink + memory router。
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { RouterLink, createMemoryHistory, createRouter } from 'vue-router'

import WorkflowLogsView from '@/views/workflow/WorkflowLogsView.vue'
import type { PageResult } from '@/types'
import type { WorkflowRunSummary } from '@/api/workflow'

const { apiMock } = vi.hoisted(() => ({
  apiMock: { listWorkflows: vi.fn(), listWorkflowRuns: vi.fn(), getWorkflowRun: vi.fn(), getWorkflowRunTree: vi.fn() },
}))
vi.mock('@/api/workflow', () => apiMock)

const PAGE_SIZE = 20

function run(runId: string, overrides: Partial<WorkflowRunSummary> = {}): WorkflowRunSummary {
  return {
    id: 1, workflow_id: 'rich', run_id: runId, status: 'success', duration_ms: 320,
    node_count: 2, error_message: null, created_by: 'owner-a', created_at: '2026-09-26T10:00:00+00:00',
    root_run_id: runId, parent_run_id: null, workflow_version: 7, kind: 'task', mode: 'release', trigger: 'api',
    ...overrides,
  }
}

function page(items: WorkflowRunSummary[], total: number, page: number): PageResult<WorkflowRunSummary> {
  return { items, total, page, pageSize: PAGE_SIZE }
}

function lastQuery(): Record<string, unknown> {
  const call = apiMock.listWorkflowRuns.mock.calls.at(-1)
  return (call?.[1] ?? {}) as Record<string, unknown>
}

async function mountView(workflowId = 'rich'): Promise<VueWrapper> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/workflow', name: 'workflow', component: { template: '<div />' } },
      { path: '/workflow/:workflowId/:section', name: 'workflow-section', component: { template: '<div />' } },
    ],
  })
  await router.push(`/workflow/${workflowId}/logs`)
  await router.isReady()
  const wrapper = mount(WorkflowLogsView, { global: { plugins: [router], stubs: { 'router-link': RouterLink } } })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  vi.clearAllMocks()
  apiMock.listWorkflows.mockResolvedValue([{ workflow_id: 'rich', name: 'Rich 巡检', kind: 'task', node_count: 2, entry_point: 'fetch', status: 'published', version: 7 }])
  apiMock.listWorkflowRuns.mockResolvedValue(page([run('r-1'), run('r-2', { status: 'failed', error_message: 'upstream timeout 504' })], 2, 1))
  apiMock.getWorkflowRun.mockImplementation(async (_id: string, runId: string) => ({
    id: 11, workflow_id: 'rich', run_id: runId, status: 'success', duration_ms: 320, node_count: 2,
    error_message: null, created_by: 'owner-a', created_at: '2026-09-26T10:00:00+00:00',
    root_run_id: runId, parent_run_id: null, workflow_version: 7, kind: 'task', mode: 'release', trigger: 'api',
    input_data: {}, output_data: {}, execution_logs: [], nodes: [],
  }))
  apiMock.getWorkflowRunTree.mockResolvedValue([])
})

describe('WorkflowLogsView 首屏', () => {
  it('按默认分页读取 run 列表', async () => {
    const wrapper = await mountView()

    expect(apiMock.listWorkflowRuns).toHaveBeenCalledWith('rich', { page: 1, pageSize: PAGE_SIZE }, expect.any(AbortSignal))
    expect(wrapper.findAll('[data-testid^="run-list-item-"]')).toHaveLength(2)
    expect(wrapper.get('[data-testid="run-list-item-r-2"]').text()).toContain('upstream timeout 504')
    expect(wrapper.get('[data-testid="run-page-info"]').text()).toContain('共 2 条')
  })

  it('首屏自动选中第一条并把 run id 交给轨迹面板', async () => {
    const wrapper = await mountView()

    expect(wrapper.get('[data-testid="run-list-item-r-1"]').attributes('aria-current')).toBe('true')
    expect(apiMock.getWorkflowRun).toHaveBeenCalledWith('rich', 'r-1', expect.any(AbortSignal))
    expect(wrapper.get('[data-testid="trace-run-id"]').text()).toBe('r-1')
  })

  it('点击行切换右侧轨迹', async () => {
    const wrapper = await mountView()
    await wrapper.get('[data-testid="run-list-item-r-2"]').trigger('click')
    await flushPromises()

    expect(wrapper.get('[data-testid="run-list-item-r-2"]').attributes('aria-current')).toBe('true')
    expect(wrapper.get('[data-testid="trace-run-id"]').text()).toBe('r-2')
  })

  it('无结果时给空态', async () => {
    apiMock.listWorkflowRuns.mockResolvedValue(page([], 0, 1))
    const wrapper = await mountView()

    expect(wrapper.get('[data-testid="run-list-empty"]').text()).toContain('暂无运行记录')
    expect(wrapper.get('[data-testid="trace-empty"]').text()).toContain('选择左侧一条运行记录')
  })

  it('列表读取失败给错误态并保留占位', async () => {
    apiMock.listWorkflowRuns.mockRejectedValue(new Error('503'))
    const wrapper = await mountView()

    expect(wrapper.get('[data-testid="run-list-error"]').text()).toContain('运行记录加载失败')
    expect(wrapper.find('[data-testid="run-list"]').exists()).toBe(false)
  })
})

describe('WorkflowLogsView 筛选', () => {
  it('状态筛选立即生效并回到第一页', async () => {
    const wrapper = await mountView()
    await wrapper.get('[data-testid="run-filter-status-failed"]').trigger('click')
    await flushPromises()

    expect(lastQuery()).toMatchObject({ page: 1, pageSize: PAGE_SIZE, status: 'failed' })
    expect(wrapper.get('[data-testid="run-filter-status-failed"]').attributes('aria-pressed')).toBe('true')
    expect(wrapper.get('[data-testid="run-filter-status-all"]').attributes('aria-pressed')).toBe('false')
  })

  it('时间范围换算成 start_time 窗口', async () => {
    const wrapper = await mountView()
    await wrapper.get('[data-testid="run-filter-range-7d"]').trigger('click')
    await flushPromises()

    const startTime = lastQuery().startTime as string
    expect(startTime).toBeTruthy()
    expect(Math.abs(Date.now() - Date.parse(startTime) - 7 * 86_400_000)).toBeLessThan(60_000)
    expect(lastQuery().endTime).toBeUndefined()
  })

  it('关键字回车提交，空白关键字不发送 q', async () => {
    const wrapper = await mountView()
    await wrapper.get('[data-testid="run-search"]').setValue('  timeout 504  ')
    await wrapper.get('[data-testid="run-search"]').trigger('keyup.enter')
    await flushPromises()
    expect(lastQuery()).toMatchObject({ q: 'timeout 504' })

    await wrapper.get('[data-testid="run-search"]').setValue('   ')
    await wrapper.get('[data-testid="run-filter-apply"]').trigger('click')
    await flushPromises()
    expect(lastQuery().q).toBeUndefined()
  })

  it('「筛选」按钮提交当前关键字', async () => {
    const wrapper = await mountView()
    await wrapper.get('[data-testid="run-search"]').setValue('r-1')
    expect(apiMock.listWorkflowRuns).toHaveBeenCalledTimes(1)
    await wrapper.get('[data-testid="run-filter-apply"]').trigger('click')
    await flushPromises()

    expect(apiMock.listWorkflowRuns).toHaveBeenCalledTimes(2)
    expect(lastQuery()).toMatchObject({ q: 'r-1' })
  })

  it('「重置」清空全部条件并重新读取', async () => {
    const wrapper = await mountView()
    await wrapper.get('[data-testid="run-filter-status-failed"]').trigger('click')
    await wrapper.get('[data-testid="run-search"]').setValue('boom')
    await wrapper.get('[data-testid="run-filter-reset"]').trigger('click')
    await flushPromises()

    expect(lastQuery()).toEqual({ page: 1, pageSize: PAGE_SIZE })
    expect((wrapper.get('[data-testid="run-search"]').element as HTMLInputElement).value).toBe('')
    expect(wrapper.get('[data-testid="run-filter-status-all"]').attributes('aria-pressed')).toBe('true')
  })

  it('「刷新」按当前条件重读当前页', async () => {
    const wrapper = await mountView()
    await wrapper.get('[data-testid="run-filter-status-success"]').trigger('click')
    await wrapper.get('[data-testid="logs-refresh"]').trigger('click')
    await flushPromises()

    expect(lastQuery()).toMatchObject({ page: 1, status: 'success' })
  })
})

describe('WorkflowLogsView 分页', () => {
  it('下一页带筛选翻页，边界按钮禁用', async () => {
    apiMock.listWorkflowRuns.mockResolvedValue(page([run('r-1')], 45, 1))
    const wrapper = await mountView()
    expect(wrapper.get('[data-testid="run-page-info"]').text()).toContain('1 / 3 · 共 45 条')
    expect(wrapper.get('[data-testid="run-page-prev"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-testid="run-page-next"]').attributes('disabled')).toBeUndefined()

    await wrapper.get('[data-testid="run-filter-status-failed"]').trigger('click')
    apiMock.listWorkflowRuns.mockResolvedValue(page([run('r-21')], 45, 2))
    await wrapper.get('[data-testid="run-page-next"]').trigger('click')
    await flushPromises()

    expect(lastQuery()).toMatchObject({ page: 2, pageSize: PAGE_SIZE, status: 'failed' })
    expect(wrapper.get('[data-testid="run-page-info"]').text()).toContain('2 / 3')
    expect(wrapper.get('[data-testid="run-page-prev"]').attributes('disabled')).toBeUndefined()
  })
})

it('separates list failure from empty results and supplies an explicit retry', async () => {
  apiMock.listWorkflowRuns.mockRejectedValueOnce(new Error('503'))
  const w = await mountView()
  expect(w.find('[data-testid="run-list-empty"]').exists()).toBe(false)
  await w.get('[data-testid="run-list-retry"]').trigger('click'); await flushPromises()
  expect(w.find('[data-testid="run-list-error"]').exists()).toBe(false)
  expect(w.find('[data-testid="run-list-item-r-1"]').exists()).toBe(true)
  w.unmount()
})

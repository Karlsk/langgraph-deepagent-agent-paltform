// @vitest-environment happy-dom
/**
 * WorkflowAppShell 页壳测试：
 * - mock `@/api/workflow` 的 listWorkflows（页壳只取展示元信息）；
 * - 用真实 RouterLink + memory router 断言导航 href 与当前项高亮；
 * - 元信息缺失 / 请求失败时回落到 workflow_id，不阻塞主内容。
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { RouterLink, createMemoryHistory, createRouter } from 'vue-router'

import WorkflowAppShell from '@/views/workflow/WorkflowAppShell.vue'
import type { WorkflowSummary } from '@/api/workflow'

const { apiMock } = vi.hoisted(() => ({ apiMock: { listWorkflows: vi.fn() } }))
vi.mock('@/api/workflow', () => apiMock)

const ROWS: WorkflowSummary[] = [
  { workflow_id: 'wf-alpha', name: 'Alpha 巡检', kind: 'task', node_count: 3, entry_point: 'start', status: 'published', version: 4 },
  { workflow_id: 'wf-chat', name: 'Chat 流', kind: 'chat', node_count: 2, entry_point: 'init', status: 'draft', version: 1 },
  { workflow_id: 'wf-noname', kind: 'task', node_count: 1, entry_point: 'run' },
]

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/workflow', name: 'workflow', component: { template: '<div />' } },
      { path: '/workflow/:workflowId/:section', name: 'workflow-section', component: { template: '<div />' } },
    ],
  })
}

async function mountShell(workflowId: string, active: 'design' | 'api' | 'logs' | 'monitoring' = 'logs') {
  const router = makeRouter()
  await router.push('/workflow')
  await router.isReady()
  const wrapper = mount(WorkflowAppShell, {
    props: { workflowId, active },
    global: { plugins: [router], stubs: { 'router-link': RouterLink } },
    slots: { default: '<p class="slot-probe">内容</p>' },
  })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  vi.clearAllMocks()
  apiMock.listWorkflows.mockResolvedValue(ROWS.map((row) => ({ ...row })))
})

describe('WorkflowAppShell 元信息', () => {
  it('挂载调 listWorkflows() 并按 id 命中名称 / kind / 状态 / 版本', async () => {
    const wrapper = await mountShell('wf-alpha')

    expect(apiMock.listWorkflows).toHaveBeenCalledTimes(1)
    expect(wrapper.find('[data-testid="workflow-shell-wf-alpha"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="shell-title"]').text()).toBe('Alpha 巡检')
    expect(wrapper.text()).toContain('任务型 · 已发布 · v4')
    expect(wrapper.text()).toContain('A')
  })

  it('chat 型 + 草稿：kind / 状态文案跟随 summary', async () => {
    const wrapper = await mountShell('wf-chat')

    expect(wrapper.text()).toContain('对话型 · 草稿 · v1')
  })

  it('summary 无 name → 标题回落 workflow_id；版本缺省为 v1', async () => {
    const wrapper = await mountShell('wf-noname')

    expect(wrapper.get('[data-testid="shell-title"]').text()).toBe('wf-noname')
    expect(wrapper.text()).toContain('任务型 · 草稿 · v1')
  })

  it('列表里查不到该 id → 仍渲染页壳，标题用 workflow_id', async () => {
    const wrapper = await mountShell('wf-missing')

    expect(wrapper.get('[data-testid="shell-title"]').text()).toBe('wf-missing')
    expect(wrapper.find('.slot-probe').exists()).toBe(true)
  })

  it('listWorkflows 失败 → 不抛错，标题回落 workflow_id', async () => {
    apiMock.listWorkflows.mockRejectedValue(new Error('network error'))
    const wrapper = await mountShell('wf-alpha')

    expect(wrapper.get('[data-testid="shell-title"]').text()).toBe('wf-alpha')
    expect(wrapper.find('.slot-probe').exists()).toBe(true)
  })

  it('workflowId 变化后重新读取元信息', async () => {
    const wrapper = await mountShell('wf-alpha')
    await wrapper.setProps({ workflowId: 'wf-chat' })
    await flushPromises()

    expect(apiMock.listWorkflows).toHaveBeenCalledTimes(2)
    expect(wrapper.get('[data-testid="shell-title"]').text()).toBe('Chat 流')
    expect(wrapper.find('[data-testid="workflow-shell-wf-chat"]').exists()).toBe(true)
  })
})

describe('WorkflowAppShell 导航', () => {
  it('四个入口 href 指向子页，返回指向工作流管理', async () => {
    const wrapper = await mountShell('wf-alpha')

    expect(wrapper.get('[data-testid="shell-nav-design"]').attributes('href')).toBe('/workflow/wf-alpha/design')
    expect(wrapper.get('[data-testid="shell-nav-api"]').attributes('href')).toBe('/workflow/wf-alpha/api')
    expect(wrapper.get('[data-testid="shell-nav-logs"]').attributes('href')).toBe('/workflow/wf-alpha/logs')
    expect(wrapper.get('[data-testid="shell-nav-monitoring"]').attributes('href')).toBe('/workflow/wf-alpha/monitoring')
    expect(wrapper.get('[data-testid="shell-back"]').attributes('href')).toBe('/workflow')
  })

  it('active 决定当前项高亮与 aria-current', async () => {
    const wrapper = await mountShell('wf-alpha', 'api')

    expect(wrapper.get('[data-testid="shell-nav-api"]').classes()).toContain('is-active')
    expect(wrapper.get('[data-testid="shell-nav-api"]').attributes('aria-current')).toBe('page')
    expect(wrapper.get('[data-testid="shell-nav-logs"]').classes()).not.toContain('is-active')
    expect(wrapper.get('[data-testid="shell-nav-logs"]').attributes('aria-current')).toBeUndefined()
  })

  it('默认插槽渲染主内容', async () => {
    const wrapper = await mountShell('wf-alpha')

    expect(wrapper.get('.workflow-app-shell__content').text()).toContain('内容')
  })
})

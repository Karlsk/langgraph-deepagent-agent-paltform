// @vitest-environment happy-dom
/**
 * WorkflowAppCard：卡片信息投影 + 溢出菜单事件。
 * 只验证展示与 emit，路由跳转由列表页承担（见 tests/workflow-list-view.spec.ts）。
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'

import WorkflowAppCard from '@/views/workflow/WorkflowAppCard.vue'
import type { WorkflowSummary } from '@/api/workflow'

function card(summary: Partial<WorkflowSummary> = {}) {
  return mount(WorkflowAppCard, {
    props: {
      summary: {
        workflow_id: 'wf-demo',
        node_count: 4,
        entry_point: 'start',
        kind: 'task',
        status: 'published',
        version: 7,
        name: 'Demo 巡检流',
        description: '每日巡检',
        ...summary,
      } as WorkflowSummary,
    },
  })
}

describe('WorkflowAppCard 展示', () => {
  it('渲染名称、ID、类型、状态版本、节点数、入口与描述', () => {
    const wrapper = card()
    expect(wrapper.get('[data-testid="card-design-wf-demo"]').text()).toBe('Demo 巡检流')
    expect(wrapper.text()).toContain('wf-demo')
    expect(wrapper.text()).toContain('已发布 · v7')
    expect(wrapper.text()).toContain('任务')
    expect(wrapper.text()).toContain('4')
    expect(wrapper.text()).toContain('start')
    expect(wrapper.get('[data-testid="card-desc-wf-demo"]').text()).toBe('每日巡检')
  })

  it('name 缺失回落 workflow_id，description 缺失给占位，status/version 缺失给草稿 v1', () => {
    const wrapper = card({ name: '   ', description: undefined, status: undefined, version: undefined })
    expect(wrapper.get('[data-testid="card-design-wf-demo"]').text()).toBe('wf-demo')
    expect(wrapper.get('[data-testid="card-desc-wf-demo"]').text()).toBe('暂无描述')
    expect(wrapper.text()).toContain('草稿 · v1')
  })

  it('chat 型标记 data-kind=chat 且入口缺失显示破折号', () => {
    const wrapper = card({ kind: 'chat', entry_point: '' })
    expect(wrapper.get('[data-testid="workflow-card-wf-demo"]').attributes('data-kind')).toBe('chat')
    expect(wrapper.text()).toContain('对话')
    expect(wrapper.text()).toContain('—')
  })

  it('首字母作为图标字符（中文名取首字）', () => {
    expect(card().get('.workflow-app-card__monogram').text()).toBe('D')
    expect(card({ name: '巡检' }).get('.workflow-app-card__monogram').text()).toBe('巡')
  })
})

describe('WorkflowAppCard 交互', () => {
  it('标题与「编排」都 emit design', async () => {
    const wrapper = card()
    await wrapper.get('[data-testid="card-design-wf-demo"]').trigger('click')
    await wrapper.get('[data-testid="card-open-wf-demo"]').trigger('click')
    expect(wrapper.emitted('design')).toHaveLength(2)
  })

  it('日志 / 监测按钮各自 emit', async () => {
    const wrapper = card()
    await wrapper.get('[data-testid="card-logs-wf-demo"]').trigger('click')
    await wrapper.get('[data-testid="card-monitoring-wf-demo"]').trigger('click')
    expect(wrapper.emitted('logs')).toHaveLength(1)
    expect(wrapper.emitted('monitoring')).toHaveLength(1)
  })

  it('菜单默认收起，展开后可触发 api / execute / remove 并自动收起', async () => {
    const wrapper = card()
    expect(wrapper.find('[data-testid="card-menu-list"]').exists()).toBe(false)

    await wrapper.get('[data-testid="card-menu"]').trigger('click')
    expect(wrapper.find('[data-testid="card-menu-list"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="card-menu"]').attributes('aria-expanded')).toBe('true')

    await wrapper.get('[data-testid="card-action-api"]').trigger('click')
    expect(wrapper.emitted('api')).toHaveLength(1)
    expect(wrapper.find('[data-testid="card-menu-list"]').exists()).toBe(false)

    await wrapper.get('[data-testid="card-menu"]').trigger('click')
    await wrapper.get('[data-testid="card-action-execute"]').trigger('click')
    expect(wrapper.emitted('execute')).toHaveLength(1)

    await wrapper.get('[data-testid="card-menu"]').trigger('click')
    await wrapper.get('[data-testid="card-action-delete"]').trigger('click')
    expect(wrapper.emitted('remove')).toHaveLength(1)
  })
})

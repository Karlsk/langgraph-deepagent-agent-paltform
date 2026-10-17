// @vitest-environment happy-dom
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import WorkflowAppCard from '@/views/workflow/WorkflowAppCard.vue'
import type { WorkflowSummary } from '@/api/workflow'
import { resourceCardStubs } from '../helpers/resourceCardStubs'

function card(summary: Partial<WorkflowSummary> = {}) {
  return mount(WorkflowAppCard, {
    props: { summary: { workflow_id: 'wf-demo', node_count: 4, entry_point: 'start', kind: 'task', status: 'published', version: 7, name: 'Demo 巡检流', description: '每日巡检', ...summary } },
    global: { stubs: resourceCardStubs },
  })
}
function action(wrapper: VueWrapper, text: string) {
  return wrapper.findAll('button').find(button => button.text() === text)!
}
describe('WorkflowAppCard presentation and original actions', () => {
  it('keeps summary metadata but moves rawID and entry into advanced information', async () => {
    const wrapper = card()
    expect(wrapper.text()).toContain('工作流')
    expect(wrapper.text()).toContain('Demo 巡检流')
    expect(wrapper.text()).toContain('已发布')
    expect(wrapper.text()).toContain('v7')
    expect(wrapper.text()).toContain('4 节点')
    expect(wrapper.text()).toContain('每日巡检')
    expect(wrapper.text()).not.toContain('wf-demo')
    expect(wrapper.text()).not.toContain('start')
    expect(action(wrapper, '详细信息')).toBeDefined()
    await action(wrapper, '详细信息').trigger('click')
    expect(wrapper.get('[role=dialog]').text()).toContain('wf-demo')
    expect(wrapper.get('[role=dialog]').text()).toContain('start')
    await action(wrapper, '关闭').trigger('click')
    expect(wrapper.find('[role=dialog]').exists()).toBe(false)
    wrapper.unmount()
  })
  it('falls back to ID/name and description but never invents unknown status/version', () => {
    const wrapper = card({ name: ' ', description: undefined, status: undefined, version: undefined })
    expect(wrapper.text()).toContain('wf-demo')
    expect(wrapper.text()).toContain('暂无描述')
    expect(wrapper.text()).toContain('状态未知')
    expect(wrapper.text()).toContain('版本未记录')
    expect(wrapper.text()).not.toContain('v1')
    wrapper.unmount()
  })
  it('chat has no task-run menu and preserves unavailable entry feedback in details', async () => {
    const wrapper = card({ kind: 'chat', entry_point: '' })
    expect(wrapper.get('[data-kind=chat]').attributes('data-kind')).toBe('chat')
    expect(wrapper.text()).toContain('对话')
    expect(action(wrapper, '试运行')).toBeUndefined()
    expect(action(wrapper, '详细信息')).toBeDefined()
    await action(wrapper, '详细信息').trigger('click')
    expect(wrapper.get('[role=dialog]').text()).toContain('未记录')
    wrapper.unmount()
  })
  it('keeps the title monogram for Latin and Chinese names', () => {
    const latin = card(); const chinese = card({ name: '巡检' })
    expect(latin.get('.web-agent-resource-card__icon').text()).toBe('D')
    expect(chinese.get('.web-agent-resource-card__icon').text()).toBe('巡')
    latin.unmount(); chinese.unmount()
  })
  it('opens design from the native primary button', async () => {
    const wrapper = card()
    expect(wrapper.find('button[aria-label="编排：Demo 巡检流"]').exists()).toBe(true)
    await wrapper.get('button[aria-label="编排：Demo 巡检流"]').trigger('click')
    expect(wrapper.emitted('design')).toHaveLength(1)
    wrapper.unmount()
  })
  it('preserves logs/monitoring/API routing events without a primary event', async () => {
    const wrapper = card()
    for (const [label, event] of [['日志', 'logs'], ['监测', 'monitoring'], ['访问 API', 'api']]) {
      expect(action(wrapper, label!)).toBeDefined()
      await action(wrapper, label!).trigger('click')
      expect(wrapper.emitted(event!)).toHaveLength(1)
    }
    expect(wrapper.emitted('design')).toBeUndefined()
    wrapper.unmount()
  })
  it('keeps task run and danger delete separate from primary navigation', async () => {
    const wrapper = card()
    expect(action(wrapper, '试运行')).toBeDefined()
    await action(wrapper, '试运行').trigger('click')
    await action(wrapper, '删除').trigger('click')
    expect(wrapper.emitted('execute')).toHaveLength(1)
    expect(wrapper.emitted('remove')).toHaveLength(1)
    expect(wrapper.emitted('design')).toBeUndefined()
    wrapper.unmount()
  })
})

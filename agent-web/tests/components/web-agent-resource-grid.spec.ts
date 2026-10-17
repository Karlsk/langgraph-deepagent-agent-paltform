// @vitest-environment happy-dom
import { expect, it } from 'vitest'
import { h } from 'vue'
import { mount } from '@vue/test-utils'
import WebAgentResourceGrid from '@/components/WebAgentResourceGrid.vue'

function grid(extra = {}) {
  return mount(WebAgentResourceGrid, {
    props: { loading: false, hasData: false, filtered: false, emptyMessage: '还没有工作流', ...extra },
    slots: { create: () => h('button', '新建'), default: () => h('article', '已有卡片') },
  })
}
it.each([
  [{}, '还没有工作流'],
  [{ filtered: true }, '没有匹配'],
  [{ loading: true }, '加载中'],
  [{ error: new Error('offline') }, '加载失败'],
])('distinguishes current grid state %s', (props, message) => {
  const wrapper = grid(props)
  expect(wrapper.text()).toContain(message)
  expect(wrapper.find('button').exists()).toBe(true)
  expect(wrapper.find('article').exists()).toBe(false)
  wrapper.unmount()
})
it('retains cards with a visible stale-data marker while loading', () => {
  const wrapper = grid({ hasData: true, loading: true })
  expect(wrapper.attributes('aria-busy')).toBe('true')
  expect(wrapper.text()).toContain('上次成功结果')
  expect(wrapper.find('article').exists()).toBe(true)
  expect(wrapper.find('[role=status]').exists()).toBe(true)
  wrapper.unmount()
})
it('shows retry above retained cards instead of a successful empty message', async () => {
  const wrapper = grid({ hasData: true, error: new Error('offline') })
  expect(wrapper.find('[role=alert]').exists()).toBe(true)
  await wrapper.get('[role=alert] button').trigger('click')
  expect(wrapper.emitted('retry')).toHaveLength(1)
  expect(wrapper.text()).not.toContain('还没有工作流')
  expect(wrapper.find('article').exists()).toBe(true)
  wrapper.unmount()
})

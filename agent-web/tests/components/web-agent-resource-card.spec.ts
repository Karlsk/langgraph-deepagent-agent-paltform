// @vitest-environment happy-dom
import { expect, it } from 'vitest'
import { defineComponent, h } from 'vue'
import { mount } from '@vue/test-utils'
import WebAgentResourceCard from '@/components/WebAgentResourceCard.vue'

const Dropdown = defineComponent({
  name: 'ElDropdown', emits: ['command'],
  setup(_, { slots }) { return () => h('div', [slots.default?.(), slots.dropdown?.()]) },
})
const MenuItem = defineComponent({
  name: 'ElDropdownItem', props: ['command', 'disabled', 'divided'],
  setup(props, { slots }) { return () => h('li', { 'aria-disabled': props.disabled }, slots.default?.()) },
})
function card(extra = {}, slots = {}) {
  return mount(WebAgentResourceCard, {
    props: { title: 'resource-1', identityLabel: '工作流', primaryLabel: '编排', actions: [{ key: 'delete', label: '删除', danger: true }], ...extra },
    slots,
    global: { stubs: { ElDropdown: Dropdown, ElDropdownMenu: { template: '<ul><slot /></ul>' }, ElDropdownItem: MenuItem } },
  })
}
it('shows identity and safe description fallback with supplied metadata/icon', () => {
  const wrapper = card({ description: '   ', statusText: '草稿', statusType: 'warning' }, {
    metadata: () => h('span', 'v7 · 4节点'), icon: () => h('span', '图'),
  })
  expect(wrapper.text()).toContain('工作流')
  expect(wrapper.text()).toContain('暂无描述')
  expect(wrapper.text()).toContain('草稿')
  expect(wrapper.text()).toContain('v7 · 4节点')
  expect(wrapper.text()).toContain('图')
  expect(wrapper.find('button').exists()).toBe(true)
  wrapper.unmount()
})
it('isolates the primary entry from every menu action', async () => {
  const wrapper = card({ actions: [{ key: 'logs', label: '日志' }, { key: 'delete', label: '删除', danger: true }] })
  const primary = wrapper.find('button[aria-label="编排：resource-1"]')
  expect(primary.exists()).toBe(true)
  await primary.trigger('click')
  expect(wrapper.emitted('open')).toHaveLength(1)
  expect(wrapper.emitted('action')).toBeUndefined()
  wrapper.findComponent(Dropdown).vm.$emit('command', 'logs')
  wrapper.findComponent(Dropdown).vm.$emit('command', 'delete')
  expect(wrapper.emitted('action')).toEqual([['logs'], ['delete']])
  expect(wrapper.emitted('open')).toHaveLength(1)
  expect(wrapper.get('button[aria-label="更多操作：resource-1"]').attributes('type')).toBe('button')
  wrapper.unmount()
})
it('rejects disabled, pending and unknown commands without primary navigation', () => {
  const wrapper = card({ primaryDisabled: true, primaryHint: '目标不可用', actions: [{ key: 'delete', label: '删除', disabled: true, hint: '系统应用禁删' }, { key: 'publish', label: '发布', loading: true }] })
  expect(wrapper.find('button[disabled]').exists()).toBe(true)
  const menu = wrapper.findComponent(Dropdown)
  expect(menu.exists()).toBe(true)
  for (const command of ['delete', 'publish', 'unknown']) menu.vm.$emit('command', command)
  expect(wrapper.emitted('action')).toBeUndefined()
  expect(wrapper.emitted('open')).toBeUndefined()
  expect(wrapper.findAllComponents(MenuItem).every(item => item.props('disabled'))).toBe(true)
  wrapper.unmount()
})
it('renders a readonly card without a write menu', () => {
  const wrapper = card({ actions: [] })
  expect(wrapper.text()).toContain('resource-1')
  expect(wrapper.findComponent(Dropdown).exists()).toBe(false)
  wrapper.unmount()
})

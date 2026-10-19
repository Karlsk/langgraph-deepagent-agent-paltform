// @vitest-environment happy-dom
import { expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { mount } from '@vue/test-utils'
import WebAgentResourceCard from '@/components/WebAgentResourceCard.vue'

const closeDropdown = vi.fn()
const Dropdown = defineComponent({
  name: 'ElDropdown', emits: ['command'],
  setup(_, { slots, expose }) { expose({ handleClose: closeDropdown }); return () => h('div', [slots.default?.(), slots.dropdown?.()]) },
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

it('returns focus to its trigger before an action opens a modal', async () => {
  let actionFocus: Element | null = null
  const wrapper = mount(WebAgentResourceCard, {
    attachTo: document.body,
    props: { title: 'modal', identityLabel: '工作流', primaryLabel: '编排', actions: [{ key: 'details', label: '详情' }], onAction: () => { actionFocus = document.activeElement } },
    global: { stubs: { ElDropdown: Dropdown, ElDropdownMenu: { template: '<ul role="menu"><slot /></ul>' }, ElDropdownItem: MenuItem } },
  })
  const trigger = wrapper.get('button[aria-label="更多操作：modal"]')
  const item = wrapper.get('li').element as HTMLElement
  item.tabIndex = -1
  item.focus()
  wrapper.findComponent(Dropdown).vm.$emit('command', 'details')
  expect(actionFocus).toBe(trigger.element)
  wrapper.unmount()
})
it('restores closing-menu focus without stealing an outside control focus', async () => {
  const wrapper = mount(WebAgentResourceCard, {
    attachTo: document.body,
    props: { title: 'focus', identityLabel: '工作流', primaryLabel: '编排', actions: [{ key: 'logs', label: '日志' }] },
    global: { stubs: { ElDropdown: Dropdown, ElDropdownMenu: { template: '<ul role="menu"><slot /></ul>' }, ElDropdownItem: MenuItem } },
  })
  const trigger = wrapper.get('button[aria-label="更多操作：focus"]').element as HTMLButtonElement
  trigger.id = 'focus-trigger'
  const menu = wrapper.get('ul').element
  menu.setAttribute('aria-labelledby', trigger.id)
  const item = wrapper.get('li').element as HTMLElement
  item.tabIndex = -1
  item.focus()
  wrapper.findComponent(Dropdown).vm.$emit('visible-change', false)
  expect(document.activeElement).toBe(trigger)
  const outside = document.createElement('button')
  document.body.append(outside)
  outside.focus()
  wrapper.findComponent(Dropdown).vm.$emit('visible-change', false)
  expect(document.activeElement).toBe(outside)
  outside.remove()
  wrapper.unmount()
})

it('closes the vendor menu on Escape and restores its persistent trigger', async () => {
  closeDropdown.mockClear()
  const wrapper = mount(WebAgentResourceCard, {
    attachTo: document.body,
    props: { title: 'escape', identityLabel: '工作流', primaryLabel: '编排', actions: [{ key: 'logs', label: '日志' }] },
    global: { stubs: { ElDropdown: Dropdown, ElDropdownMenu: { template: '<ul role="menu"><slot /></ul>' }, ElDropdownItem: MenuItem } },
  })
  const item = wrapper.get('li').element as HTMLElement
  item.tabIndex = -1
  item.focus()
  await wrapper.get('ul').trigger('keydown', { key: 'Escape', code: 'Escape' })
  expect(closeDropdown).toHaveBeenCalledOnce()
  expect(document.activeElement).toBe(wrapper.get('button[aria-label="更多操作：escape"]').element)
  expect(wrapper.emitted('action')).toBeUndefined()
  wrapper.unmount()
})

it('handles Escape from a focused menu item before the vendor self-only key handler', async () => {
  closeDropdown.mockClear()
  // ElDropdownMenu consumes onKeydown and invokes it only for events targeting its ul.
  // Keep that vendor boundary while stubbing its layout and focus implementation.
  const SelfKeyMenu = defineComponent({
    props: ['onKeydown'],
    setup(props, { slots }) {
      return () => h('ul', { role: 'menu', onKeydown: (event: KeyboardEvent) => {
        if (event.target === event.currentTarget) props.onKeydown?.(event)
      } }, slots.default?.())
    },
  })
  const wrapper = mount(WebAgentResourceCard, {
    attachTo: document.body,
    props: { title: 'keyboard', identityLabel: '提供商', primaryLabel: '模型管理', actions: [{ key: 'edit', label: '编辑' }, { key: 'test', label: '测试连接' }] },
    global: { stubs: { ElDropdown: Dropdown, ElDropdownMenu: SelfKeyMenu, ElDropdownItem: MenuItem } },
  })
  try {
    const item = wrapper.findAll('li')[1]!.element as HTMLElement
    item.tabIndex = -1; item.focus()
    await wrapper.findAll('li')[1]!.trigger('keydown', { key: 'Escape', code: 'Escape' })
    expect(closeDropdown).toHaveBeenCalledOnce()
    expect(document.activeElement).toBe(wrapper.get('button[aria-label="更多操作：keyboard"]').element)
    expect(wrapper.emitted('action')).toBeUndefined()
  } finally { wrapper.unmount() }
})

// @vitest-environment happy-dom
/**
 * CanvasContextMenu 组件测试：项渲染、action emit、Escape / 外点关闭、disabled 项。
 */
import { describe, expect, it, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import type { Component } from 'vue'

import CanvasContextMenu from '@/views/workflow/canvas/CanvasContextMenu.vue'
import type { ContextMenuItem } from '@/views/workflow/canvas/CanvasContextMenu.vue'

const items: ContextMenuItem[] = [
  { id: 'add-node', label: '添加节点' },
  { id: 'add-comment', label: '添加注释', disabled: true, hint: '即将上线' },
  { id: 'remove', label: '删除节点', danger: true },
]

function mountMenu(visible = true) {
  return mount(CanvasContextMenu as Component, {
    props: { visible, x: 120, y: 80, items },
    attachTo: document.body,
  })
}

describe('CanvasContextMenu 画布右键菜单', () => {
  it('visible 时渲染菜单与全部菜单项', () => {
    const wrapper = mountMenu()
    expect(wrapper.get('[data-testid="canvas-context-menu"]').attributes('style')).toContain('left: 120px')
    expect(wrapper.get('[data-testid="canvas-context-menu"]').attributes('style')).toContain('top: 80px')
    expect(wrapper.findAll('button')).toHaveLength(3)
    expect(wrapper.get('[data-testid="ctx-item-add-node"]').text()).toBe('添加节点')
  })

  it('visible=false 时不渲染', () => {
    const wrapper = mountMenu(false)
    expect(wrapper.find('[data-testid="canvas-context-menu"]').exists()).toBe(false)
  })

  it('点击菜单项 emit action(id) 且 disabled 项不触发', async () => {
    const wrapper = mountMenu()
    await wrapper.get('[data-testid="ctx-item-add-node"]').trigger('click')
    expect(wrapper.emitted('action')).toEqual([['add-node']])
    await wrapper.get('[data-testid="ctx-item-add-comment"]').trigger('click')
    expect(wrapper.emitted('action')).toHaveLength(1)
    expect(wrapper.get('[data-testid="ctx-item-add-comment"]').attributes('disabled')).toBeDefined()
  })

  it('Escape 关闭菜单', async () => {
    const wrapper = mountMenu()
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await wrapper.vm.$nextTick()
    expect(wrapper.emitted('close')).toHaveLength(1)
  })

  it('菜单外 pointerdown 关闭，菜单内 pointerdown 不关闭', async () => {
    const wrapper = mountMenu()
    document.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))
    await wrapper.vm.$nextTick()
    expect(wrapper.emitted('close')).toHaveLength(1)
    await wrapper.get('[data-testid="canvas-context-menu"]').trigger('pointerdown')
    expect(wrapper.emitted('close')).toHaveLength(1)
  })

  it('卸载后移除全局监听', async () => {
    const wrapper = mountMenu()
    wrapper.unmount()
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    document.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))
    expect(wrapper.emitted('close')).toBeUndefined()
  })
})

it('keeps all actions inside the viewport at a bottom corner and after resize', async () => {
  const width = Object.getOwnPropertyDescriptor(window, 'innerWidth')!
  const height = Object.getOwnPropertyDescriptor(window, 'innerHeight')!
  Object.defineProperty(window, 'innerWidth', { configurable: true, value: 320 })
  Object.defineProperty(window, 'innerHeight', { configurable: true, value: 240 })
  const bounds = vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue(DOMRect.fromRect({ width: 200, height: 160 }))
  const wrapper = mountMenu(false)
  try {
    await wrapper.setProps({ visible: true, x: 315, y: 235 })
    await flushPromises()
    const style = () => wrapper.get('[role="menu"]').attributes('style')
    expect(style()).toContain('left: 112px')
    expect(style()).toContain('top: 72px')
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 180 })
    Object.defineProperty(window, 'innerHeight', { configurable: true, value: 100 })
    window.dispatchEvent(new Event('resize')); await flushPromises()
    expect(style()).toContain('left: 8px')
    expect(style()).toContain('top: 8px')
  } finally {
    wrapper.unmount(); bounds.mockRestore()
    Object.defineProperty(window, 'innerWidth', width)
    Object.defineProperty(window, 'innerHeight', height)
  }
})

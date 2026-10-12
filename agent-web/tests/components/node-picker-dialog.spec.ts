// @vitest-environment happy-dom
/**
 * NodePickerDialog 组件测试：open(position) API、分类分组、中英文搜索过滤、pick 携带位置。
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { Component } from 'vue'

import NodePickerDialog from '@/views/workflow/canvas/NodePickerDialog.vue'

const stubs = { ElDialog: { template: '<div><slot /><slot name="footer" /></div>' } }

function mountPicker() {
  return mount(NodePickerDialog as Component, { global: { stubs } })
}

describe('NodePickerDialog 节点选择弹窗', () => {
  it('open(position) 后渲染六个节点项，按三个分类分组', async () => {
    const wrapper = mountPicker()
    ;(wrapper.vm as unknown as { open: (pos: { x: number; y: number }) => void }).open({ x: 32, y: 48 })
    await wrapper.vm.$nextTick()
    expect(wrapper.findAll('[data-testid^="node-picker-item-"]')).toHaveLength(6)
    for (const category of ['model', 'tools', 'orchestration']) {
      expect(wrapper.find(`[data-testid="node-picker-category-${category}"]`).exists()).toBe(true)
    }
  })

  it('中文与英文关键词都能过滤', async () => {
    const wrapper = mountPicker()
    ;(wrapper.vm as unknown as { open: (pos: { x: number; y: number }) => void }).open({ x: 0, y: 0 })
    await wrapper.vm.$nextTick()
    await wrapper.get('[data-testid="node-picker-search"]').setValue('遍历')
    expect(wrapper.findAll('[data-testid^="node-picker-item-"]')).toHaveLength(1)
    expect(wrapper.find('[data-testid="node-picker-item-loop"]').exists()).toBe(true)

    await wrapper.get('[data-testid="node-picker-search"]').setValue('agent')
    expect(wrapper.findAll('[data-testid^="node-picker-item-"]')).toHaveLength(1)
    expect(wrapper.find('[data-testid="node-picker-item-react"]').exists()).toBe(true)

    await wrapper.get('[data-testid="node-picker-search"]').setValue('不存在的东西')
    expect(wrapper.find('[data-testid="node-picker-empty"]').exists()).toBe(true)
  })

  it('点击节点项 emit pick 并携带 open 时的位置', async () => {
    const wrapper = mountPicker()
    ;(wrapper.vm as unknown as { open: (pos: { x: number; y: number }) => void }).open({ x: 15, y: -30 })
    await wrapper.vm.$nextTick()
    await wrapper.get('[data-testid="node-picker-item-http"]').trigger('click')
    expect(wrapper.emitted('pick')).toEqual([[{ type: 'http', position: { x: 15, y: -30 } }]])
  })

  it('搜索词同时匹配 type 本身', async () => {
    const wrapper = mountPicker()
    ;(wrapper.vm as unknown as { open: (pos: { x: number; y: number }) => void }).open({ x: 0, y: 0 })
    await wrapper.vm.$nextTick()
    await wrapper.get('[data-testid="node-picker-search"]').setValue('LLM')
    expect(wrapper.findAll('[data-testid^="node-picker-item-"]')).toHaveLength(1)
    expect(wrapper.find('[data-testid="node-picker-item-llm"]').exists()).toBe(true)
  })
})

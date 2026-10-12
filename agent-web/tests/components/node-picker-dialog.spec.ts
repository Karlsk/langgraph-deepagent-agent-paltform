// @vitest-environment happy-dom
/**
 * NodePickerDialog 组件测试：open(position) API、分类分组、中英文搜索过滤、
 * pick 载荷（普通节点 vs 输出节点）、chat 下输出条目禁用。
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { Component } from 'vue'

import NodePickerDialog from '@/views/workflow/canvas/NodePickerDialog.vue'
import { OUTPUT_PICKER_DISABLED_HINT } from '@/views/workflow/canvas/nodeCatalog'

const stubs = { ElDialog: { template: '<div><slot /><slot name="footer" /></div>' } }

function mountPicker(workflowKind: 'chat' | 'task' = 'task') {
  return mount(NodePickerDialog as Component, { props: { workflowKind }, global: { stubs } })
}
function openAt(wrapper: ReturnType<typeof mountPicker>, pos: { x: number; y: number }) {
  return (wrapper.vm as unknown as { open: (pos: { x: number; y: number }) => void }).open(pos)
}

describe('NodePickerDialog 节点选择弹窗', () => {
  it('open(position) 后渲染六个节点项 + 输出条目，按四个分类分组', async () => {
    const wrapper = mountPicker()
    openAt(wrapper, { x: 32, y: 48 })
    await wrapper.vm.$nextTick()
    expect(wrapper.findAll('[data-testid^="node-picker-item-"]')).toHaveLength(7)
    for (const category of ['model', 'tools', 'orchestration', 'io']) {
      expect(wrapper.find(`[data-testid="node-picker-category-${category}"]`).exists()).toBe(true)
    }
  })

  it('中文与英文关键词都能过滤', async () => {
    const wrapper = mountPicker()
    openAt(wrapper, { x: 0, y: 0 })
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

  it('搜索「输出」只剩输出条目', async () => {
    const wrapper = mountPicker()
    openAt(wrapper, { x: 0, y: 0 })
    await wrapper.vm.$nextTick()
    await wrapper.get('[data-testid="node-picker-search"]').setValue('输出')
    expect(wrapper.findAll('[data-testid^="node-picker-item-"]')).toHaveLength(1)
    expect(wrapper.find('[data-testid="node-picker-item-output"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="node-picker-empty"]').exists()).toBe(false)
  })

  it('点击节点项 emit pick（kind=node）并携带 open 时的位置', async () => {
    const wrapper = mountPicker()
    openAt(wrapper, { x: 15, y: -30 })
    await wrapper.vm.$nextTick()
    await wrapper.get('[data-testid="node-picker-item-http"]').trigger('click')
    expect(wrapper.emitted('pick')).toEqual([[{ kind: 'node', type: 'http', position: { x: 15, y: -30 } }]])
  })

  it('task 下点击输出条目 emit pick（kind=output）', async () => {
    const wrapper = mountPicker('task')
    openAt(wrapper, { x: 300, y: 120 })
    await wrapper.vm.$nextTick()
    expect(wrapper.get('[data-testid="node-picker-item-output"]').attributes('disabled')).toBeUndefined()
    await wrapper.get('[data-testid="node-picker-item-output"]').trigger('click')
    expect(wrapper.emitted('pick')).toEqual([[{ kind: 'output', position: { x: 300, y: 120 } }]])
  })

  it('chat 下输出条目禁用并给出原因，点击不 emit', async () => {
    const wrapper = mountPicker('chat')
    openAt(wrapper, { x: 0, y: 0 })
    await wrapper.vm.$nextTick()
    const item = wrapper.get('[data-testid="node-picker-item-output"]')
    expect(item.attributes('disabled')).toBeDefined()
    expect(item.attributes('title')).toBe(OUTPUT_PICKER_DISABLED_HINT)
    expect(item.text()).toContain(OUTPUT_PICKER_DISABLED_HINT)
    await item.trigger('click')
    expect(wrapper.emitted('pick')).toBeUndefined()
  })

  it('搜索词同时匹配 type 本身', async () => {
    const wrapper = mountPicker()
    openAt(wrapper, { x: 0, y: 0 })
    await wrapper.vm.$nextTick()
    await wrapper.get('[data-testid="node-picker-search"]').setValue('LLM')
    expect(wrapper.findAll('[data-testid^="node-picker-item-"]')).toHaveLength(1)
    expect(wrapper.find('[data-testid="node-picker-item-llm"]').exists()).toBe(true)
  })
})

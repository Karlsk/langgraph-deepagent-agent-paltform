// @vitest-environment happy-dom
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { VueFlow } from '@vue-flow/core'
import type { Component } from 'vue'
import WorkflowCanvas from '@/views/workflow/canvas/WorkflowCanvas.vue'

function node(position: { x: number; y: number }) {
  return { id: 'fetch', type: 'workflow', position, data: { node: { key: 'fetch', type: 'llm', name: 'Fetch', inputs: {}, config: {}, outputs: [], is_answer: false } } }
}

describe('WorkflowCanvas with installed Vue Flow', () => {
  it('turns a real nodesChange position event into an isolated parent update', async () => {
    const original = [node({ x: 10, y: 20 })]
    const wrapper = mount(WorkflowCanvas as Component, { props: { nodes: original, edges: [] } })
    const flow = wrapper.findComponent(VueFlow)
    expect(flow.exists()).toBe(true)
    await wrapper.vm.$nextTick()
    expect(wrapper.emitted('update:nodes')).toBeUndefined()
    flow.vm.$emit('nodesChange', [{ id: 'fetch', type: 'position', position: { x: 80, y: 90 }, dragging: false }])
    await wrapper.vm.$nextTick()
    expect(wrapper.emitted('update:nodes')?.at(-1)?.[0]).toEqual(expect.arrayContaining([
      expect.objectContaining({ id: 'fetch', position: { x: 80, y: 90 } }),
    ]))
    expect(original[0].position).toEqual({ x: 10, y: 20 })
    wrapper.unmount()
  })
})

it('intercepts a batch remove without publishing intermediate nodes or edges', async () => {
  const wrapper = mount(WorkflowCanvas as Component, { props: { nodes: [node({ x: 0, y: 0 })], edges: [{ id: 'edge', source: 'fetch', target: 'END' }] } })
  const flow = wrapper.findComponent(VueFlow)
  await wrapper.vm.$nextTick()
  flow.vm.$emit('nodesChange', [{ id: 'fetch', type: 'remove' }])
  flow.vm.$emit('edgesChange', [{ id: 'edge', type: 'remove' }])
  await wrapper.vm.$nextTick()
  expect(wrapper.emitted('delete-nodes')?.at(-1)?.[0]).toEqual(['fetch'])
  expect(wrapper.emitted('update:nodes')).toBeUndefined()
  expect(wrapper.emitted('update:edges')).toBeUndefined()
  wrapper.unmount()
})

it('keeps real VueFlow selection state while applying no automatic deletion', async () => {
  const wrapper = mount(WorkflowCanvas as Component, { props: { nodes: [node({ x: 0, y: 0 })], edges: [] } })
  const flow = wrapper.findComponent(VueFlow)
  await wrapper.vm.$nextTick()
  flow.vm.$emit('nodesChange', [{ id: 'fetch', type: 'select', selected: true }])
  await wrapper.vm.$nextTick()
  expect(wrapper.emitted('selection-change')?.at(-1)?.[0]).toEqual(['fetch'])
  wrapper.unmount()
})

it('gives controls accessible labels and keeps canvas unlocking disabled while readonly', async () => {
  const wrapper = mount(WorkflowCanvas as Component, { props: { nodes: [node({ x: 0, y: 0 })], edges: [], readonly: true } })
  await wrapper.vm.$nextTick()
  expect(wrapper.findAll('.canvas-control-label').map(item => item.text())).toEqual(expect.arrayContaining(['放大', '缩小', '适应画布']))
  expect(wrapper.get('[data-testid="canvas-interaction"]').attributes('disabled')).toBeDefined()
  await wrapper.setProps({ readonly: false })
  expect(wrapper.get('[data-testid="canvas-interaction"]').attributes('disabled')).toBeUndefined()
  wrapper.unmount()
})

it('lets Control or Command selection stay on the canvas without opening a node editor', async () => {
  const wrapper = mount(WorkflowCanvas as Component, { props: { nodes: [node({ x: 0, y: 0 })], edges: [] } })
  const flow = wrapper.getComponent(VueFlow)
  expect(flow.props('multiSelectionKeyCode')).toEqual(['Control', 'Meta'])
  for (const modifier of [{ ctrlKey: true }, { metaKey: true }]) {
    flow.vm.$emit('nodeClick', { node: { id: 'fetch' }, event: new MouseEvent('click', modifier) })
  }
  expect(wrapper.emitted('select-node')).toBeUndefined()
  flow.vm.$emit('nodeClick', { node: { id: 'fetch' }, event: new MouseEvent('click') })
  expect(wrapper.emitted('select-node')).toEqual([['fetch']])
  wrapper.unmount()
})

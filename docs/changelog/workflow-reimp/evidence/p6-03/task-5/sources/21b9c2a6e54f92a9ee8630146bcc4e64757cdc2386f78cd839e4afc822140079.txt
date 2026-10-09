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

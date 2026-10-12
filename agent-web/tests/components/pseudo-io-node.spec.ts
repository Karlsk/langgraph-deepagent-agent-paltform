// @vitest-environment happy-dom
/**
 * PseudoIoNode 组件测试：输入节点只有 source Handle、输出节点只有 target Handle、
 * kind 提示与 invalid 告警。
 */
import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import type { Component } from 'vue'

const { HandleStub } = vi.hoisted(() => ({
  HandleStub: {
    name: 'Handle',
    props: ['type', 'position'],
    template: '<div class="handle-stub" :data-type="type"></div>',
  },
}))
vi.mock('@vue-flow/core', () => ({ Handle: HandleStub, Position: { Top: 'top', Bottom: 'bottom' } }))

import PseudoIoNode from '@/views/workflow/canvas/PseudoIoNode.vue'
import type { OutputNodeView, PseudoIoNodeData } from '@/workflow/v2IoNodes'

function output(overrides: Partial<OutputNodeView> = {}): OutputNodeView {
  return { id: null, auto: true, source: null, sourceName: null, fields: [], ...overrides }
}
function mountNode(data: Partial<PseudoIoNodeData>) {
  const full: PseudoIoNodeData = { io: 'input', fields: [], kind: 'task', invalid: false, output: null, ...data }
  return mount(PseudoIoNode as Component, { props: { data: full } })
}

describe('PseudoIoNode 伪节点', () => {
  it('输入节点：data-testid=io-node-input，仅一个 source Handle', () => {
    const wrapper = mountNode({ io: 'input', fields: [{ key: 'q', type: 'str', required: true, default: null, description: '' }] })
    expect(wrapper.find('[data-testid="io-node-input"]').exists()).toBe(true)
    const handles = wrapper.findAll('.handle-stub')
    expect(handles).toHaveLength(1)
    expect(handles[0].attributes('data-type')).toBe('source')
    expect(wrapper.text()).toContain('1 个字段')
    expect(wrapper.text()).toContain('用户输入')
  })

  it('输出节点：仅一个 target Handle，显示绑定终端与字段数', () => {
    const wrapper = mountNode({
      io: 'output',
      output: output({ id: 'out-1', auto: false, source: 'llm_1', sourceName: 'LLM 1',
        fields: [{ key: 'response', ref: ['nodes', 'llm_1', 'outputs', 'response'], description: '' }] }),
    })
    const handles = wrapper.findAll('.handle-stub')
    expect(handles).toHaveLength(1)
    expect(handles[0].attributes('data-type')).toBe('target')
    expect(wrapper.text()).toContain('终端 LLM 1 · END')
    expect(wrapper.text()).toContain('1 个字段')
  })

  it('未连线的输出节点提示待连线；chat 输出是固定流式出口', () => {
    expect(mountNode({ io: 'output', output: output() }).text()).toContain('未连线 · END')
    expect(mountNode({ io: 'output', kind: 'chat', output: output() }).text()).toContain('固定流式出口')
  })

  it('chat 输入显示会话提示；task 无输出显示缺失告警', () => {
    const chatInput = mountNode({ io: 'input', kind: 'chat' })
    expect(chatInput.text()).toContain('chat 输入由会话提供')
    const taskOutput = mountNode({ io: 'output', kind: 'task', invalid: true, output: output() })
    expect(taskOutput.text()).toContain('task 需要至少一个输出字段')
    expect(taskOutput.find('[role="alert"]').exists()).toBe(true)
  })
})

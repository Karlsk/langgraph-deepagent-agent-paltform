// @vitest-environment happy-dom
/** Display-only input handle, chat prompt and invalid declaration. */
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
import type { PseudoIoNodeData } from '@/workflow/v2IoNodes'

function mountNode(data: Partial<PseudoIoNodeData>) {
  const full: PseudoIoNodeData = { io: 'input', fields: [], kind: 'task', invalid: false, ...data }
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

  it('chat 输入提示会话与非法声明', () => {
    const w = mountNode({ kind: 'chat', invalid: true })
    expect(w.text()).toContain('chat 输入由会话提供')
    expect(w.get('[role="alert"]').text()).toContain('inputs 必须为空')
  })
})

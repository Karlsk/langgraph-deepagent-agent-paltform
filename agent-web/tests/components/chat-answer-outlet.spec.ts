// @vitest-environment happy-dom
/**
 * ChatAnswerOutlet 组件测试：固定 answer 出口、提供方、廉价流式提示、
 * 遗留 answer 声明的警示与「改为流式」确认动作。
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { Component } from 'vue'

const elementPlus = vi.hoisted(() => ({ message: vi.fn(), confirm: vi.fn() }))
vi.mock('element-plus', () => ({ ElMessage: elementPlus.message, ElMessageBox: { confirm: elementPlus.confirm } }))

import ChatAnswerOutlet from '@/views/workflow/panel/ChatAnswerOutlet.vue'
import { createBlankWorkflow, type EdgeV2DTO, type FieldDefDTO, type NodeV2DTO, type WorkflowDefinitionV2DTO } from '@/workflow/v2Model'

function node(key: string, type = 'llm', isAnswer = false): NodeV2DTO {
  return { key, type, name: key, inputs: {}, config: {}, outputs: [], is_answer: isAnswer }
}
function edge(source: string, target: string, condition: EdgeV2DTO['condition'] = null): EdgeV2DTO {
  return { source, target, condition, label: null }
}
function definition(overrides: Partial<WorkflowDefinitionV2DTO> = {}): WorkflowDefinitionV2DTO {
  return { ...createBlankWorkflow('flow', 'chat'), nodes: [node('llm_1', 'llm', true)], edges: [edge('llm_1', 'END')], ...overrides }
}
function mountOutlet(overrides: Partial<WorkflowDefinitionV2DTO> = {}, readonly = false) {
  return mount(ChatAnswerOutlet as Component, { props: { definition: definition(overrides), readonly } })
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe('ChatAnswerOutlet chat 固定出口', () => {
  it('渲染只读 answer·str·流式，并列出 is_answer 提供方', () => {
    const wrapper = mountOutlet()
    expect(wrapper.get('[data-testid="chat-answer-outlet"]').text()).toContain('answer')
    expect(wrapper.get('[data-testid="chat-answer-outlet"]').text()).toContain('流式')
    expect(wrapper.get('[data-testid="chat-answer-providers"]').text()).toContain('llm_1')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(wrapper.findAll('input')).toHaveLength(0)
  })

  it('干净 chat 流式可证；loop/条件边/缺 is_answer 都列为不可证原因', () => {
    expect(mountOutlet().get('[data-testid="chat-streaming"]').text()).toContain('可证')

    const blocked = mountOutlet({
      nodes: [node('loop_a', 'loop'), node('body_a')],
      edges: [edge('loop_a', 'END', { op: 'eq', left: { ref: ['sys', 'trace_id'] }, right: 'x' })],
    })
    const text = blocked.get('[data-testid="chat-streaming"]').text()
    expect(text).toContain('不可证')
    expect(text).toContain('loop')
    expect(text).toContain('条件边')
    expect(blocked.get('[data-testid="chat-answer-missing"]').text()).toContain('ANSWER_OUTLET_MISSING')
  })

  it('遗留声明 answer：黄色警示流式已关闭，确认后清空 outputs', async () => {
    elementPlus.confirm.mockResolvedValue('confirm')
    const declared: FieldDefDTO[] = [{ key: 'answer', type: 'str', required: true, default: null, description: '' }]
    const wrapper = mountOutlet({ outputs: declared })
    expect(wrapper.get('[data-testid="chat-answer-legacy"]').text()).toContain('token 流式已关闭')
    expect(wrapper.get('[data-testid="chat-answer-legacy"]').text()).toContain('answer:str')

    await wrapper.get('[data-testid="chat-use-streaming"]').trigger('click')
    await flushPromises()
    expect(elementPlus.confirm).toHaveBeenCalledOnce()
    expect(wrapper.emitted('patch')).toEqual([[{ outputs: [] }]])
  })

  it('取消确认不清空 outputs', async () => {
    elementPlus.confirm.mockRejectedValue('cancel')
    const wrapper = mountOutlet({ outputs: [{ key: 'answer', type: 'str', required: true, default: null, description: '' }] })
    await wrapper.get('[data-testid="chat-use-streaming"]').trigger('click')
    await flushPromises()
    expect(wrapper.emitted('patch')).toBeUndefined()
  })

  it('readonly 下不提供改为流式动作', () => {
    const wrapper = mountOutlet({ outputs: [{ key: 'answer', type: 'str', required: true, default: null, description: '' }] }, true)
    expect(wrapper.find('[data-testid="chat-use-streaming"]').exists()).toBe(false)
  })
})

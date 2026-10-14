import { describe, expect, it } from 'vitest'
import { chatAnswerProviders, chatStreamingBlockers } from '@/workflow/v2Outputs'
import { createBlankWorkflow, type EdgeV2DTO, type NodeV2DTO, type WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
function node(key: string, type = 'llm', overrides: Partial<NodeV2DTO> = {}): NodeV2DTO {
  return { key, type, name: key, inputs: {}, config: {}, outputs: [], is_answer: false, ...overrides }
}
function edge(source: string, target: string, condition: EdgeV2DTO['condition'] = null): EdgeV2DTO {
  return { source, target, condition, label: null }
}
function definition(nodes: NodeV2DTO[], edges: EdgeV2DTO[], overrides: Partial<WorkflowDefinitionV2DTO> = {}): WorkflowDefinitionV2DTO {
  return { ...createBlankWorkflow('flow', 'task'), nodes, edges, ...overrides }
}
describe('chat 固定出口', () => {
  it('chatAnswerProviders 返回 is_answer 节点', () => {
    const def = definition([node('llm_1', 'llm', { is_answer: true }), node('llm_2')], [edge('llm_1', 'END')], { kind: 'chat' })
    expect(chatAnswerProviders(def).map(item => item.key)).toEqual(['llm_1'])
  })

  it('干净的单 llm chat 没有流式障碍', () => {
    const def = definition([node('llm_1', 'llm', { is_answer: true })], [edge('llm_1', 'END')], { kind: 'chat' })
    expect(chatStreamingBlockers(def)).toEqual([])
  })

  it('loop / 条件边 / 缺少 is_answer 都列为障碍', () => {
    const def = definition([node('loop_a', 'loop'), node('body_a')],
      [edge('loop_a', 'END', { op: 'eq', left: { ref: ['sys', 'trace_id'] }, right: 'x' })], { kind: 'chat' })
    const blockers = chatStreamingBlockers(def)
    expect(blockers.some(text => text.includes('loop'))).toBe(true)
    expect(blockers.some(text => text.includes('条件边'))).toBe(true)
    expect(blockers.some(text => text.includes('is_answer 节点数为 0'))).toBe(true)
  })

  it('is_answer 标在 react 上不可证流式（后端只支持 llm）', () => {
    const def = definition([node('agent', 'react', { is_answer: true })], [edge('agent', 'END')], { kind: 'chat' })
    const blockers = chatStreamingBlockers(def)
    expect(blockers.some(text => text.includes('react'))).toBe(true)
  })
})

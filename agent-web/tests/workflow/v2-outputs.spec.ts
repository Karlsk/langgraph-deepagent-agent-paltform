/**
 * v2Outputs 纯函数测试：引用类型推导与行内判定（V-23 预警）、并集重算
 * （幂等 + required/default 保留 + 未归属不丢 + 去重）、同名类型冲突、chat 回答出口与流式障碍。
 */
import { descriptors } from '../fixtures/node-descriptors'
import { describe, expect, it } from 'vitest'

import { buildOutputNodes, type CanvasOutputNode } from '@/workflow/v2IoNodes'
import {
  chatAnswerProviders, chatStreamingBlockers, conflictingKeys as conflictingKeysRaw, inspectOutputField as inspectOutputFieldRaw, unclaimedOutputs as unclaimedOutputsRaw, unionOutputs as unionOutputsRaw,
} from '@/workflow/v2Outputs'
import {
  createBlankWorkflow, type EdgeV2DTO, type FieldDefDTO, type FieldTypeDTO, type NodeV2DTO,
  type OutputFieldDraftDTO, type WorkflowDefinitionV2DTO,
} from '@/workflow/v2Model'

function node(key: string, type = 'llm', overrides: Partial<NodeV2DTO> = {}): NodeV2DTO {
  return { key, type, name: key, inputs: {}, config: {}, outputs: [], is_answer: false, ...overrides }
}
function edge(source: string, target: string, condition: EdgeV2DTO['condition'] = null): EdgeV2DTO {
  return { source, target, condition, label: null }
}
function field(key: string, type: FieldTypeDTO = 'str', overrides: Partial<FieldDefDTO> = {}): FieldDefDTO {
  return { key, type, required: true, default: null, description: '', ...overrides }
}
function draft(key: string, ref: string[] | null, description = ''): OutputFieldDraftDTO {
  return { key, ref, description }
}
function definition(nodes: NodeV2DTO[], edges: EdgeV2DTO[], overrides: Partial<WorkflowDefinitionV2DTO> = {}): WorkflowDefinitionV2DTO {
  return { ...createBlankWorkflow('flow', 'task'), nodes, edges, ...overrides }
}
/** unionOutputs 只读 fields/source，canvasId 与位置无关紧要。 */
function canvasNode(source: string | null, fields: OutputFieldDraftDTO[]): CanvasOutputNode {
  return { canvasId: `__io_output__:auto:${source ?? 'dangling'}`, id: null, source, position: { x: 0, y: 0 }, fields }
}
function issuesOf(field: OutputFieldDraftDTO, def: WorkflowDefinitionV2DTO, conflicts?: ReadonlySet<string>) {
  return inspectOutputField(field, def, null, conflicts).issues.map(issue => issue.code)
}

const LLM_TERMINAL = definition([node('a'), node('llm_1')], [edge('a', 'llm_1'), edge('llm_1', 'END')])

describe('inspectOutputField 引用推导与行内判定', () => {
  it('命中 llm 终端契约：type=str、出处 llm_1.response、无预警', () => {
    const verdict = inspectOutputField(draft('response', ['nodes', 'llm_1', 'outputs', 'response']), LLM_TERMINAL, null)
    expect(verdict).toMatchObject({ type: 'str', source: 'llm_1.response', refKey: 'response' })
    expect(verdict.issues).toEqual([])
  })

  it('命中 http 终端 status_code：type=int', () => {
    const def = definition([node('http_1', 'http')], [edge('http_1', 'END')])
    const verdict = inspectOutputField(draft('status_code', ['nodes', 'http_1', 'outputs', 'status_code']), def, null)
    expect(verdict).toMatchObject({ type: 'int', source: 'http_1.status_code', refKey: 'status_code' })
    expect(verdict.issues).toEqual([])
  })

  it('引用未声明契约的 python 终端：回落 str 并给 UNRESOLVED 提示', () => {
    const def = definition([node('py', 'python')], [edge('py', 'END')])
    const verdict = inspectOutputField(draft('payload', ['nodes', 'py', 'outputs', 'payload']), def, null)
    expect(verdict.type).toBe('str')
    expect(verdict.source).toBeNull()
    expect(issuesOf(draft('payload', ['nodes', 'py', 'outputs', 'payload']), def)).toEqual(['UNRESOLVED'])
  })

  it('名称与引用键不同：KEY_MISMATCH 预警并给出应填的键', () => {
    const issues = inspectOutputField(draft('answer', ['nodes', 'llm_1', 'outputs', 'response']), LLM_TERMINAL, null).issues
    expect(issues.map(issue => issue.code)).toEqual(['KEY_MISMATCH'])
    expect(issues[0].hint).toContain('OUTPUT_KEY_UNPROJECTED')
    expect(issues[0].hint).toContain('response')
  })

  it('引用非终端节点：NOT_TERMINAL 预警', () => {
    expect(issuesOf(draft('answer', ['nodes', 'a', 'outputs', 'answer']), LLM_TERMINAL)).toContain('NOT_TERMINAL')
  })

  it('引用子路径：SUB_PATH 预警，refKey 取顶层键供一键填充（类型仍按契约推导）', () => {
    const verdict = inspectOutputField(draft('total', ['nodes', 'llm_1', 'outputs', 'tokens', 'total']), LLM_TERMINAL, null)
    expect(verdict.issues.map(issue => issue.code)).toEqual(['KEY_MISMATCH', 'SUB_PATH'])
    expect(verdict.type).toBe('int')
    expect(verdict.refKey).toBe('tokens')
  })

  it('引用 input/state 等非节点输出：NOT_NODE_REF 预警', () => {
    const def = definition([node('llm_1')], [edge('llm_1', 'END')], { inputs: [field('q')] })
    expect(issuesOf(draft('q', ['input', 'q']), def)).toEqual(['NOT_NODE_REF'])
  })

  it('未选引用：NO_REF 预警 + 回落 str', () => {
    const verdict = inspectOutputField(draft('answer', null), LLM_TERMINAL, null)
    expect(verdict.type).toBe('str')
    expect(verdict.issues.map(issue => issue.code)).toEqual(['NO_REF'])
  })

  it('空名称是 warning 级（编辑中间态，不阻断保存），且不再重复报名称不匹配', () => {
    const verdict = inspectOutputField(draft('  ', ['nodes', 'llm_1', 'outputs', 'response']), LLM_TERMINAL, null)
    expect(verdict.issues.map(issue => issue.code)).toEqual(['EMPTY_KEY'])
    expect(verdict.issues[0].level).toBe('warning')
  })

  it('同名不同类型冲突：DUPLICATE_TYPE error', () => {
    const issues = inspectOutputField(draft('response', ['nodes', 'llm_1', 'outputs', 'response']), LLM_TERMINAL, null, new Set(['response'])).issues
    expect(issues.map(issue => issue.code)).toEqual(['DUPLICATE_TYPE'])
    expect(issues[0].level).toBe('error')
  })
})

describe('unionOutputs 并集重算', () => {
  it('对 END 边投影节点幂等：不动任何编辑，definition.outputs 原样', () => {
    const def = definition([node('llm_1')], [edge('llm_1', 'END')],
      { outputs: [field('response', 'str', { required: true, default: 'fallback', description: '答复' })] })
    const nodes = buildOutputNodes(def)
    expect(nodes[0].id).toBeNull()
    expect(nodes[0].fields).toEqual([])
    expect(unionOutputs(def, nodes, null)).toEqual(def.outputs)
  })

  it('多终端老工作流：投影节点 fields 恒空，已声明键走未归属区，重算与原 outputs 完全一致', () => {
    const def = definition([node('llm_1'), node('http_1', 'http')], [edge('llm_1', 'END'), edge('http_1', 'END')], {
      outputs: [
        field('model', 'str', { required: true, default: 'gpt', description: '模型' }),
        field('status_code', 'int', { required: false, default: 200, description: '状态码' }),
      ],
    })
    const nodes = buildOutputNodes(def)
    expect(nodes.map(item => item.source)).toEqual(['llm_1', 'http_1'])
    expect(nodes.every(item => item.fields.length === 0)).toBe(true)
    expect(unionOutputs(def, nodes, null)).toEqual(def.outputs)
    expect(unclaimedOutputs(def, nodes).map(item => item.field.key)).toEqual(['model', 'status_code'])
  })

  it('新字段 required=false、default=null，type 由引用推导', () => {
    const def = definition([node('http_1', 'http')], [edge('http_1', 'END')])
    const union = unionOutputs(def, [canvasNode('http_1', [draft('status_code', ['nodes', 'http_1', 'outputs', 'status_code'])])], null)
    expect(union).toEqual([{ key: 'status_code', type: 'int', required: false, default: null, description: '' }])
  })

  it('重算保留旧条目的 required 与 default（不降级发布门结论）', () => {
    const def = definition([node('llm_1')], [edge('llm_1', 'END')],
      { outputs: [field('response', 'str', { required: true, default: 'x', description: '旧说明' })] })
    const union = unionOutputs(def, [canvasNode('llm_1', [draft('response', ['nodes', 'llm_1', 'outputs', 'response'], '新说明')])], null)
    expect(union).toEqual([{ key: 'response', type: 'str', required: true, default: 'x', description: '新说明' }])
  })

  it('未归属旧键原样保留，不静默丢弃', () => {
    const orphan = field('legacy', 'json', { required: true, default: { a: 1 } })
    const def = definition([node('llm_1')], [edge('llm_1', 'END')],
      { outputs: [field('response'), orphan] })
    const union = unionOutputs(def, [canvasNode('llm_1', [draft('response', ['nodes', 'llm_1', 'outputs', 'response'])])], null)
    expect(union.map(entry => entry.key)).toEqual(['response', 'legacy'])
    expect(union[1]).toBe(orphan)
  })

  it('同名去重保留首次出现（说明取第一个节点）', () => {
    const def = definition([node('llm_1'), node('llm_2')], [edge('llm_1', 'END'), edge('llm_2', 'END')])
    const union = unionOutputs(def, [
      canvasNode('llm_1', [draft('response', ['nodes', 'llm_1', 'outputs', 'response'], '第一')]),
      canvasNode('llm_2', [draft('response', ['nodes', 'llm_2', 'outputs', 'response'], '第二')]),
    ], null)
    expect(union).toHaveLength(1)
    expect(union[0].description).toBe('第一')
  })

  it('空名称字段不写契约', () => {
    const def = definition([node('llm_1')], [edge('llm_1', 'END')])
    expect(unionOutputs(def, [canvasNode('llm_1', [draft('', ['nodes', 'llm_1', 'outputs', 'response'])])], null)).toEqual([])
  })
})

describe('conflictingKeys 同名类型冲突', () => {
  it('同名但推导类型不同 → 命中；同名同类型 → 不冲突', () => {
    const def = definition([node('llm_1'), node('http_1', 'http')], [edge('llm_1', 'END'), edge('http_1', 'END')])
    const mixed = [
      canvasNode('llm_1', [draft('v', ['nodes', 'llm_1', 'outputs', 'response'])]),
      canvasNode('http_1', [draft('v', ['nodes', 'http_1', 'outputs', 'status_code'])]),
    ]
    expect(conflictingKeys(mixed, def, null)).toEqual(new Set(['v']))
    const same = [
      canvasNode('llm_1', [draft('v', ['nodes', 'llm_1', 'outputs', 'response'])]),
      canvasNode('llm_1', [draft('v', ['nodes', 'llm_1', 'outputs', 'model'])]),
    ]
    expect(conflictingKeys(same, def, null)).toEqual(new Set())
  })
})

describe('unclaimedOutputs 未归属字段', () => {
  it('列出提供方终端：0 个 / 1 个 / 2 个命中都如实反映 V-23 判定', () => {
    const def = definition([node('llm_1'), node('llm_2')], [edge('llm_1', 'END'), edge('llm_2', 'END')],
      { outputs: [field('response'), field('ghost')] })
    const unclaimed = unclaimedOutputs(def, [])
    expect(unclaimed.map(item => item.field.key)).toEqual(['response', 'ghost'])
    expect(unclaimed[0].providers).toEqual(['llm_1', 'llm_2'])
    expect(unclaimed[1].providers).toEqual([])

    const single = definition([node('llm_1')], [edge('llm_1', 'END')], { outputs: [field('response')] })
    expect(unclaimedOutputs(single, [])[0].providers).toEqual(['llm_1'])
  })

  it('被任一输出节点认领的键不算未归属', () => {
    const def = definition([node('llm_1')], [edge('llm_1', 'END')], { outputs: [field('response')] })
    expect(unclaimedOutputs(def, [canvasNode('llm_1', [draft('response', ['nodes', 'llm_1', 'outputs', 'response'])])])).toEqual([])
  })
})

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

function conflictingKeys(...args: [Parameters<typeof conflictingKeysRaw>[0], Parameters<typeof conflictingKeysRaw>[1], Parameters<typeof conflictingKeysRaw>[2]]) { return conflictingKeysRaw(...args, descriptors) }
function inspectOutputField(field: Parameters<typeof inspectOutputFieldRaw>[0], def: Parameters<typeof inspectOutputFieldRaw>[1], catalog: Parameters<typeof inspectOutputFieldRaw>[2], conflicts?: ReadonlySet<string>) { return inspectOutputFieldRaw(field, def, catalog, conflicts, descriptors) }
function unclaimedOutputs(...args: [Parameters<typeof unclaimedOutputsRaw>[0], Parameters<typeof unclaimedOutputsRaw>[1]]) { return unclaimedOutputsRaw(...args, descriptors) }
function unionOutputs(...args: [Parameters<typeof unionOutputsRaw>[0], Parameters<typeof unionOutputsRaw>[1], Parameters<typeof unionOutputsRaw>[2]]) { return unionOutputsRaw(...args, descriptors) }

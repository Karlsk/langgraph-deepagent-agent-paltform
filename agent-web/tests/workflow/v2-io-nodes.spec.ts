/**
 * v2IoNodes 纯函数测试：layout 读写容错、多输出节点落库与兜底派生、id 守卫、
 * 四条连线红线、便签 CRUD。
 */
import { describe, expect, it } from 'vitest'

import {
  IO_INPUT_NODE_ID, addComment, addOutputNode, autoOutputNodeId, autoOutputKeyOf, bindOutputNode, buildIoNodes,
  buildOutputNodes, canBeEntryPoint, canLinkToOutput, edgesForCanvas, edgesFromCanvas, ioIdOf, isIoNodeId,
  isNoteNodeId, isOutputNodeId, moveOutputNode, noteIdOf, outputIdOf, outputNodeId, readComments, readIoLayout,
  readOutputNodes, removeComment, removeOutputNode, setOutputFields, storeOutputNode, updateComment, writeIoLayout,
} from '@/workflow/v2IoNodes'
import {
  createBlankWorkflow, type EdgeV2DTO, type FieldDefDTO, type NodeV2DTO, type OutputNodeDTO,
  type WorkflowDefinitionV2DTO,
} from '@/workflow/v2Model'

function node(key: string, type = 'llm'): NodeV2DTO {
  return { key, type, name: key, inputs: {}, config: {}, outputs: [], is_answer: false }
}
function edge(source: string, target: string, condition: EdgeV2DTO['condition'] = null): EdgeV2DTO {
  return { source, target, condition, label: null }
}
function outputField(key: string, type: FieldDefDTO['type'] = 'str'): FieldDefDTO {
  return { key, type, required: true, default: null, description: '' }
}
function definition(nodes: NodeV2DTO[], edges: EdgeV2DTO[], overrides: Partial<WorkflowDefinitionV2DTO> = {}): WorkflowDefinitionV2DTO {
  return { ...createBlankWorkflow('flow', 'task'), nodes, edges, ...overrides }
}

describe('v2IoNodes 布局读写', () => {
  it('readIoLayout 对缺失/畸形数据回落缺省位置', () => {
    expect(readIoLayout({})).toEqual({ x: -320, y: 0 })
    expect(readIoLayout({ pseudo: { input: { x: Number.NaN, y: 1 } } } as never)).toEqual({ x: -320, y: 0 })
    expect(readIoLayout({ pseudo: { input: { x: 5, y: -7 } } } as never)).toEqual({ x: 5, y: -7 })
  })

  it('writeIoLayout 位置不变时返回原对象，变化时写入 pseudo.input', () => {
    const base = { nodes: {} } as never
    expect(writeIoLayout(base, { x: -320, y: 0 })).toBe(base)
    const next = writeIoLayout(base, { x: 9, y: 9 })
    expect(next).not.toBe(base)
    expect(readIoLayout(next)).toEqual({ x: 9, y: 9 })
  })

  it('buildIoNodes 产出输入节点 + 每个终端一个输出节点', () => {
    const def = definition([node('a'), node('b')], [edge('a', 'b'), edge('b', 'END')],
      { inputs: [outputField('q')], outputs: [outputField('response')] })
    const nodes = buildIoNodes(def)
    expect(nodes.map(candidate => candidate.id)).toEqual([IO_INPUT_NODE_ID, autoOutputNodeId('b')])
    expect(nodes.every(candidate => candidate.type === 'pseudo')).toBe(true)
    expect(nodes[0].data.fields).toHaveLength(1)
    expect(nodes[0].data.output).toBeNull()
    expect(nodes[0].deletable).toBe(false)
    expect(nodes[1].deletable).toBe(false) // 派生节点尚未落库，删掉它没有意义
    expect(nodes[1].data.output).toMatchObject({ id: null, auto: true, source: 'b', sourceName: 'b' })
    expect(nodes[1].data.output?.fields).toEqual([
      { key: 'response', ref: ['nodes', 'b', 'outputs', 'response'], description: '' },
    ])
  })
})

describe('输出节点落库', () => {
  it('addOutputNode 生成悬空节点，move/bind/setFields/remove 往返', () => {
    let uiLayout: WorkflowDefinitionV2DTO['ui_layout'] = {}
    const added = addOutputNode(uiLayout, { x: 10, y: 20 })
    uiLayout = added.uiLayout
    expect(readOutputNodes(uiLayout)).toEqual([{ id: added.id, source: null, x: 10, y: 20, fields: [] }])
    uiLayout = moveOutputNode(uiLayout, added.id, { x: 30, y: 40 })
    uiLayout = bindOutputNode(uiLayout, added.id, 'llm_1')
    uiLayout = setOutputFields(uiLayout, added.id, [{ key: 'response', ref: ['nodes', 'llm_1', 'outputs', 'response'], description: '答案' }])
    expect(readOutputNodes(uiLayout)[0]).toEqual({
      id: added.id, source: 'llm_1', x: 30, y: 40,
      fields: [{ key: 'response', ref: ['nodes', 'llm_1', 'outputs', 'response'], description: '答案' }],
    })
    uiLayout = bindOutputNode(uiLayout, added.id, null)
    expect(readOutputNodes(uiLayout)[0].source).toBeNull()
    expect(readOutputNodes(removeOutputNode(uiLayout, added.id))).toEqual([])
  })

  it('moveOutputNode 忽略非有限坐标，位置不变时返回原对象', () => {
    const { uiLayout, id } = addOutputNode({}, { x: 1, y: 2 })
    expect(moveOutputNode(uiLayout, id, { x: Number.NaN, y: 0 })).toBe(uiLayout)
    expect(moveOutputNode(uiLayout, id, { x: 1, y: 2 })).toBe(uiLayout)
  })

  it('storeOutputNode 把派生节点物化为落库条目', () => {
    const stored = storeOutputNode({}, { source: 'llm_1', x: 5, y: 6, fields: [{ key: 'response', ref: null, description: '' }] })
    expect(readOutputNodes(stored.uiLayout)).toEqual([
      { id: stored.id, source: 'llm_1', x: 5, y: 6, fields: [{ key: 'response', ref: null, description: '' }] },
    ])
    expect(outputNodeId(stored.id)).toBe(`__io_output__:${stored.id}`)
  })

  it('readOutputNodes 容错畸形数据', () => {
    const raw = [null, 42, { id: '' }, { id: 'ok', x: 'bad', source: '', fields: [null, { key: '' }, { key: 'k', ref: ['a', 1], description: 7 }] }]
    expect(readOutputNodes({ outputs: raw } as never)).toEqual([
      { id: 'ok', source: null, x: 720, y: 0, fields: [{ key: 'k', ref: ['a'], description: '' }] },
    ] satisfies OutputNodeDTO[])
    expect(readOutputNodes({})).toEqual([])
  })
})

describe('buildOutputNodes 兜底派生', () => {
  it('已认领的终端不再派生，未认领终端按唯一投影补字段', () => {
    const { uiLayout, id } = addOutputNode({}, { x: 0, y: 0 })
    const claimed = bindOutputNode(uiLayout, id, 'a')
    const def = definition([node('a'), node('b')], [], { outputs: [outputField('response')], ui_layout: claimed })
    const outputs = buildOutputNodes(def)
    expect(outputs.map(candidate => candidate.canvasId)).toEqual([outputNodeId(id), autoOutputNodeId('b')])
    expect(outputs[0]).toMatchObject({ id, source: 'a', fields: [] })
    // response 同时命中 a 与 b 两个终端 → V-23 不唯一，任何一侧都不认领。
    expect(outputs[1].fields).toEqual([])
  })

  it('唯一命中的键派生到对应终端，多命中/零命中都不派生', () => {
    const def = definition([node('a', 'http'), node('b')], [],
      { outputs: [outputField('status_code', 'int'), outputField('response'), outputField('orphan')] })
    const outputs = buildOutputNodes(def)
    expect(outputs.map(candidate => candidate.source)).toEqual(['a', 'b'])
    expect(outputs[0].fields).toEqual([{ key: 'status_code', ref: ['nodes', 'a', 'outputs', 'status_code'], description: '' }])
    expect(outputs[1].fields).toEqual([])
  })

  it('派生位置落在终端右侧，终端无坐标时按序堆叠', () => {
    const anchored = definition([node('a')], [],
      { outputs: [outputField('response')], ui_layout: { nodes: { a: { x: 100, y: 50 } } } })
    expect(buildOutputNodes(anchored)[0].position).toEqual({ x: 360, y: 50 })
    const stacked = definition([node('a'), node('b', 'http')], [], { outputs: [] })
    expect(buildOutputNodes(stacked).map(candidate => candidate.position)).toEqual([{ x: 720, y: 0 }, { x: 720, y: 140 }])
  })

  it('loop body 成员不是终端，不派生输出节点', () => {
    const loop = { ...node('loop_a', 'loop'), config: { body: ['body_a'] } }
    const def = definition([loop, node('body_a')], [edge('loop_a', 'END')], { outputs: [outputField('collected', 'list')] })
    const outputs = buildOutputNodes(def)
    expect(outputs.map(candidate => candidate.source)).toEqual(['loop_a'])
    expect(outputs[0].fields).toEqual([{ key: 'collected', ref: ['nodes', 'loop_a', 'outputs', 'collected'], description: '' }])
  })
})

describe('v2IoNodes id 守卫与边映射', () => {
  it('isIoNodeId / ioIdOf / 输出 id 解析 / note id 守卫', () => {
    expect(isIoNodeId(IO_INPUT_NODE_ID)).toBe(true)
    expect(isIoNodeId(outputNodeId('out-1'))).toBe(true)
    expect(isIoNodeId(autoOutputNodeId('llm_1'))).toBe(true)
    expect(isIoNodeId('llm_1')).toBe(false)
    expect(ioIdOf(IO_INPUT_NODE_ID)).toBe('input')
    expect(ioIdOf(outputNodeId('out-1'))).toBe('output')
    expect(ioIdOf('llm_1')).toBeNull()
    expect(isOutputNodeId(IO_INPUT_NODE_ID)).toBe(false)
    expect(outputIdOf(outputNodeId('out-1'))).toBe('out-1')
    expect(outputIdOf(autoOutputNodeId('llm_1'))).toBeNull()
    expect(autoOutputKeyOf(autoOutputNodeId('llm_1'))).toBe('llm_1')
    expect(autoOutputKeyOf(outputNodeId('out-1'))).toBeNull()
    expect(isNoteNodeId('__note_x')).toBe(true)
    expect(noteIdOf('__note_x')).toBe('x')
    expect(noteIdOf('llm_1')).toBeNull()
  })

  it('edgesForCanvas 把 END 边指向绑定该终端的输出节点，未绑定时指向派生节点', () => {
    const { uiLayout, id } = addOutputNode({}, { x: 0, y: 0 })
    const outputs = buildOutputNodes(definition([node('a'), node('b')], [edge('a', 'END'), edge('b', 'END')],
      { ui_layout: bindOutputNode(uiLayout, id, 'a') }))
    const canvas = edgesForCanvas([edge('a', 'END'), edge('b', 'END'), edge('a', 'b')], outputs)
    expect(canvas.map(candidate => candidate.target)).toEqual([outputNodeId(id), autoOutputNodeId('b'), 'b'])
  })

  it('edgesFromCanvas 还原 END 并丢弃输入/便签/输出节点出边', () => {
    const restored = edgesFromCanvas([
      edge('a', 'b'), edge('b', outputNodeId('out-1')), edge('a', autoOutputNodeId('b')),
      edge(IO_INPUT_NODE_ID, 'a'), edge(outputNodeId('out-1'), 'a'), edge('__note_n1', 'a'), edge('a', '__note_n1'),
    ])
    expect(restored).toEqual([edge('a', 'b'), edge('b', 'END'), edge('a', 'END')])
  })
})

describe('canBeEntryPoint 输入连线红线', () => {
  it('loop body 成员拒绝（LOOP_BODY_INVALID）', () => {
    const loop = { ...node('loop_a', 'loop'), config: { body: ['body_a'] } }
    const def = definition([loop, node('body_a', 'python')], [])
    expect(canBeEntryPoint(def, 'body_a')).toEqual({ ok: false, code: 'LOOP_BODY_INVALID', hint: expect.any(String) })
    expect(canBeEntryPoint(def, 'loop_a').ok).toBe(true)
  })

  it('未声明节点拒绝', () => {
    expect(canBeEntryPoint(definition([node('a')], []), 'missing').ok).toBe(false)
  })
})

describe('canLinkToOutput 输出连线四条红线', () => {
  it('已存在 END 边时拒绝（EDGE_DUPLICATE）', () => {
    const verdict = canLinkToOutput(definition([node('a')], [edge('a', 'END')]), 'a')
    expect(verdict).toEqual({ ok: false, code: 'EDGE_DUPLICATE', hint: expect.any(String) })
  })

  it('已有条件出边时拒绝（GRAPH_TOPOLOGY_INVALID）', () => {
    const condition = { op: 'eq' as const, left: 1, right: 2 }
    const verdict = canLinkToOutput(definition([node('a')], [edge('a', 'b', condition), edge('b', 'END')]), 'a')
    expect(verdict).toEqual({ ok: false, code: 'GRAPH_TOPOLOGY_INVALID', hint: expect.stringContaining('条件') })
  })

  it('loop 已有出边时拒绝（LOOP_BODY_FANOUT），无出边时允许', () => {
    const loop = { ...node('loop_a', 'loop'), config: { body: ['body_a'] } }
    const withExit = definition([loop, node('body_a', 'python'), node('after')], [edge('loop_a', 'after')])
    expect(canLinkToOutput(withExit, 'loop_a')).toEqual({ ok: false, code: 'LOOP_BODY_FANOUT', hint: expect.any(String) })
    const withoutExit = definition([loop, node('body_a', 'python')], [])
    expect(canLinkToOutput(withoutExit, 'loop_a').ok).toBe(true)
  })

  it('非 loop 环内节点拒绝（CYCLE_UNCONDITIONAL_EXIT），环外节点允许', () => {
    const condition = { op: 'eq' as const, left: 1, right: 2 }
    // a 的出边是无条件边且不在条件混用之列，但 a 处于环内 → CYCLE_UNCONDITIONAL_EXIT。
    const cyclic = definition([node('a'), node('b')], [edge('a', 'b'), edge('b', 'a', condition)])
    expect(canLinkToOutput(cyclic, 'a')).toEqual({ ok: false, code: 'CYCLE_UNCONDITIONAL_EXIT', hint: expect.any(String) })
    const acyclic = definition([node('a'), node('b')], [edge('a', 'b')])
    expect(canLinkToOutput(acyclic, 'a').ok).toBe(true)
  })

  it('loop body 成员连输出被拒绝（LOOP_BODY_INVALID，边不能跨边界）', () => {
    const loop = { ...node('loop_a', 'loop'), config: { body: ['x', 'y'] } }
    const def = definition([loop, node('x'), node('y')], [edge('x', 'y'), edge('y', 'x')])
    expect(canLinkToOutput(def, 'x')).toEqual({ ok: false, code: 'LOOP_BODY_INVALID', hint: expect.any(String) })
  })
})

describe('画布便签', () => {
  it('addComment / updateComment / removeComment 往返', () => {
    let uiLayout: WorkflowDefinitionV2DTO['ui_layout'] = {}
    const added = addComment(uiLayout, { x: 10, y: 20 })
    uiLayout = added.uiLayout
    expect(readComments(uiLayout)).toHaveLength(1)
    expect(readComments(uiLayout)[0]).toMatchObject({ x: 10, y: 20, width: 200, height: 120, text: '' })
    uiLayout = updateComment(uiLayout, added.id, { text: '备注', x: 30 })
    expect(readComments(uiLayout)[0]).toMatchObject({ text: '备注', x: 30, y: 20 })
    uiLayout = removeComment(uiLayout, added.id)
    expect(readComments(uiLayout)).toHaveLength(0)
  })

  it('readComments 容错畸形数据', () => {
    expect(readComments({ comments: [null, 42, { id: '' }, { id: 'ok', x: 'bad', text: 7 }] } as never)).toEqual([
      { id: 'ok', x: 0, y: 0, width: 200, height: 120, text: '' },
    ])
  })
})

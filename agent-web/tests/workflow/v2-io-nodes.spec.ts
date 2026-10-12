/**
 * v2IoNodes 纯函数测试：layout 读写容错、id 守卫、四条连线红线、便签 CRUD。
 */
import { describe, expect, it } from 'vitest'

import {
  IO_NODE_IDS, addComment, buildIoNodes, canBeEntryPoint, canLinkToOutput, edgesForCanvas, edgesFromCanvas,
  isIoNodeId, isNoteNodeId, noteIdOf, readComments, readIoLayout, removeComment, updateComment, writeIoLayout,
} from '@/workflow/v2IoNodes'
import { createBlankWorkflow, type EdgeV2DTO, type NodeV2DTO, type WorkflowDefinitionV2DTO } from '@/workflow/v2Model'

function node(key: string, type = 'llm'): NodeV2DTO {
  return { key, type, name: key, inputs: {}, config: {}, outputs: [], is_answer: false }
}
function edge(source: string, target: string, condition: EdgeV2DTO['condition'] = null): EdgeV2DTO {
  return { source, target, condition, label: null }
}
function definition(nodes: NodeV2DTO[], edges: EdgeV2DTO[], overrides: Partial<WorkflowDefinitionV2DTO> = {}): WorkflowDefinitionV2DTO {
  return { ...createBlankWorkflow('flow', 'task'), nodes, edges, ...overrides }
}

describe('v2IoNodes 布局读写', () => {
  it('readIoLayout 对缺失/畸形数据回落缺省位置', () => {
    expect(readIoLayout({}, 'input')).toEqual({ x: -320, y: 0 })
    expect(readIoLayout({}, 'output')).toEqual({ x: 720, y: 0 })
    expect(readIoLayout({ pseudo: { input: { x: Number.NaN, y: 1 } } } as never, 'input')).toEqual({ x: -320, y: 0 })
    expect(readIoLayout({ pseudo: { input: { x: 5, y: -7 } } } as never, 'input')).toEqual({ x: 5, y: -7 })
  })

  it('writeIoLayout 位置不变时返回原对象，变化时写入 pseudo', () => {
    const base = { nodes: {} } as never
    expect(writeIoLayout(base, 'input', { x: -320, y: 0 })).toBe(base)
    const next = writeIoLayout(base, 'output', { x: 9, y: 9 })
    expect(next).not.toBe(base)
    expect(readIoLayout(next, 'output')).toEqual({ x: 9, y: 9 })
  })

  it('buildIoNodes 产出两个不可删除的伪节点，schema 指向流级字段', () => {
    const def = definition([], [], { inputs: [{ key: 'q', type: 'str', required: true, default: null, description: '' }] })
    const nodes = buildIoNodes(def)
    expect(nodes.map(n => n.id)).toEqual([IO_NODE_IDS.input, IO_NODE_IDS.output])
    expect(nodes.every(n => n.type === 'pseudo' && n.deletable === false)).toBe(true)
    expect(nodes[0].data.fields).toHaveLength(1)
    expect(nodes[1].data.invalid).toBe(true) // task 无 outputs
  })
})

describe('v2IoNodes id 守卫与边映射', () => {
  it('isIoNodeId / ioIdOf / note id 守卫', () => {
    expect(isIoNodeId(IO_NODE_IDS.input)).toBe(true)
    expect(isIoNodeId('llm_1')).toBe(false)
    expect(isNoteNodeId('__note_x')).toBe(true)
    expect(noteIdOf('__note_x')).toBe('x')
    expect(noteIdOf('llm_1')).toBeNull()
  })

  it('edgesForCanvas 把 END 边显示为输出伪节点，edgesFromCanvas 反向还原并丢弃伪节点边', () => {
    const canvas = edgesForCanvas([edge('a', 'b'), edge('b', 'END')])
    expect(canvas[1].target).toBe(IO_NODE_IDS.output)
    const restored = edgesFromCanvas([...canvas, edge(IO_NODE_IDS.input, 'a'), edge('a', IO_NODE_IDS.output)])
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

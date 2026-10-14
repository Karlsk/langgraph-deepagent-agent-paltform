import { describe, expect, it } from 'vitest'
import { IO_INPUT_NODE_ID, addComment, buildIoNodes, canBeEntryPoint, edgesFromCanvas, ioIdOf, isIoNodeId, isNoteNodeId, noteIdOf, readComments, readIoLayout, removeComment, updateComment, writeIoLayout } from '@/workflow/v2IoNodes'
import { createBlankWorkflow, type NodeV2DTO, type WorkflowDefinitionV2DTO, type EdgeV2DTO } from '@/workflow/v2Model'
function node(key: string, type = 'llm'): NodeV2DTO { return { key, type, name: key, inputs: {}, config: {}, outputs: [], is_answer: false } }
function edge(source: string, target: string): EdgeV2DTO { return { source, target, condition: null, label: null } }
function definition(nodes: NodeV2DTO[], edges: EdgeV2DTO[], extra: Partial<WorkflowDefinitionV2DTO> = {}): WorkflowDefinitionV2DTO { return { ...createBlankWorkflow('test', 'task'), nodes, edges, ...extra } }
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

it('输入与便签仍是布局；END和正式output不重写', () => {
  const d = definition([node('out', 'output')], [edge('out', 'END')])
  expect(buildIoNodes(d).map(n => n.id)).toEqual([IO_INPUT_NODE_ID])
  expect(isIoNodeId('out')).toBe(false)
  expect(ioIdOf('out')).toBeNull()
  expect(isNoteNodeId('__note_x')).toBe(true)
  expect(noteIdOf('__note_x')).toBe('x')
  expect(edgesFromCanvas([...d.edges, edge(IO_INPUT_NODE_ID, 'out'), edge('__note_x', 'out')])).toEqual(d.edges)
})

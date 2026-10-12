/**
 * 画布伪节点（用户输入 / 输出）与便签的纯函数层。
 *
 * 伪节点只存在于 definition.inputs/outputs 与 ui_layout.pseudo，绝不进入
 * definition.nodes（后端 Node extra="forbid"，未注册类型能保存但编译失败）。
 * 画布上 END 边显示为指向输出伪节点；提交前必须映射回字面量 "END"。
 */
import type { CanvasCommentDTO, EdgeV2DTO, FieldDefDTO, IoPositionDTO, WorkflowDefinitionV2DTO } from './v2Model'

export const IO_NODE_IDS = { input: '__io_input__', output: '__io_output__' } as const
export type IoSlot = 'input' | 'output'
export const NOTE_MIN_WIDTH = 120
export const NOTE_MIN_HEIGHT = 64

const DEFAULT_IO_POSITIONS: Record<IoSlot, IoPositionDTO> = { input: { x: -320, y: 0 }, output: { x: 720, y: 0 } }

export function isIoNodeId(id: string): boolean {
  return id === IO_NODE_IDS.input || id === IO_NODE_IDS.output
}

export function ioIdOf(id: string): IoSlot | null {
  if (id === IO_NODE_IDS.input) return 'input'
  if (id === IO_NODE_IDS.output) return 'output'
  return null
}

export interface PseudoIoNodeData {
  io: IoSlot
  fields: FieldDefDTO[]
  kind: WorkflowDefinitionV2DTO['kind']
  invalid: boolean
}

export interface PseudoIoNode {
  id: string
  type: 'pseudo'
  position: IoPositionDTO
  deletable: false
  selectable: true
  data: PseudoIoNodeData
}

export function readIoLayout(uiLayout: WorkflowDefinitionV2DTO['ui_layout'], slot: IoSlot): IoPositionDTO {
  const stored = uiLayout?.pseudo?.[slot]
  if (stored && Number.isFinite(stored.x) && Number.isFinite(stored.y)) return { x: stored.x, y: stored.y }
  return { ...DEFAULT_IO_POSITIONS[slot] }
}

export function writeIoLayout(
  uiLayout: WorkflowDefinitionV2DTO['ui_layout'],
  slot: IoSlot,
  position: IoPositionDTO,
): WorkflowDefinitionV2DTO['ui_layout'] {
  if (!Number.isFinite(position.x) || !Number.isFinite(position.y)) return uiLayout
  const current = readIoLayout(uiLayout, slot)
  if (current.x === position.x && current.y === position.y) return uiLayout
  return { ...uiLayout, pseudo: { ...uiLayout?.pseudo, [slot]: { x: position.x, y: position.y } } }
}

export function buildIoNodes(definition: WorkflowDefinitionV2DTO): PseudoIoNode[] {
  return [
    {
      id: IO_NODE_IDS.input,
      type: 'pseudo',
      position: readIoLayout(definition.ui_layout, 'input'),
      deletable: false,
      selectable: true,
      data: { io: 'input', fields: definition.inputs, kind: definition.kind, invalid: definition.kind === 'chat' && definition.inputs.length > 0 },
    },
    {
      id: IO_NODE_IDS.output,
      type: 'pseudo',
      position: readIoLayout(definition.ui_layout, 'output'),
      deletable: false,
      selectable: true,
      data: { io: 'output', fields: definition.outputs, kind: definition.kind, invalid: definition.kind === 'task' && definition.outputs.length === 0 },
    },
  ]
}

export function loopBodyMembers(definition: WorkflowDefinitionV2DTO): Set<string> {
  const members = new Set<string>()
  for (const node of definition.nodes) {
    if (node.type !== 'loop' || !Array.isArray(node.config.body)) continue
    for (const key of node.config.body) if (typeof key === 'string') members.add(key)
  }
  return members
}

export type LinkVerdict = { ok: true } | { ok: false; code: string; hint: string }

/** 输入 → X：X 必须是已声明节点且不能是 loop body 成员（后端 LOOP_BODY_INVALID）。 */
export function canBeEntryPoint(definition: WorkflowDefinitionV2DTO, key: string): LinkVerdict {
  if (!definition.nodes.some((node) => node.key === key)) return { ok: false, code: 'REF_NOT_FOUND', hint: '目标节点不存在。' }
  if (loopBodyMembers(definition).has(key)) return { ok: false, code: 'LOOP_BODY_INVALID', hint: '入口不能绕过 loop 直接进入 body 成员，请连接 loop 容器。' }
  return { ok: true }
}

function isOnCycle(edges: EdgeV2DTO[], start: string, exclude: Set<string>): boolean {
  if (exclude.has(start)) return false
  const successors = new Map<string, string[]>()
  for (const edge of edges) {
    if (exclude.has(edge.source) || exclude.has(edge.target)) continue
    successors.set(edge.source, [...(successors.get(edge.source) ?? []), edge.target])
  }
  const seen = new Set<string>()
  const stack = [...(successors.get(start) ?? [])]
  while (stack.length) {
    const current = stack.pop()!
    if (current === start) return true
    if (seen.has(current)) continue
    seen.add(current)
    stack.push(...(successors.get(current) ?? []))
  }
  return false
}

/**
 * X → 输出（即生成 {source: X, target: "END"} 普通边）前的四条后端红线自检。
 * 前端拒绝时给出中文提示，避免保存/预检 422。
 */
export function canLinkToOutput(definition: WorkflowDefinitionV2DTO, sourceKey: string): LinkVerdict {
  const node = definition.nodes.find((candidate) => candidate.key === sourceKey)
  if (!node) return { ok: false, code: 'REF_NOT_FOUND', hint: '来源节点不存在。' }
  if (definition.edges.some((edge) => edge.source === sourceKey && edge.target === 'END')) {
    return { ok: false, code: 'EDGE_DUPLICATE', hint: '该节点已连接到输出。' }
  }
  if (definition.edges.some((edge) => edge.source === sourceKey && edge.condition !== null)) {
    return { ok: false, code: 'GRAPH_TOPOLOGY_INVALID', hint: '该节点已有条件出边，不能混用普通边；请在边列表里把某条条件边的目标改为 END。' }
  }
  if (node.type === 'loop' && definition.edges.some((edge) => edge.source === sourceKey)) {
    return { ok: false, code: 'LOOP_BODY_FANOUT', hint: 'loop 的出口必须是单条无条件边，已有出边时不能再连接输出。' }
  }
  if (loopBodyMembers(definition).has(sourceKey)) {
    return { ok: false, code: 'LOOP_BODY_INVALID', hint: 'loop body 成员的边不能跨边界，请改连 loop 容器。' }
  }
  if (isOnCycle(definition.edges, sourceKey, loopBodyMembers(definition))) {
    return { ok: false, code: 'CYCLE_UNCONDITIONAL_EXIT', hint: '环内节点的出边必须是条件边，不能直接连接输出。' }
  }
  return { ok: true }
}

function sanitizeComment(raw: unknown): CanvasCommentDTO | null {
  if (!raw || typeof raw !== 'object') return null
  const candidate = raw as Partial<CanvasCommentDTO>
  if (typeof candidate.id !== 'string' || !candidate.id) return null
  const number = (value: unknown, fallback: number): number => (typeof value === 'number' && Number.isFinite(value) ? value : fallback)
  return {
    id: candidate.id,
    x: number(candidate.x, 0),
    y: number(candidate.y, 0),
    width: Math.max(NOTE_MIN_WIDTH, number(candidate.width, 200)),
    height: Math.max(NOTE_MIN_HEIGHT, number(candidate.height, 120)),
    text: typeof candidate.text === 'string' ? candidate.text : '',
  }
}

export function readComments(uiLayout: WorkflowDefinitionV2DTO['ui_layout']): CanvasCommentDTO[] {
  const raw = uiLayout?.comments
  if (!Array.isArray(raw)) return []
  return raw.map(sanitizeComment).filter((comment): comment is CanvasCommentDTO => comment !== null)
}

function withComments(uiLayout: WorkflowDefinitionV2DTO['ui_layout'], comments: CanvasCommentDTO[]): WorkflowDefinitionV2DTO['ui_layout'] {
  return { ...uiLayout, comments }
}

export function nextCommentId(): string {
  return `note-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`
}

export function addComment(uiLayout: WorkflowDefinitionV2DTO['ui_layout'], position: IoPositionDTO, text = ''): { uiLayout: WorkflowDefinitionV2DTO['ui_layout']; id: string } {
  const id = nextCommentId()
  const comment: CanvasCommentDTO = { id, x: position.x, y: position.y, width: 200, height: 120, text }
  return { uiLayout: withComments(uiLayout, [...readComments(uiLayout), comment]), id }
}

export function updateComment(uiLayout: WorkflowDefinitionV2DTO['ui_layout'], id: string, patch: Partial<Pick<CanvasCommentDTO, 'x' | 'y' | 'width' | 'height' | 'text'>>): WorkflowDefinitionV2DTO['ui_layout'] {
  const comments = readComments(uiLayout).map(comment => comment.id === id ? { ...comment, ...patch } : comment)
  return withComments(uiLayout, comments)
}

export function removeComment(uiLayout: WorkflowDefinitionV2DTO['ui_layout'], id: string): WorkflowDefinitionV2DTO['ui_layout'] {
  return withComments(uiLayout, readComments(uiLayout).filter(comment => comment.id !== id))
}

export function noteNodeId(comment: CanvasCommentDTO): string {
  return `__note_${comment.id}`
}

export function noteIdOf(nodeId: string): string | null {
  const match = nodeId.match(/^__note_(.+)$/)
  return match ? match[1] : null
}

export function isNoteNodeId(nodeId: string): boolean {
  return nodeId.startsWith('__note_')
}

export function buildNoteNodes(uiLayout: WorkflowDefinitionV2DTO['ui_layout']): Array<{ id: string; type: 'note'; position: IoPositionDTO; deletable: false; selectable: true; data: { comment: CanvasCommentDTO } }> {
  return readComments(uiLayout).map(comment => ({
    id: noteNodeId(comment),
    type: 'note' as const,
    position: { x: comment.x, y: comment.y },
    deletable: false,
    selectable: true,
    data: { comment },
  }))
}

export function realCanvasNodes<T extends { id: string }>(nodes: T[]): T[] {
  return nodes.filter(node => node.id !== 'END' && !isIoNodeId(node.id) && !isNoteNodeId(node.id))
}

export function edgesForCanvas<T extends { target: string }>(edges: T[]): T[] {
  return edges.map(edge => edge.target === 'END' ? { ...edge, target: IO_NODE_IDS.output } : edge)
}

export function edgesFromCanvas<T extends { source: string; target: string }>(edges: T[]): T[] {
  return edges
    .filter(edge => edge.source !== IO_NODE_IDS.input && edge.target !== IO_NODE_IDS.input
      && edge.source !== IO_NODE_IDS.output && !isNoteNodeId(edge.source) && !isNoteNodeId(edge.target))
    .map(edge => edge.target === IO_NODE_IDS.output ? { ...edge, target: 'END' } : edge)
}

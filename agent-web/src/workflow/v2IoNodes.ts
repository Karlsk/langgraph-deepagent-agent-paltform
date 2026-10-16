/** Input and notes are display-only. Task results are ordinary DSL nodes. */
import type { CanvasCommentDTO, FieldDefDTO, IoPositionDTO, WorkflowDefinitionV2DTO } from './v2Model'
import { loopBodyMembers } from './v2Catalog'
export { loopBodyMembers } from './v2Catalog'
export const IO_INPUT_NODE_ID = '__io_input__'
export const IO_ENTRY_EDGE_ID = 'v2-io-entry-edge'
export type IoSlot = 'input' | 'output'
export const NOTE_MIN_WIDTH = 120
export const NOTE_MIN_HEIGHT = 64
export function isIoNodeId(id: string): boolean { return id === IO_INPUT_NODE_ID }
export function ioIdOf(id: string): IoSlot | null { return id === IO_INPUT_NODE_ID ? 'input' : null }
export interface PseudoIoNodeData { io: 'input'; kind: 'chat' | 'task'; fields: FieldDefDTO[]; invalid: boolean }
export function readIoLayout(layout: WorkflowDefinitionV2DTO['ui_layout']): IoPositionDTO {
  const p = layout?.pseudo?.input
  return p && Number.isFinite(p.x) && Number.isFinite(p.y) ? { x: p.x, y: p.y } : { x: -320, y: 0 }
}
export function writeIoLayout(layout: WorkflowDefinitionV2DTO['ui_layout'], p: IoPositionDTO): WorkflowDefinitionV2DTO['ui_layout'] {
  if (!Number.isFinite(p.x) || !Number.isFinite(p.y)) return layout
  const before = readIoLayout(layout)
  if (p.x === before.x && p.y === before.y) return layout
  return { ...layout, pseudo: { ...layout?.pseudo, input: { ...layout.pseudo?.input, ...p } } }
}
export function buildIoNodes(d: WorkflowDefinitionV2DTO) {
  return [{ id: IO_INPUT_NODE_ID, type: 'pseudo' as const, position: readIoLayout(d.ui_layout), deletable: false, selectable: true as const,
    data: { io: 'input' as const, kind: d.kind, fields: d.inputs, invalid: d.kind === 'chat' && d.inputs.length > 0 } }]
}
export type LinkVerdict = { ok: true } | { ok: false; code: string; hint: string }
export function canBeEntryPoint(definition: WorkflowDefinitionV2DTO, key: string): LinkVerdict {
  if (!definition.nodes.some((node) => node.key === key)) return { ok: false, code: 'REF_NOT_FOUND', hint: '目标节点不存在。' }
  if (loopBodyMembers(definition).has(key)) return { ok: false, code: 'LOOP_BODY_INVALID', hint: '入口不能绕过 loop 直接进入 body 成员，请连接 loop 容器。' }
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
  const comments = (Array.isArray(uiLayout.comments) ? uiLayout.comments : []).map(comment => comment && comment.id === id ? { ...comment, ...patch } : comment)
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
export function edgesFromCanvas<T extends { source: string; target: string }>(edges: T[]): T[] {
  return edges.filter(edge => !isIoNodeId(edge.source) && !isIoNodeId(edge.target) && !isNoteNodeId(edge.source) && !isNoteNodeId(edge.target))
}

/**
 * 画布伪节点（用户输入 / 输出）与便签的纯函数层。
 *
 * 伪节点只存在于 definition.inputs/outputs 与 ui_layout，绝不进入
 * definition.nodes（后端 Node extra="forbid"，未注册类型能保存但编译失败）。
 * 画布上 END 边显示为指向输出伪节点；提交前必须映射回字面量 "END"。
 *
 * 输出节点可以有多个（每个终端一个），落库在 ui_layout.outputs；
 * 已有 END 边但没有对应条目的终端会派生一个只读兜底节点（canvasId 前缀 auto:，不落库）。
 */
import type {
  CanvasCommentDTO, EdgeV2DTO, FieldDefDTO, IoPositionDTO, OutputFieldDraftDTO, OutputNodeDTO,
  WorkflowDefinitionV2DTO,
} from './v2Model'
import { effectiveOutputs, loopBodyMembers, terminalNodes } from './v2Catalog'

export const IO_INPUT_NODE_ID = '__io_input__'
const OUTPUT_NODE_PREFIX = '__io_output__:'
const OUTPUT_AUTO_PREFIX = `${OUTPUT_NODE_PREFIX}auto:`
export type IoSlot = 'input' | 'output'
export const NOTE_MIN_WIDTH = 120
export const NOTE_MIN_HEIGHT = 64

const DEFAULT_INPUT_POSITION: IoPositionDTO = { x: -320, y: 0 }
const DEFAULT_OUTPUT_POSITION: IoPositionDTO = { x: 720, y: 0 }
/** 兜底派生节点落在终端右侧，避免与终端节点重叠。 */
const OUTPUT_OFFSET: IoPositionDTO = { x: 260, y: 0 }
const OUTPUT_STACK_GAP = 140

export function outputNodeId(id: string): string {
  return `${OUTPUT_NODE_PREFIX}${id}`
}

export function autoOutputNodeId(nodeKey: string): string {
  return `${OUTPUT_AUTO_PREFIX}${nodeKey}`
}

export function isOutputNodeId(canvasId: string): boolean {
  return canvasId.startsWith(OUTPUT_NODE_PREFIX)
}

/** 画布 id → ui_layout.outputs 里的 id；兜底派生节点没有落库 id，返回 null。 */
export function outputIdOf(canvasId: string): string | null {
  if (!isOutputNodeId(canvasId) || canvasId.startsWith(OUTPUT_AUTO_PREFIX)) return null
  return canvasId.slice(OUTPUT_NODE_PREFIX.length)
}

/** 画布 id → 兜底派生节点绑定的终端 key；非派生节点返回 null。 */
export function autoOutputKeyOf(canvasId: string): string | null {
  return canvasId.startsWith(OUTPUT_AUTO_PREFIX) ? canvasId.slice(OUTPUT_AUTO_PREFIX.length) : null
}

export function isIoNodeId(id: string): boolean {
  return id === IO_INPUT_NODE_ID || isOutputNodeId(id)
}

export function ioIdOf(id: string): IoSlot | null {
  if (id === IO_INPUT_NODE_ID) return 'input'
  return isOutputNodeId(id) ? 'output' : null
}

function sanitizeFields(raw: unknown): OutputFieldDraftDTO[] {
  if (!Array.isArray(raw)) return []
  return raw.flatMap((item): OutputFieldDraftDTO[] => {
    if (!item || typeof item !== 'object') return []
    const candidate = item as Partial<OutputFieldDraftDTO>
    if (typeof candidate.key !== 'string' || !candidate.key) return []
    const ref = Array.isArray(candidate.ref) ? candidate.ref.filter((segment): segment is string => typeof segment === 'string') : null
    return [{ key: candidate.key, ref, description: typeof candidate.description === 'string' ? candidate.description : '' }]
  })
}

function sanitizeOutputNode(raw: unknown): OutputNodeDTO | null {
  if (!raw || typeof raw !== 'object') return null
  const candidate = raw as Partial<OutputNodeDTO>
  if (typeof candidate.id !== 'string' || !candidate.id) return null
  const number = (value: unknown, fallback: number): number => (typeof value === 'number' && Number.isFinite(value) ? value : fallback)
  return {
    id: candidate.id,
    source: typeof candidate.source === 'string' && candidate.source ? candidate.source : null,
    x: number(candidate.x, DEFAULT_OUTPUT_POSITION.x),
    y: number(candidate.y, DEFAULT_OUTPUT_POSITION.y),
    fields: sanitizeFields(candidate.fields),
  }
}

export function readOutputNodes(uiLayout: WorkflowDefinitionV2DTO['ui_layout']): OutputNodeDTO[] {
  const raw = uiLayout?.outputs
  if (!Array.isArray(raw)) return []
  return raw.map(sanitizeOutputNode).filter((node): node is OutputNodeDTO => node !== null)
}

function withOutputNodes(
  uiLayout: WorkflowDefinitionV2DTO['ui_layout'],
  outputs: OutputNodeDTO[],
): WorkflowDefinitionV2DTO['ui_layout'] {
  return { ...uiLayout, outputs }
}

export function nextOutputNodeId(): string {
  return `out-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`
}

export function addOutputNode(
  uiLayout: WorkflowDefinitionV2DTO['ui_layout'],
  position: IoPositionDTO,
): { uiLayout: WorkflowDefinitionV2DTO['ui_layout']; id: string } {
  const id = nextOutputNodeId()
  const node: OutputNodeDTO = { id, source: null, x: position.x, y: position.y, fields: [] }
  return { uiLayout: withOutputNodes(uiLayout, [...readOutputNodes(uiLayout), node]), id }
}

/** 兜底派生节点一经拖动/编辑即落库；返回新 id，调用方随后按该 id 继续修改。 */
export function storeOutputNode(
  uiLayout: WorkflowDefinitionV2DTO['ui_layout'],
  node: Omit<OutputNodeDTO, 'id'>,
): { uiLayout: WorkflowDefinitionV2DTO['ui_layout']; id: string } {
  const id = nextOutputNodeId()
  return { uiLayout: withOutputNodes(uiLayout, [...readOutputNodes(uiLayout), { ...node, id }]), id }
}

export function removeOutputNode(uiLayout: WorkflowDefinitionV2DTO['ui_layout'], id: string): WorkflowDefinitionV2DTO['ui_layout'] {
  return withOutputNodes(uiLayout, readOutputNodes(uiLayout).filter(node => node.id !== id))
}

export function bindOutputNode(
  uiLayout: WorkflowDefinitionV2DTO['ui_layout'],
  id: string,
  source: string | null,
): WorkflowDefinitionV2DTO['ui_layout'] {
  return withOutputNodes(uiLayout, readOutputNodes(uiLayout).map(node => node.id === id ? { ...node, source } : node))
}

export function moveOutputNode(
  uiLayout: WorkflowDefinitionV2DTO['ui_layout'],
  id: string,
  position: IoPositionDTO,
): WorkflowDefinitionV2DTO['ui_layout'] {
  if (!Number.isFinite(position.x) || !Number.isFinite(position.y)) return uiLayout
  const outputs = readOutputNodes(uiLayout)
  const target = outputs.find(node => node.id === id)
  if (!target || (target.x === position.x && target.y === position.y)) return uiLayout
  return withOutputNodes(uiLayout, outputs.map(node => node.id === id ? { ...node, x: position.x, y: position.y } : node))
}

export function setOutputFields(
  uiLayout: WorkflowDefinitionV2DTO['ui_layout'],
  id: string,
  fields: OutputFieldDraftDTO[],
): WorkflowDefinitionV2DTO['ui_layout'] {
  return withOutputNodes(uiLayout, readOutputNodes(uiLayout).map(node => node.id === id ? { ...node, fields } : node))
}

export interface CanvasOutputNode {
  /** 画布节点 id。 */
  canvasId: string
  /** ui_layout.outputs 里的 id；兜底派生节点为 null。 */
  id: string | null
  /** 绑定的终端节点 key；悬空输出节点为 null。 */
  source: string | null
  position: IoPositionDTO
  fields: OutputFieldDraftDTO[]
}

/** definition.outputs 的键 → 唯一提供它的终端；V-23 要求恰好一个命中，多命中/零命中都不派生。 */
function uniqueProviders(definition: WorkflowDefinitionV2DTO): Map<string, string> {
  const providers = new Map<string, string[]>()
  for (const terminal of terminalNodes(definition)) {
    for (const field of effectiveOutputs(terminal)) {
      providers.set(field.key, [...(providers.get(field.key) ?? []), terminal.key])
    }
  }
  const unique = new Map<string, string>()
  for (const [key, owners] of providers) if (owners.length === 1) unique.set(key, owners[0])
  return unique
}

/** 已落库输出节点 + 每个未认领终端的兜底派生节点（老工作流打开即显示正确输出）。 */
export function buildOutputNodes(definition: WorkflowDefinitionV2DTO): CanvasOutputNode[] {
  const stored = readOutputNodes(definition.ui_layout)
  const nodes: CanvasOutputNode[] = stored.map(node => ({
    canvasId: outputNodeId(node.id), id: node.id, source: node.source,
    position: { x: node.x, y: node.y }, fields: node.fields,
  }))
  const claimed = new Set(stored.map(node => node.source).filter((source): source is string => source !== null))
  const providers = uniqueProviders(definition)
  let stack = 0
  for (const terminal of terminalNodes(definition)) {
    if (claimed.has(terminal.key)) continue
    const fields = definition.outputs
      .filter(field => providers.get(field.key) === terminal.key)
      .map(field => ({ key: field.key, ref: ['nodes', terminal.key, 'outputs', field.key], description: field.description }))
    const anchor = definition.ui_layout?.nodes?.[terminal.key]
    const position = anchor && Number.isFinite(anchor.x) && Number.isFinite(anchor.y)
      ? { x: anchor.x + OUTPUT_OFFSET.x, y: anchor.y + OUTPUT_OFFSET.y }
      : { x: DEFAULT_OUTPUT_POSITION.x, y: DEFAULT_OUTPUT_POSITION.y + stack * OUTPUT_STACK_GAP }
    stack += 1
    nodes.push({ canvasId: autoOutputNodeId(terminal.key), id: null, source: terminal.key, position, fields })
  }
  return nodes
}

export interface OutputNodeView {
  /** ui_layout.outputs 里的 id；兜底派生节点为 null。 */
  id: string | null
  auto: boolean
  source: string | null
  /** 绑定终端的展示名，便于画布上直接读出归属。 */
  sourceName: string | null
  fields: OutputFieldDraftDTO[]
}

export interface PseudoIoNodeData {
  io: IoSlot
  kind: WorkflowDefinitionV2DTO['kind']
  invalid: boolean
  /** 仅输入节点使用；输出节点的字段在 output.fields。 */
  fields: FieldDefDTO[]
  output: OutputNodeView | null
}

export interface PseudoIoNode {
  id: string
  type: 'pseudo'
  position: IoPositionDTO
  deletable: boolean
  selectable: true
  data: PseudoIoNodeData
}

export function readIoLayout(uiLayout: WorkflowDefinitionV2DTO['ui_layout']): IoPositionDTO {
  const stored = uiLayout?.pseudo?.input
  if (stored && Number.isFinite(stored.x) && Number.isFinite(stored.y)) return { x: stored.x, y: stored.y }
  return { ...DEFAULT_INPUT_POSITION }
}

export function writeIoLayout(
  uiLayout: WorkflowDefinitionV2DTO['ui_layout'],
  position: IoPositionDTO,
): WorkflowDefinitionV2DTO['ui_layout'] {
  if (!Number.isFinite(position.x) || !Number.isFinite(position.y)) return uiLayout
  const current = readIoLayout(uiLayout)
  if (current.x === position.x && current.y === position.y) return uiLayout
  return { ...uiLayout, pseudo: { ...uiLayout?.pseudo, input: { x: position.x, y: position.y } } }
}

export function buildIoNodes(definition: WorkflowDefinitionV2DTO): PseudoIoNode[] {
  return [
    {
      id: IO_INPUT_NODE_ID,
      type: 'pseudo',
      position: readIoLayout(definition.ui_layout),
      deletable: false,
      selectable: true,
      data: {
        io: 'input', kind: definition.kind, fields: definition.inputs, output: null,
        invalid: definition.kind === 'chat' && definition.inputs.length > 0,
      },
    },
    ...buildOutputNodes(definition).map(node => ({
      id: node.canvasId,
      type: 'pseudo' as const,
      position: node.position,
      deletable: node.id !== null,
      selectable: true as const,
      data: {
        io: 'output' as const, kind: definition.kind, fields: [],
        invalid: definition.kind === 'task' && definition.outputs.length === 0,
        output: {
          id: node.id, auto: node.id === null, source: node.source,
          sourceName: node.source ? definition.nodes.find(candidate => candidate.key === node.source)?.name ?? node.source : null,
          fields: node.fields,
        },
      },
    })),
  ]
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

export function edgesForCanvas<T extends { source: string; target: string }>(edges: T[], outputs: CanvasOutputNode[]): T[] {
  const bySource = new Map(outputs
    .filter(node => node.source !== null)
    .map(node => [node.source as string, node.canvasId]))
  return edges.map(edge => edge.target === 'END'
    ? { ...edge, target: bySource.get(edge.source) ?? autoOutputNodeId(edge.source) }
    : edge)
}

export function edgesFromCanvas<T extends { source: string; target: string }>(edges: T[]): T[] {
  return edges
    .filter(edge => edge.source !== IO_INPUT_NODE_ID && edge.target !== IO_INPUT_NODE_ID
      && !isOutputNodeId(edge.source) && !isNoteNodeId(edge.source) && !isNoteNodeId(edge.target))
    .map(edge => isOutputNodeId(edge.target) ? { ...edge, target: 'END' } : edge)
}

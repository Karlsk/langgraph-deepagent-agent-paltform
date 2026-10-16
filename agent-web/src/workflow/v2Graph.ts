import { loopContainerGeometry, readWorkflowPosition, WORKFLOW_GRID_SPACING } from './loopLayout'
import { nodeLabelOf } from './labels'
import type { Edge, Node } from '@vue-flow/core'
import { cloneV2Value, cloneWorkflow, type EdgeV2DTO, type NodeV2DTO, type WorkflowDefinitionV2DTO } from './v2Model'

export interface V2GraphNodeData {
  node: NodeV2DTO
  layoutAnchor?: { x: number; y: number }
  loopBounds?: { width: number; height: number }
  displayLabel?: string
  loopOwners?: string[]
  /** loopOwners 对应的展示名（uuid key 不可读）。 */
  loopOwnerNames?: string[]
  originalNodes?: NodeV2DTO[]
  originalNode?: NodeV2DTO
  originalNodeKeys?: string[]
  originalPosition?: { x: number; y: number }
}
export interface V2GraphEdgeData {
  edge: EdgeV2DTO
  originalEdge?: EdgeV2DTO
  originalIndex?: number
  originalEdges?: EdgeV2DTO[]
}
export type V2GraphNode = Node<V2GraphNodeData>
export type V2GraphEdge = Edge<V2GraphEdgeData>

const GRID_SPACING = WORKFLOW_GRID_SPACING

function defaultPosition(index: number): { x: number; y: number } {
  return { x: (index % 4) * GRID_SPACING, y: Math.floor(index / 4) * GRID_SPACING }
}

function sameValue(left: unknown, right: unknown): boolean {
  return JSON.stringify(left) === JSON.stringify(right)
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

function keyedItems(value: unknown[]): Map<string, Record<string, unknown>> | null {
  const result = new Map<string, Record<string, unknown>>()
  for (const item of value) {
    if (!isRecord(item) || typeof item.key !== 'string' || !item.key || result.has(item.key)) return null
    result.set(item.key, item)
  }
  return result
}

function mergeKeyedArray(original: unknown[], edited: unknown[], current: unknown[], path: string): unknown[] | null {
  const before = keyedItems(original)
  const canvas = keyedItems(edited)
  const latest = keyedItems(current)
  if (!before || !canvas || !latest) return null

  const originalShared = [...before.keys()].filter((key) => canvas.has(key))
  const editedShared = [...canvas.keys()].filter((key) => before.has(key))
  const orderChanged = !sameValue(originalShared, editedShared)
    || [...canvas.keys()].some((key) => !before.has(key))
  let order = orderChanged
    ? [...canvas.keys(), ...latest.keys()].filter((key, index, keys) => keys.indexOf(key) === index)
    : [...latest.keys(), ...canvas.keys()].filter((key, index, keys) => keys.indexOf(key) === index)

  if (orderChanged) {
    const originalRank = new Map([...before.keys()].map((key, index) => [key, index]))
    const retained = [...latest.keys()].filter((key) => !before.has(key) || canvas.has(key))
    const predecessors = new Map(order.map((key) => [key, new Set<string>()]))
    const canvasKeys = [...canvas.keys()]
    for (const [index, key] of canvasKeys.entries()) {
      if (index > 0) predecessors.get(key)!.add(canvasKeys[index - 1])
    }
    // Keep every ordering relation the document changed, including anchors of
    // document-only insertions, alongside the edited canvas sequence.
    for (const [index, left] of retained.entries()) {
      for (const right of retained.slice(index + 1)) {
        const documentChanged = !before.has(left) || !before.has(right)
          || originalRank.get(left)! > originalRank.get(right)!
        if (documentChanged) predecessors.get(right)!.add(left)
      }
    }
    const remaining = new Set(order)
    const mergedOrder: string[] = []
    while (remaining.size) {
      // Stable tie-breaking keeps canvas order when independent insertions share
      // an anchor. A cycle means the two sets of order constraints conflict.
      const key = [...remaining].find((candidate) => predecessors.get(candidate)!.size === 0)
      if (key === undefined) throw new Error('concurrent_array_edit')
      mergedOrder.push(key)
      remaining.delete(key)
      for (const pending of remaining) predecessors.get(pending)!.delete(key)
    }
    order = mergedOrder
  }

  return order.flatMap((key) => {
    const oldItem = before.get(key)
    const editItem = canvas.get(key)
    const currentItem = latest.get(key)
    if (oldItem && !editItem) {
      if (currentItem && !sameValue(oldItem, currentItem)) throw Object.assign(new Error('concurrent_field_delete'), { field: `${path}/${current.indexOf(currentItem)}` })
      return []
    }
    if (!editItem) return currentItem ? [cloneV2Value(currentItem)] : []
    if (!oldItem) {
      if (currentItem && !sameValue(editItem, currentItem)) throw Object.assign(new Error('concurrent_field_add'), { field: `${path}/${current.indexOf(currentItem)}` })
      return [cloneV2Value(editItem)]
    }
    if (!currentItem) {
      if (!sameValue(oldItem, editItem)) throw new Error('concurrent_array_edit')
      return [] // later document deletion
    }
    return [mergeChangedPaths(oldItem, editItem, currentItem, `${path}/${current.indexOf(currentItem)}`)]
  })
}

/** Apply only paths changed by the canvas to the latest document value. */
function mergeChangedPaths(original: unknown, edited: unknown, current: unknown, path: string): unknown {
  if (sameValue(original, edited)) return cloneV2Value(current)
  if (isRecord(original) && isRecord(edited)) {
    if (!isRecord(current)) throw Object.assign(new Error('concurrent_object_edit'), { field: path })
    const result: Record<string, unknown> = cloneV2Value(current)
    for (const key of new Set([...Object.keys(original), ...Object.keys(edited)])) {
      if (!(key in edited)) {
        if (!sameValue(original[key], result[key])) throw Object.assign(new Error('concurrent_field_delete'), { field: `${path}/${key}` })
        delete result[key]
      } else if (!(key in original)) {
        if (key in result && !sameValue(edited[key], result[key])) throw Object.assign(new Error('concurrent_field_add'), { field: `${path}/${key}` })
        result[key] = cloneV2Value(edited[key])
      } else {
        result[key] = mergeChangedPaths(original[key], edited[key], result[key], `${path}/${key}`)
      }
    }
    return result
  }
  if (Array.isArray(original) && Array.isArray(edited)) {
    if (!Array.isArray(current)) throw new Error('concurrent_array_edit')
    const keyed = mergeKeyedArray(original, edited, current, path)
    if (keyed) return keyed
    if (!sameValue(original, current)) throw new Error('concurrent_array_edit')
    return cloneV2Value(edited)
  }
  if (!sameValue(original, current) && !sameValue(edited, current)) throw Object.assign(new Error('concurrent_scalar_edit'), { field: path })
  return cloneV2Value(edited)
}

function findCurrentEdge(original: EdgeV2DTO, current: EdgeV2DTO[], used: Set<number>, unchangedIndex?: number): number {
  // An unchanged edge array retains the projection's positional identity, even
  // for byte-identical edges. Never use this shortcut after a document edge edit.
  if (unchangedIndex !== undefined) {
    if (!Number.isInteger(unchangedIndex) || used.has(unchangedIndex) || !sameValue(current[unchangedIndex], original)) {
      throw new Error('ambiguous_edge_identity')
    }
    return unchangedIndex
  }
  const available = current.map((edge, index) => ({ edge, index })).filter(({ index }) => !used.has(index))
  const exact = available.filter(({ edge }) => sameValue(edge, original))
  if (exact.length > 1) throw new Error('ambiguous_edge_identity')
  if (exact.length === 1) return exact[0].index
  const ranked = available.map(({ edge, index }) => ({
    index,
    score: (['source', 'target', 'condition', 'label'] as const)
      .filter((field) => sameValue(edge[field], original[field])).length,
  })).sort((a, b) => b.score - a.score)
  if (!ranked.length || ranked[0].score < 3 || ranked[0].score === ranked[1]?.score) {
    throw new Error('ambiguous_edge_identity')
  }
  return ranked[0].index
}

export function definitionToV2Graph(def: WorkflowDefinitionV2DTO): { nodes: V2GraphNode[]; edges: V2GraphEdge[]; baseline: WorkflowDefinitionV2DTO } {
  const originalNodes = cloneV2Value(def.nodes)
  const originalNodeKeys = def.nodes.map((node) => node.key)
  const nodes: V2GraphNode[] = def.nodes.map((dto) => {
    const layout = def.ui_layout.nodes
    const stored = layout && Object.hasOwn(layout, dto.key) ? layout[dto.key] : undefined
    const anchor = readWorkflowPosition(def, dto.key)
    const bounds = dto.type === 'loop' ? loopContainerGeometry(def, dto.key) : null
    const position = bounds ? { x: bounds.x, y: bounds.y } : { ...stored, ...anchor }
    return {
      id: dto.key, type: bounds ? 'loop' : 'workflow', zIndex: bounds ? 0 : 1, position: { ...position },
      data: { node: cloneV2Value(dto), ...(bounds ? { loopBounds: bounds, layoutAnchor: anchor } : {}), displayLabel: nodeLabelOf(def, dto.key), loopOwners: def.nodes.filter(n => n.type === 'loop' && Array.isArray(n.config.body) && n.config.body.includes(dto.key)).map(n => n.key), loopOwnerNames: def.nodes.filter(n => n.type === 'loop' && Array.isArray(n.config.body) && n.config.body.includes(dto.key)).map(n => n.name || n.key), originalNodes, originalNode: cloneV2Value(dto), originalNodeKeys, originalPosition: { ...position } },
    }
  })
  if (def.edges.some((edge) => edge.target === 'END') || def.nodes.some(node => node.type === 'output')) {
    nodes.push({
      id: 'END', type: 'end', position: defaultPosition(def.nodes.length), deletable: false,
      data: { node: { key: 'END', type: 'end', name: 'END', inputs: {}, config: {}, outputs: [], is_answer: false } },
    })
  }
  const originalEdges = cloneV2Value(def.edges)
  const edges: V2GraphEdge[] = def.edges.map((dto, index) => ({
    id: `v2-edge-${index}`, source: dto.source, target: dto.target, label: dto.label ?? undefined,
    data: { edge: cloneV2Value(dto), originalEdge: cloneV2Value(dto), originalIndex: index, originalEdges },
  }))
  return { nodes, edges, baseline: cloneWorkflow(def) }
}

export function applyV2Graph(
  def: WorkflowDefinitionV2DTO,
  nodes: V2GraphNode[],
  edges: V2GraphEdge[],
  baseline?: WorkflowDefinitionV2DTO,
): WorkflowDefinitionV2DTO {
  const next = cloneWorkflow(def)
  const realNodes = nodes.filter((node) => node.id !== 'END')
  const sourceNodes = realNodes.find(node => node.data?.originalNodes)?.data?.originalNodes ?? baseline?.nodes
  const originalNodeKeys = sourceNodes?.map(node => node.key)
    ?? realNodes.find((node) => node.data?.originalNodeKeys)?.data?.originalNodeKeys
  if (!originalNodeKeys && next.nodes.length > 0) throw new Error('missing_graph_baseline')
  const originalNodes = sourceNodes ?? (originalNodeKeys ?? []).flatMap(key => {
    const original = realNodes.find(node => node.data?.originalNode?.key === key)?.data?.originalNode
      ?? next.nodes.find(node => node.key === key)
    return original ? [original] : []
  })
  const editedNodes = realNodes.map(node => {
    if (!node.data?.node) throw new Error('missing_graph_node_data')
    if (node.data.originalNode && !next.nodes.some(item => item.key === node.id)
      && node.data.originalPosition && !sameValue(node.position, node.data.originalPosition)) {
      throw Object.assign(new Error('concurrent_node_delete'), { field: `nodes/${node.id}` })
    }
    return { ...cloneV2Value(node.data.node), key: node.id }
  })
  next.nodes = mergeKeyedArray(originalNodes, editedNodes, next.nodes, 'nodes') as unknown as NodeV2DTO[]

  const snapshot = edges.find((edge) => edge.data?.originalEdges)?.data?.originalEdges ?? baseline?.edges
  if (!snapshot && next.edges.length > 0) throw new Error('missing_graph_baseline')
  const originalOrder = edges.flatMap((edge) => edge.data?.originalIndex === undefined ? [] : [edge.data.originalIndex])
  const canvasOrderChanged = originalOrder.some((index, position) => position > 0 && index < originalOrder[position - 1])
  const canvasChanged = edges.some((edge) => edge.data?.originalEdge && !sameValue(
    edge.data.originalEdge,
    { ...edge.data.edge, source: edge.source, target: edge.target },
  ))
  const edgesRemoved = snapshot ? edges.filter((edge) => edge.data?.originalIndex !== undefined).length < snapshot.length : false
  if (canvasChanged || canvasOrderChanged || edgesRemoved || edges.some((edge) => edge.data?.originalIndex === undefined)) {
    const currentEdges = next.edges
    const unchangedEdges = snapshot !== undefined && sameValue(snapshot, currentEdges)
    const used = new Set<number>()
    const updates = new Map<number, EdgeV2DTO>()
    const graphToCurrent = new Map<string, number>()
    for (const edge of edges) {
      if (!edge.data?.edge) throw new Error('missing_graph_edge_data')
      const original = edge.data.originalEdge
      if (!original) continue
      const index = findCurrentEdge(original, currentEdges, used, unchangedEdges ? edge.data.originalIndex : undefined)
      used.add(index)
      graphToCurrent.set(edge.id, index)
      const edited = { ...edge.data.edge, source: edge.source, target: edge.target }
      updates.set(index, mergeChangedPaths(original, edited, currentEdges[index], `edges/${index}`) as EdgeV2DTO)
    }
    const deleted = new Set<number>()
    if (snapshot) {
      const kept = new Set(originalOrder)
      for (const [originalIndex, original] of snapshot.entries()) {
        if (kept.has(originalIndex)) continue
        const index = findCurrentEdge(original, currentEdges, new Set([...used, ...deleted]), unchangedEdges ? originalIndex : undefined)
        if (!sameValue(original, currentEdges[index])) throw Object.assign(new Error('concurrent_edge_delete'), { field: `edges/${index}` })
        deleted.add(index)
      }
    }
    const mergedInCurrentOrder = currentEdges.flatMap((edge, index) => deleted.has(index) ? [] : [updates.get(index) ?? edge])
    const added = edges.filter((edge) => edge.data?.originalIndex === undefined).map((edge) => {
      if (!edge.data?.edge) throw new Error('missing_graph_edge_data')
      return { ...cloneV2Value(edge.data.edge), source: edge.source, target: edge.target }
    })
    next.edges = canvasOrderChanged
      ? [
        ...edges.filter((edge) => edge.data?.originalIndex !== undefined).map((edge) => updates.get(graphToCurrent.get(edge.id)!)!),
        ...currentEdges.flatMap((edge, index) => !used.has(index) && !deleted.has(index) ? [edge] : []),
        ...added,
      ]
      : [...mergedInCurrentOrder, ...added]
  }

  const layoutNodes = { ...(next.ui_layout.nodes ?? {}) }
  const liveKeys = new Set(next.nodes.map((node) => node.key))
  for (const key of originalNodeKeys ?? def.nodes.map((node) => node.key)) {
    if (!liveKeys.has(key)) delete layoutNodes[key]
  }
  for (const node of realNodes) {
    if (!liveKeys.has(node.id)) continue
    const original = node.data?.originalPosition
    if (!original || node.position.x !== original.x || node.position.y !== original.y) {
      const anchor = node.data?.layoutAnchor
      const before = anchor ?? (original ? { x: original.x, y: original.y } : undefined)
      const edited = anchor && original ? { x: anchor.x + node.position.x - original.x, y: anchor.y + node.position.y - original.y } : { x: node.position.x, y: node.position.y }
      const current = readWorkflowPosition(def, node.id)
      const position = before ? mergeChangedPaths(before, edited, current, `ui_layout/nodes/${node.id}`) as { x: number; y: number } : edited
      layoutNodes[node.id] = { ...(layoutNodes[node.id] ?? {}), ...position }
    }
  }
  if (Object.keys(layoutNodes).length || 'nodes' in next.ui_layout) next.ui_layout.nodes = layoutNodes
  return next
}

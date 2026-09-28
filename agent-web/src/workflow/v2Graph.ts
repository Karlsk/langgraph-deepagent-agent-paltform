import type { Edge, Node } from '@vue-flow/core'
import { cloneV2Value, cloneWorkflow, type EdgeV2DTO, type NodeV2DTO, type WorkflowDefinitionV2DTO } from './v2Model'

export interface V2GraphNodeData {
  node: NodeV2DTO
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

const GRID_SPACING = 200

function defaultPosition(index: number): { x: number; y: number } {
  return { x: (index % 4) * GRID_SPACING, y: Math.floor(index / 4) * GRID_SPACING }
}

function sameValue(left: unknown, right: unknown): boolean {
  return JSON.stringify(left) === JSON.stringify(right)
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

/** Apply only paths changed by the canvas to the latest document value. */
function mergeChangedPaths(original: unknown, edited: unknown, current: unknown): unknown {
  if (sameValue(original, edited)) return cloneV2Value(current)
  if (isRecord(original) && isRecord(edited)) {
    const result: Record<string, unknown> = isRecord(current) ? cloneV2Value(current) : {}
    for (const key of new Set([...Object.keys(original), ...Object.keys(edited)])) {
      if (!(key in edited)) {
        delete result[key]
      } else if (!(key in original)) {
        result[key] = cloneV2Value(edited[key])
      } else {
        result[key] = mergeChangedPaths(original[key], edited[key], result[key])
      }
    }
    return result
  }
  if (Array.isArray(original) && Array.isArray(edited) && original.length === edited.length) {
    if (!Array.isArray(current) || current.length !== original.length) throw new Error('concurrent_array_edit')
    return edited.map((item, index) => mergeChangedPaths(original[index], item, current[index]))
  }
  if (Array.isArray(original) && Array.isArray(edited) && !sameValue(original, current)) {
    throw new Error('concurrent_array_edit')
  }
  return cloneV2Value(edited)
}

function findCurrentEdge(original: EdgeV2DTO, current: EdgeV2DTO[], used: Set<number>): number {
  const available = current.map((edge, index) => ({ edge, index })).filter(({ index }) => !used.has(index))
  const exact = available.find(({ edge }) => sameValue(edge, original))
  if (exact) return exact.index
  const ranked = available.map(({ edge, index }) => ({
    index,
    score: (['source', 'target', 'condition', 'label'] as const)
      .filter((field) => sameValue(edge[field], original[field])).length,
  })).sort((a, b) => b.score - a.score)
  if (!ranked.length || ranked[0].score === 0 || ranked[0].score === ranked[1]?.score) {
    throw new Error('ambiguous_edge_identity')
  }
  return ranked[0].index
}

export function definitionToV2Graph(def: WorkflowDefinitionV2DTO): { nodes: V2GraphNode[]; edges: V2GraphEdge[] } {
  const originalNodeKeys = def.nodes.map((node) => node.key)
  const nodes: V2GraphNode[] = def.nodes.map((dto, index) => {
    const stored = def.ui_layout.nodes?.[dto.key]
    const position = stored ?? defaultPosition(index)
    return {
      id: dto.key, type: 'workflow', position: { ...position },
      data: { node: cloneV2Value(dto), originalNode: cloneV2Value(dto), originalNodeKeys, originalPosition: { ...position } },
    }
  })
  if (def.edges.some((edge) => edge.target === 'END')) {
    nodes.push({
      id: 'END', type: 'workflow', position: defaultPosition(def.nodes.length),
      data: { node: { key: 'END', type: 'end', name: 'END', inputs: {}, config: {}, outputs: [], is_answer: false } },
    })
  }
  const originalEdges = cloneV2Value(def.edges)
  const edges: V2GraphEdge[] = def.edges.map((dto, index) => ({
    id: `v2-edge-${index}`, source: dto.source, target: dto.target,
    data: { edge: cloneV2Value(dto), originalEdge: cloneV2Value(dto), originalIndex: index, originalEdges },
  }))
  return { nodes, edges }
}

export function applyV2Graph(def: WorkflowDefinitionV2DTO, nodes: V2GraphNode[], edges: V2GraphEdge[]): WorkflowDefinitionV2DTO {
  const next = cloneWorkflow(def)
  const realNodes = nodes.filter((node) => node.id !== 'END')
  const originalNodeKeys = realNodes.find((node) => node.data?.originalNodeKeys)?.data?.originalNodeKeys
  const projectedNodes = realNodes.map((node) => {
    if (!node.data?.node) throw new Error('missing_graph_node_data')
    const original = node.data.originalNode
    const current = original ? next.nodes.find((item) => item.key === original.key) : undefined
    const merged = original && current
      ? mergeChangedPaths(original, node.data.node, current) as NodeV2DTO
      : cloneV2Value(node.data.node)
    return { ...merged, key: node.id }
  })
  const currentOnlyNodes = originalNodeKeys
    ? next.nodes.filter((node) => !originalNodeKeys.includes(node.key))
    : []
  next.nodes = [...projectedNodes, ...currentOnlyNodes]

  const snapshot = edges[0]?.data?.originalEdges
  const originalOrder = edges.flatMap((edge) => edge.data?.originalIndex === undefined ? [] : [edge.data.originalIndex])
  const canvasOrderChanged = originalOrder.some((index, position) => position > 0 && index < originalOrder[position - 1])
  const canvasChanged = edges.some((edge) => edge.data?.originalEdge && !sameValue(
    edge.data.originalEdge,
    { ...edge.data.edge, source: edge.source, target: edge.target },
  ))
  const edgesRemoved = snapshot ? edges.filter((edge) => edge.data?.originalIndex !== undefined).length < snapshot.length : edges.length < next.edges.length
  if (edges.length === 0) {
    next.edges = []
  } else if (canvasChanged || canvasOrderChanged || edgesRemoved || edges.some((edge) => edge.data?.originalIndex === undefined)) {
    const currentEdges = next.edges
    const used = new Set<number>()
    const updates = new Map<number, EdgeV2DTO>()
    const graphToCurrent = new Map<string, number>()
    for (const edge of edges) {
      if (!edge.data?.edge) throw new Error('missing_graph_edge_data')
      const original = edge.data.originalEdge
      if (!original) continue
      const index = findCurrentEdge(original, currentEdges, used)
      used.add(index)
      graphToCurrent.set(edge.id, index)
      const edited = { ...edge.data.edge, source: edge.source, target: edge.target }
      updates.set(index, mergeChangedPaths(original, edited, currentEdges[index]) as EdgeV2DTO)
    }
    const deleted = new Set<number>()
    if (snapshot) {
      const kept = new Set(originalOrder)
      for (const [originalIndex, original] of snapshot.entries()) {
        if (kept.has(originalIndex)) continue
        const index = findCurrentEdge(original, currentEdges, new Set([...used, ...deleted]))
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
  const liveKeys = new Set(realNodes.map((node) => node.id))
  for (const key of originalNodeKeys ?? def.nodes.map((node) => node.key)) {
    if (!liveKeys.has(key)) delete layoutNodes[key]
  }
  for (const node of realNodes) {
    const original = node.data?.originalPosition
    if (!original || node.position.x !== original.x || node.position.y !== original.y) {
      layoutNodes[node.id] = { ...(layoutNodes[node.id] ?? {}), x: node.position.x, y: node.position.y }
    }
  }
  if (Object.keys(layoutNodes).length || 'nodes' in next.ui_layout) next.ui_layout.nodes = layoutNodes
  return next
}

import type { Edge, Node } from '@vue-flow/core'
import { cloneV2Value, cloneWorkflow, type EdgeV2DTO, type NodeV2DTO, type WorkflowDefinitionV2DTO } from './v2Model'

export interface V2GraphNodeData { node: NodeV2DTO; originalNode?: NodeV2DTO; originalPosition?: { x: number; y: number } }
export interface V2GraphEdgeData { edge: EdgeV2DTO; originalEdge?: EdgeV2DTO; originalIndex?: number }
export type V2GraphNode = Node<V2GraphNodeData>
export type V2GraphEdge = Edge<V2GraphEdgeData>

const GRID_SPACING = 200

function defaultPosition(index: number): { x: number; y: number } {
  return { x: (index % 4) * GRID_SPACING, y: Math.floor(index / 4) * GRID_SPACING }
}

export function definitionToV2Graph(def: WorkflowDefinitionV2DTO): { nodes: V2GraphNode[]; edges: V2GraphEdge[] } {
  const nodes: V2GraphNode[] = def.nodes.map((dto, index) => {
    const stored = def.ui_layout.nodes?.[dto.key]
    const position = stored ?? defaultPosition(index)
    return {
      id: dto.key, type: 'workflow', position: { ...position },
      data: { node: cloneV2Value(dto), originalNode: cloneV2Value(dto), originalPosition: { ...position } },
    }
  })
  if (def.edges.some((edge) => edge.target === 'END')) {
    nodes.push({
      id: 'END', type: 'workflow', position: defaultPosition(def.nodes.length),
      data: { node: { key: 'END', type: 'end', name: 'END', inputs: {}, config: {}, outputs: [], is_answer: false } },
    })
  }
  const edges: V2GraphEdge[] = def.edges.map((dto, index) => ({
    id: `v2-edge-${index}`, source: dto.source, target: dto.target,
    data: { edge: cloneV2Value(dto), originalEdge: cloneV2Value(dto), originalIndex: index },
  }))
  return { nodes, edges }
}

export function applyV2Graph(def: WorkflowDefinitionV2DTO, nodes: V2GraphNode[], edges: V2GraphEdge[]): WorkflowDefinitionV2DTO {
  const next = cloneWorkflow(def)
  const realNodes = nodes.filter((node) => node.id !== 'END')
  next.nodes = realNodes.map((node) => {
    if (!node.data?.node) throw new Error('missing_graph_node_data')
    const original = node.data.originalNode
    const current = original ? next.nodes.find((item) => item.key === original.key) : undefined
    const merged = current ? cloneV2Value(current) : cloneV2Value(node.data.node)
    if (original) {
      for (const field of Object.keys(node.data.node) as (keyof NodeV2DTO)[]) {
        if (JSON.stringify(node.data.node[field]) !== JSON.stringify(original[field])) {
          Object.assign(merged, { [field]: cloneV2Value(node.data.node[field]) })
        }
      }
    }
    return { ...merged, key: node.id }
  })
  next.edges = edges.map((edge) => {
    if (!edge.data?.edge) throw new Error('missing_graph_edge_data')
    const original = edge.data.originalEdge
    const current = edge.data.originalIndex === undefined ? undefined : next.edges[edge.data.originalIndex]
    const merged = current ? cloneV2Value(current) : cloneV2Value(edge.data.edge)
    if (original) {
      for (const field of Object.keys(edge.data.edge) as (keyof EdgeV2DTO)[]) {
        if (JSON.stringify(edge.data.edge[field]) !== JSON.stringify(original[field])) {
          Object.assign(merged, { [field]: cloneV2Value(edge.data.edge[field]) })
        }
      }
    }
    return { ...merged, source: edge.source, target: edge.target }
  })

  const layoutNodes = { ...(next.ui_layout.nodes ?? {}) }
  const liveKeys = new Set(realNodes.map((node) => node.id))
  for (const key of Object.keys(layoutNodes)) {
    if (!liveKeys.has(key)) delete layoutNodes[key]
  }
  for (const node of realNodes) {
    const original = node.data?.originalPosition
    if (!original || node.position.x !== original.x || node.position.y !== original.y) {
      layoutNodes[node.id] = { x: node.position.x, y: node.position.y }
    }
  }
  if (Object.keys(layoutNodes).length || 'nodes' in next.ui_layout) next.ui_layout.nodes = layoutNodes
  return next
}

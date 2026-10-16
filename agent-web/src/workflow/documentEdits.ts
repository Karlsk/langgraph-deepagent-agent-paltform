import { documentStructureIssue } from './editorDocument'
import { cloneWorkflow, cloneV2Value, type IoPositionDTO, type NodeV2DTO, type WorkflowDefinitionV2DTO } from './v2Model'

export function addWorkflowNode(definition: WorkflowDefinitionV2DTO, node: NodeV2DTO, position: IoPositionDTO): WorkflowDefinitionV2DTO {
  if (!Number.isFinite(position.x) || !Number.isFinite(position.y)) throw new Error('invalid_node_position')
  const next = cloneWorkflow(definition)
  next.nodes.push(cloneV2Value(node))
  next.ui_layout = { ...next.ui_layout, nodes: { ...next.ui_layout.nodes, [node.key]: { ...position } } }
  if (!next.entry_point) next.entry_point = node.key
  const issue = documentStructureIssue(next)
  if (issue) throw new Error(`${issue.field}: ${issue.message}`)
  return next
}
export function patchWorkflowNode(definition: WorkflowDefinitionV2DTO, key: string, patch: Partial<NodeV2DTO>): WorkflowDefinitionV2DTO {
  if ((patch.key !== undefined && patch.key !== key) || !definition.nodes.some(n => n.key === key)) throw new Error('invalid_node_identity')
  const next = cloneWorkflow(definition)
  next.nodes = next.nodes.map(node => node.key === key ? { ...node, ...cloneV2Value(patch), key } : node)
  return next
}
export function moveWorkflowNodes(definition: WorkflowDefinitionV2DTO, positions: Record<string, IoPositionDTO>): WorkflowDefinitionV2DTO {
  const next = cloneWorkflow(definition)
  const layout = { ...next.ui_layout.nodes }
  for (const [key, position] of Object.entries(positions)) {
    if (!definition.nodes.some(node => node.key === key) || !Number.isFinite(position.x) || !Number.isFinite(position.y)) throw new Error('invalid_node_position')
    layout[key] = { ...layout[key], x: position.x, y: position.y }
  }
  next.ui_layout = { ...next.ui_layout, nodes: layout }
  return next
}

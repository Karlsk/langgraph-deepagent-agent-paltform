import { cloneWorkflow, type IoPositionDTO, type WorkflowDefinitionV2DTO } from './v2Model'
import { moveWorkflowNodes } from './documentEdits'

export const WORKFLOW_GRID_SPACING = 200
export function readWorkflowPosition(definition: WorkflowDefinitionV2DTO, key: string): IoPositionDTO {
  const index = Math.max(0, definition.nodes.findIndex(node => node.key === key))
  const stored = definition.ui_layout.nodes?.[key]
  return { x: Number.isFinite(stored?.x) ? stored!.x : index % 4 * WORKFLOW_GRID_SPACING, y: Number.isFinite(stored?.y) ? stored!.y : Math.floor(index / 4) * WORKFLOW_GRID_SPACING }
}
export function loopContainerGeometry(definition: WorkflowDefinitionV2DTO, key: string) {
  const loop = definition.nodes.find(node => node.key === key)
  const body = Array.isArray(loop?.config.body) ? loop.config.body.filter((member): member is string => typeof member === 'string' && definition.nodes.some(node => node.key === member)) : []
  const anchor = readWorkflowPosition(definition, key)
  const members = body.map(member => readWorkflowPosition(definition, member))
  const x = Math.min(anchor.x, ...members.map(p => p.x - 30))
  const y = Math.min(anchor.y, ...members.map(p => p.y - 90))
  return { x, y, width: Math.max(260, Math.max(anchor.x + 220, ...members.map(p => p.x + 200)) + 30 - x), height: Math.max(180, Math.max(anchor.y + 100, ...members.map(p => p.y + 100)) + 30 - y) }
}
function fail(field: string, message: string): never { throw Object.assign(new Error(message), { field }) }
export function moveLoopWithMembers(definition: WorkflowDefinitionV2DTO, loopKey: string, delta: IoPositionDTO, selectedKeys: readonly string[]): WorkflowDefinitionV2DTO {
  if (!definition.nodes.some(node => node.key === loopKey && node.type === 'loop')) fail('nodes', 'Loop 不存在')
  const keys = new Set([loopKey, ...selectedKeys])
  for (const key of [...keys]) {
    const node = definition.nodes.find(item => item.key === key)
    if (!node) fail('nodes', '移动节点不存在')
    if (node.type === 'loop' && Array.isArray(node.config.body)) for (const member of node.config.body) if (typeof member === 'string' && definition.nodes.some(item => item.key === member)) keys.add(member)
  }
  return moveWorkflowNodes(definition, Object.fromEntries([...keys].map(key => { const p = readWorkflowPosition(definition, key); return [key, { x: p.x + delta.x, y: p.y + delta.y }] })))
}
export function setLoopMembership(definition: WorkflowDefinitionV2DTO, loopKey: string, members: readonly string[], positions: Record<string, IoPositionDTO>): WorkflowDefinitionV2DTO {
  const index = definition.nodes.findIndex(node => node.key === loopKey && node.type === 'loop')
  if (index < 0) fail('nodes', 'Loop 不存在')
  const path = `nodes/${index}/config/body`
  const body = new Set(members)
  if (body.size !== members.length) fail(path, 'Loop 成员不能重复')
  for (const member of members) {
    const node = definition.nodes.find(item => item.key === member)
    if (!node) fail(path, `成员 ${member} 不存在`)
    if (node.type === 'loop') fail(path, '禁止同图嵌套 Loop')
    if (node.type === 'output') fail(path, '结果节点必须位于循环外')
    if (definition.nodes.some(item => item.key !== loopKey && item.type === 'loop' && Array.isArray(item.config.body) && item.config.body.includes(member))) fail(path, '成员已属于其他 Loop')
  }
  const internal = definition.edges.flatMap((edge, index) => {
    if (body.has(edge.source) !== body.has(edge.target)) fail(`edges/${index}`, '连线跨越 Loop 成员边界，请先调整连线')
    return body.has(edge.source) ? [{ edge, index }] : []
  })
  for (const member of members) {
    const fanout = internal.filter(item => item.edge.source === member && item.edge.condition === null)
    if (fanout.length > 1) fail(`edges/${fanout[1]!.index}`, 'Loop body 不支持无条件 fan-out')
  }
  const visiting = new Set<string>(); const finished = new Set<string>()
  function visit(key: string): void {
    if (finished.has(key)) return
    visiting.add(key)
    for (const { edge, index } of internal.filter(item => item.edge.source === key)) {
      if (visiting.has(edge.target)) fail(`edges/${index}`, 'Loop body 不支持回边')
      visit(edge.target)
    }
    visiting.delete(key); finished.add(key)
  }
  for (const member of members) visit(member)
  const next = cloneWorkflow(definition)
  next.nodes[index]!.config.body = [...members]
  return Object.keys(positions).length ? moveWorkflowNodes(next, positions) : next
}

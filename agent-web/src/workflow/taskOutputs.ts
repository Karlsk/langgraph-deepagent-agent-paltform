/** Formal task bindings; layout never supplies execution data. */
import { cloneV2Value, type FieldDefDTO, type FieldTypeDTO, type NodeV2DTO, type WorkflowDefinitionV2DTO } from './v2Model'
import { effectiveOutputs } from './v2Catalog'
import type { NodeDescriptorCollectionDTO } from './nodeDescriptors'
import { loopBodyMembers, type LinkVerdict } from './v2IoNodes'

export function setOutputBinding(node: NodeV2DTO, field: FieldDefDTO, value: unknown): NodeV2DTO {
  const next = cloneV2Value(node)
  next.inputs[field.key] = cloneV2Value(value)
  next.outputs = [...next.outputs.filter(item => item.key !== field.key), cloneV2Value(field)]
  return next
}
export function removeOutputBinding(node: NodeV2DTO, key: string): NodeV2DTO {
  const next = cloneV2Value(node)
  delete next.inputs[key]
  next.outputs = next.outputs.filter(field => field.key !== key)
  return next
}
function leaf(fields: FieldDefDTO[], path: string[]): FieldDefDTO | null {
  const field = fields.find(item => item.key === path[0])
  if (!field) return null
  return path.length === 1 ? field : field.type === 'object' ? leaf(field.fields ?? [], path.slice(1)) : null
}
export function inferOutputBinding(definition: WorkflowDefinitionV2DTO, key: string, value: unknown, descriptors: NodeDescriptorCollectionDTO | null = null): FieldDefDTO | null {
  const base = { key, required: true, default: null, description: '' }
  if (value && typeof value === 'object' && !Array.isArray(value) && Object.keys(value).length === 1 && 'ref' in value) {
    const path = (value as { ref: unknown }).ref
    if (!Array.isArray(path) || !path.every(segment => typeof segment === 'string')) return null
    let source: FieldDefDTO | null = null
    if (path[0] === 'input') source = leaf(definition.inputs, path.slice(1))
    if (path[0] === 'nodes' && path[2] === 'outputs') {
      const node = definition.nodes.find(item => item.key === path[1])
      if (node) {
        const fields = effectiveOutputs(node, descriptors)
        source = path.length === 3 ? { ...base, type: 'object', fields } : leaf(fields, path.slice(3))
      }
    }
    if (path[0] === 'state' && path.length === 2 && definition.state[path[1]]) source = { ...base, type: definition.state[path[1]].type }
    if (path[0] === 'nodes' && path.length === 4 && path[2] === 'meta' && path[3] === 'finished_at') source = { ...base, type: 'str' }
    const sysTypes: Record<string, FieldTypeDTO> = { trace_id: 'str', run_id: 'str', started_at: 'str', history: 'list', history_text: 'str', iteration_index: 'int', iteration_item: 'json' }
    if (path[0] === 'sys' && path.length === 2 && Object.hasOwn(sysTypes, path[1])) source = { ...base, type: sysTypes[path[1]] }

    return source ? { ...cloneV2Value(source), key, required: true, default: null } : null
  }
  if (typeof value === 'string') return { ...base, type: 'str' }
  if (typeof value === 'boolean') return { ...base, type: 'bool' }
  if (typeof value === 'number' && Number.isFinite(value)) return { ...base, type: Number.isInteger(value) ? 'int' : 'float' }
  if (Array.isArray(value)) return { ...base, type: 'list' }
  if (value && typeof value === 'object') {
    const fields: FieldDefDTO[] = []
    for (const [name, child] of Object.entries(value)) {
      const inferred = inferOutputBinding(definition, name, child, descriptors)
      if (!inferred) return null
      fields.push(inferred)
    }
    return { ...base, type: 'object', fields }
  }
  return null
}
export function outputBindingFields(definition: WorkflowDefinitionV2DTO, node: NodeV2DTO, descriptors: NodeDescriptorCollectionDTO | null = null): FieldDefDTO[] {
  return Object.entries(node.inputs).flatMap(([key, value]) => {
    const field = node.outputs.find(field => field.key === key) ?? inferOutputBinding(definition, key, value, descriptors)
    return field ? [cloneV2Value(field)] : []
  })
}
/** Preserve every authored flow field; only append newly declared binding names. */
export function mergeTaskOutputFields(definition: WorkflowDefinitionV2DTO, descriptors: NodeDescriptorCollectionDTO | null = null): FieldDefDTO[] {
  const fields = cloneV2Value(definition.outputs)
  if (definition.kind !== 'task') return fields
  for (const node of definition.nodes.filter(node => node.type === 'output')) {
    for (const field of outputBindingFields(definition, node, descriptors)) {
      if (!fields.some(item => item.key === field.key)) fields.push({ ...field, required: true, default: null })
    }
  }
  return fields
}
export function canConnectTaskNodes(definition: WorkflowDefinitionV2DTO, source: string, target: string): LinkVerdict {
  const from = definition.nodes.find(node => node.key === source)
  const to = definition.nodes.find(node => node.key === target)
  const deny = (hint: string): LinkVerdict => ({ ok: false, code: 'GRAPH_TOPOLOGY_INVALID', hint })
  if (!from || (target !== 'END' && !to)) return deny('连线节点不存在。')
  if (from.type === 'output' && target !== 'END') return deny('结果节点只能连接结束，不能连接业务节点。')
  if (from.type === 'output' || to?.type === 'output') {
    if (definition.kind !== 'task') return deny('正式结果节点仅用于任务工作流。')
    const body = loopBodyMembers(definition)
    if (body.has(source) || body.has(target)) return deny('结果节点必须在循环外层。')
  }
  if (source === target) return deny('节点不能连接自己。')
  return { ok: true }
}

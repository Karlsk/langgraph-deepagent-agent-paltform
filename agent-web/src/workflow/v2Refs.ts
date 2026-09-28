import { cloneWorkflow, type WorkflowDefinitionV2DTO } from './v2Model'

const NODE_KEY_RE = /^[a-z][a-z0-9_]*$/
const TEMPLATE_RE = /\$(\$?)\{([^}]*)\}/g

function rewriteValue(value: unknown, oldKey: string, newKey: string): unknown {
  if (typeof value === 'string') {
    return value.replace(TEMPLATE_RE, (whole, escape: string, path: string) => {
      if (escape) return whole
      const parts = path.split('.')
      if (parts.some((part) => part === '')) throw new Error('invalid_template_reference')
      if (parts[0] === 'nodes' && parts[1] === oldKey) parts[1] = newKey
      return `\${${parts.join('.')}}`
    })
  }
  if (Array.isArray(value)) return value.map((item) => rewriteValue(item, oldKey, newKey))
  if (value !== null && typeof value === 'object') {
    const record = value as Record<string, unknown>
    if (Object.keys(record).length === 1 && 'ref' in record) {
      const path = record.ref
      if (!Array.isArray(path) || path.length === 0 || path.some((part) => typeof part !== 'string' || !part)) throw new Error('invalid_reference')
      return { ref: path[0] === 'nodes' && path[1] === oldKey ? [path[0], newKey, ...path.slice(2)] : [...path] }
    }
    return Object.fromEntries(Object.entries(record).map(([key, item]) => [key, rewriteValue(item, oldKey, newKey)]))
  }
  return value
}

export function renameNodeKey(def: WorkflowDefinitionV2DTO, oldKey: string, newKey: string): WorkflowDefinitionV2DTO {
  if (!def.nodes.some((node) => node.key === oldKey)) throw new Error('node_key_not_found')
  if (!NODE_KEY_RE.test(newKey) || newKey === 'END' || def.nodes.some((node) => node.key === newKey)) {
    throw new Error('invalid_or_duplicate_node_key')
  }
  const next = cloneWorkflow(def)
  next.entry_point = next.entry_point === oldKey ? newKey : next.entry_point
  next.nodes = next.nodes.map((node) => {
    node.key = node.key === oldKey ? newKey : node.key
    node.inputs = rewriteValue(node.inputs, oldKey, newKey) as Record<string, unknown>
    node.config = rewriteValue(node.config, oldKey, newKey) as Record<string, unknown>
    if (node.type === 'loop' && Array.isArray(node.config.body)) {
      node.config.body = node.config.body.map((member) => member === oldKey ? newKey : member)
    }
    return node
  })
  next.edges = next.edges.map((edge) => ({
    ...edge,
    source: edge.source === oldKey ? newKey : edge.source,
    target: edge.target === oldKey ? newKey : edge.target,
    condition: edge.condition ? {
      ...edge.condition,
      left: rewriteValue(edge.condition.left, oldKey, newKey),
      right: rewriteValue(edge.condition.right, oldKey, newKey),
    } : null,
  }))
  if (next.ui_layout.nodes && Object.hasOwn(next.ui_layout.nodes, oldKey)) {
    next.ui_layout.nodes[newKey] = next.ui_layout.nodes[oldKey]
    delete next.ui_layout.nodes[oldKey]
  }
  return next
}

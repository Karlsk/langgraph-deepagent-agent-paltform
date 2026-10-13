import { cloneWorkflow, type WorkflowDefinitionV2DTO } from './v2Model'
import { unbindOutputSources } from './v2IoNodes'

export interface NodeDeletionPlan {
  nextDefinition: WorkflowDefinitionV2DTO
  deletedKeys: string[]
  /** Paths in the resulting document whose values still reference removed nodes. */
  affectedPaths: string[]
}

function referencesRemoved(value: unknown, removed: ReadonlySet<string>, path: string, affected: Set<string>): void {
  if (typeof value === 'string') {
    for (const match of value.matchAll(/\$\$?\{([^{}]+)\}/g)) {
      if (match[0].startsWith('$${')) continue
      const parts = match[1].split('.')
      if (parts[0] === 'nodes' && removed.has(parts[1])) affected.add(path)
    }
    return
  }
  if (Array.isArray(value)) {
    value.forEach((item, index) => referencesRemoved(item, removed, `${path}/${index}`, affected))
    return
  }
  if (!value || typeof value !== 'object') return
  const record = value as Record<string, unknown>
  if (Array.isArray(record.ref) && record.ref[0] === 'nodes' && typeof record.ref[1] === 'string' && removed.has(record.ref[1])) {
    affected.add(Object.keys(record).length === 1 ? path : `${path}/ref`)
  }
  for (const [key, item] of Object.entries(record)) {
    if (key !== 'ref') referencesRemoved(item, removed, `${path}/${key.replaceAll('~', '~0').replaceAll('/', '~1')}`, affected)
  }
}

/** Compute one document replacement. Never repair or erase authored data references. */
export function planNodeDeletion(definition: WorkflowDefinitionV2DTO, keys: readonly string[], loopPolicy: 'keep-members' | 'delete-members'): NodeDeletionPlan {
  const nextDefinition = cloneWorkflow(definition)
  const existing = new Set(definition.nodes.map(node => node.key))
  const removed = new Set(keys.filter(key => existing.has(key)))
  if (loopPolicy === 'delete-members') {
    let expanded = true
    while (expanded) {
      expanded = false
      for (const node of definition.nodes) {
        if (!removed.has(node.key) || node.type !== 'loop' || !Array.isArray(node.config.body)) continue
        for (const key of node.config.body) if (typeof key === 'string' && existing.has(key) && !removed.has(key)) {
          removed.add(key); expanded = true
        }
      }
    }
  }
  nextDefinition.nodes = nextDefinition.nodes.filter(node => !removed.has(node.key))
  for (const node of nextDefinition.nodes) if (node.type === 'loop' && Array.isArray(node.config.body)) {
    node.config.body = node.config.body.filter(key => typeof key !== 'string' || !removed.has(key))
  }
  nextDefinition.edges = nextDefinition.edges.filter(edge => !removed.has(edge.source) && !removed.has(edge.target))
  if (removed.has(nextDefinition.entry_point)) nextDefinition.entry_point = ''
  if (nextDefinition.ui_layout.nodes) for (const key of removed) delete nextDefinition.ui_layout.nodes[key]
  nextDefinition.ui_layout = unbindOutputSources(nextDefinition.ui_layout, removed)
  const affected = new Set<string>()
  nextDefinition.nodes.forEach((node, index) => {
    referencesRemoved(node.inputs, removed, `nodes/${index}/inputs`, affected)
    referencesRemoved(node.config, removed, `nodes/${index}/config`, affected)
    referencesRemoved(node.outputs, removed, `nodes/${index}/outputs`, affected)
  })
  referencesRemoved(nextDefinition.edges, removed, 'edges', affected)
  referencesRemoved(nextDefinition.outputs, removed, 'outputs', affected)
  referencesRemoved(nextDefinition.ui_layout.outputs, removed, 'ui_layout/outputs', affected)
  return { nextDefinition, deletedKeys: definition.nodes.filter(node => removed.has(node.key)).map(node => node.key), affectedPaths: [...affected].sort() }
}

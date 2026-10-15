import type { WorkflowDefinitionV2DTO } from './v2Model'
import { isRefValue } from './v2ParamTypes'

/** Preview disappearing generation outputs; never rewrite authored bindings. */
export function generationOutputImpact(definition: WorkflowDefinitionV2DTO, nodeKey: string, nextMode: 'text' | 'structured'): string[] {
  const removed = nextMode === 'structured' ? 'response' : 'result'
  const affected = new Set<string>()
  function reference(parts: readonly string[], path: string): void {
    if (parts[0] === 'nodes' && parts[1] === nodeKey && parts[2] === 'outputs' && parts[3] === removed) affected.add(path)
  }
  function visit(value: unknown, path: string): void {
    if (isRefValue(value)) { reference(value.ref, path); return }
    if (typeof value === 'string') {
      for (const match of value.matchAll(/\$\$?\{([^{}]+)\}/g)) if (!match[0].startsWith('$${')) reference(match[1]!.split('.'), path)
      return
    }
    if (Array.isArray(value)) { value.forEach((item, index) => visit(item, `${path}/${index}`)); return }
    if (value && typeof value === 'object') for (const [key, item] of Object.entries(value)) visit(item, `${path}/${key.replaceAll('~', '~0').replaceAll('/', '~1')}`)
  }
  definition.nodes.forEach((node, index) => {
    visit(node.inputs, `nodes/${index}/inputs`)
    // These configuration entries are actual bound values; code and schema defaults are literals.
    if (node.type === 'subworkflow') visit(node.config.inputs_mapping, `nodes/${index}/config/inputs_mapping`)
    if (node.type === 'loop') for (const key of ['items', 'while', 'exit_when']) visit(node.config[key], `nodes/${index}/config/${key}`)
  })
  definition.edges.forEach((edge, index) => visit(edge.condition, `edges/${index}/condition`))
  return [...affected].sort()
}

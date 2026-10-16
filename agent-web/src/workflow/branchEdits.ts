import { cloneWorkflow, type WorkflowDefinitionV2DTO } from './v2Model'

/** Reorder only the source's occupied declaration slots; duplicate edges stay distinct. */
export function reorderSourceBranches(definition: WorkflowDefinitionV2DTO, source: string, orderedIndexes: readonly number[]): WorkflowDefinitionV2DTO {
  const slots = definition.edges.flatMap((edge, index) => edge.source === source ? [index] : [])
  if (!definition.nodes.some(node => node.key === source) || slots.length !== orderedIndexes.length || new Set(orderedIndexes).size !== slots.length
    || orderedIndexes.some(index => !Number.isSafeInteger(index) || !slots.includes(index))) throw new Error('stale_branch_order')
  const next = cloneWorkflow(definition)
  const ordered = orderedIndexes.map(index => next.edges[index]!)
  for (const [position, slot] of slots.entries()) next.edges[slot] = ordered[position]!
  return next
}

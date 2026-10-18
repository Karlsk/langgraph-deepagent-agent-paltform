import type { WorkflowRunTreeRow } from '@/api/workflow'
import type { WorkflowDefinitionV2DTO } from './v2Model'
import type { CanvasExecution } from './v2RunOverlay'

export interface RunInstanceKey { runId: string; kind: 'execution' | 'audit'; id: string }
export function instanceKey(instance: CanvasExecution): RunInstanceKey {
  return { runId: instance.run_id, kind: instance.id === undefined ? 'execution' : 'audit', id: instance.id === undefined ? instance.execution_id : String(instance.id) }
}
export function sameInstance(a: RunInstanceKey | null, b: RunInstanceKey | null): boolean {
  return a !== null && b !== null && a.runId === b.runId && a.kind === b.kind && a.id === b.id
}
function canonical(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonical).join(',')}]`
  if (value && typeof value === 'object') return `{${Object.entries(value).sort(([a],[b])=>a.localeCompare(b)).map(([k,v])=>`${JSON.stringify(k)}:${canonical(v)}`).join(',')}}`
  return JSON.stringify(value) ?? 'undefined'
}
/** Missing version or node evidence leaves the invocation readable in audit only. */
export function verifiedCanvasKey(instance: CanvasExecution, source: WorkflowDefinitionV2DTO | null, actualRootVersion: number | null, current: WorkflowDefinitionV2DTO, rootRunId: string, tree: WorkflowRunTreeRow[]): string | null {
  if (!source || source.workflow_id !== current.workflow_id || actualRootVersion === null || source.version !== actualRootVersion) return null
  const runs = new Map(tree.map(row=>[row.run_id,row]))
  const root = runs.get(rootRunId)
  if (!root || root.workflow_id !== source.workflow_id || root.workflow_version !== actualRootVersion || root.parent_run_id !== null) return null
  let run = runs.get(instance.run_id)
  let key = instance.node_key
  const seen = new Set<string>()
  while (run && run.run_id !== rootRunId) {
    if (seen.has(run.run_id) || !run.parent_run_id || !run.parent_node_key) return null
    seen.add(run.run_id); key = run.parent_node_key; run = runs.get(run.parent_run_id)
  }
  if (!run) return null
  const saved = source.nodes.find(node=>node.key===key), edited = current.nodes.find(node=>node.key===key)
  if (!saved || !edited || canonical(saved) !== canonical(edited)) return null
  if (instance.run_id === rootRunId ? instance.node_type !== saved.type : saved.type !== 'subworkflow') return null
  return key
}

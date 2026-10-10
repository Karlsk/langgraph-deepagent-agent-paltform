import type { WorkflowNodeAudit, WorkflowRunTreeRow } from '@/api/workflow'
import type { StreamEvent } from '@/types'

export interface CanvasExecution extends Omit<WorkflowNodeAudit, 'id'> {
  id?: number
  /** UI invocation identity maps the existing persistent audit row id; never a node key. */
  execution_id: string
  instance_id: string
  canvas_key: string | null
  parent_run_id: string | null
  parent_node_key: string | null
  duration_ms?: number
  outputs?: Record<string, unknown>
  error?: string
  attempt?: number
  display_kind?: 'llm' | 'tools'
}

/** Live identity is per invocation; a node key only identifies its canvas position. */
export function projectLiveInstance(event: StreamEvent): CanvasExecution | null {
  if ((event.type !== 'node_started' && event.type !== 'node_finished')
    || !event.run_id || !event.execution_id || !event.node_key || !event.node_type) return null
  return {
    run_id: event.run_id, execution_id: event.execution_id,
    instance_id: `${event.run_id}:${event.execution_id}`,
    canvas_key: event.node_key, node_key: event.node_key, node_type: event.node_type,
    status: event.type === 'node_started' ? 'running' : event.status === 'failed' ? 'failed' : 'success',
    iteration_index: event.iteration_index ?? null, sub_run_id: event.sub_run_id ?? null,
    parent_run_id: null, parent_node_key: null,
    duration_ms: event.duration_ms, outputs: event.outputs, error: event.error,
    attempt: event.attempt, display_kind: event.display_kind,
  }
}

export function projectAuditInstances(rootRunId: string, tree: WorkflowRunTreeRow[], nodes: WorkflowNodeAudit[]): CanvasExecution[] {
  const runs = new Map(tree.map(run => [run.run_id, run]))
  return nodes.map(node => {
    let run = runs.get(node.run_id)
    let canvasKey: string | null = node.node_key
    const seen = new Set<string>()
    while (run && run.run_id !== rootRunId) {
      if (seen.has(run.run_id) || !run.parent_run_id || !run.parent_node_key) { run = undefined; break }
      seen.add(run.run_id)
      canvasKey = run.parent_node_key
      run = runs.get(run.parent_run_id)
    }
    const origin = runs.get(node.run_id)
    // The audit projection carries nullable timing/error columns; the canvas overlay
    // contract keeps them optional-only, so nulls collapse to "not measured yet".
    return { ...node, duration_ms: node.duration_ms ?? undefined, error: node.error ?? undefined,
      execution_id: String(node.id), instance_id: `${node.run_id}:${node.id}`,
      canvas_key: run ? canvasKey : null,
      parent_run_id: origin?.parent_run_id ?? null, parent_node_key: origin?.parent_node_key ?? null }
  })
}

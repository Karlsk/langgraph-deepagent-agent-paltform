import type { WorkflowNodeAudit, WorkflowRunTreeRow } from '@/api/workflow'

export interface CanvasExecution extends WorkflowNodeAudit {
  /** UI invocation identity maps the existing persistent audit row id; never a node key. */
  execution_id: string
  instance_id: string
  canvas_key: string | null
  parent_run_id: string | null
  parent_node_key: string | null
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
    return { ...node, execution_id: String(node.id), instance_id: `${node.run_id}:${node.id}`,
      canvas_key: run ? canvasKey : null,
      parent_run_id: origin?.parent_run_id ?? null, parent_node_key: origin?.parent_node_key ?? null }
  })
}

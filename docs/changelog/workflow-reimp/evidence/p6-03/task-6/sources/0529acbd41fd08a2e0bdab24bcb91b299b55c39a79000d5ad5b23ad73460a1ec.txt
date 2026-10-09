import { cloneWorkflow } from '@/workflow/v2Model'
import { richWorkflow } from './workflow-v2'

export function debugDraft() {
  const draft = cloneWorkflow(richWorkflow)
  draft.nodes[0] = { ...draft.nodes[0], type: 'python', inputs: { payload: { ref: ['input', 'query'] } }, config: { code: 'def main(payload):\n    return {"answer": payload["text"]}' } }
  return draft
}
export function preparedFixture() {
  const definition = debugDraft()
  definition.nodes[0].config.sandboxed = true
  return {
    definition, definition_hash: 'a'.repeat(64), base_version: 7, node_key: 'fetch', node_type: 'python',
    requirements: [
      { path: ['input', 'query'], binding_path: ['input', 'query'], type: 'object', fields: [{ key: 'text', type: 'str' as const, required: true, description: '' }], required: true, source: 'binding' as const, uses: [['nodes', '0', 'inputs', 'payload']], has_default: false, default: null },
      { path: ['input', 'query', 'text'], binding_path: ['input', 'query'], type: 'str', fields: null, required: true, source: 'binding' as const, uses: [['nodes', '0', 'inputs', 'other']], has_default: false, default: null },
      { path: ['input', 'optional'], binding_path: ['input', 'optional'], type: 'json', fields: null, required: false, source: 'binding' as const, uses: [['nodes', '0', 'inputs', 'optional']], has_default: true, default: null },
    ], loop_context: null,
    warnings: [{ code: 'SUBWORKFLOW_VERSION_PINNED', field: 'definition/nodes/0/config/version', message: '临时 pin' }],
    limits: { timeout_seconds: 30, request_bytes: 2097152, process_nodes: 1000, process_bytes: 2097152, result_bytes: 2097152 },
  }
}
export function resultFixture() {
  return {
    run_id: 'r1', workflow_id: 'rich', node_key: 'fetch', node_type: 'python', mode: 'single_node' as const, definition_source: 'temporary_draft' as const,
    base_version: 7, definition_hash: 'a'.repeat(64), status: 'success' as 'success' | 'failed', failure_reason: null as null | 'EXECUTION_FAILED' | 'TIMEOUT', outputs: { answer: '<script>alert(1)</script>' }, diagnostic_outputs: null as null | Record<string, unknown>, error: null as string | null, duration_ms: 42,
    runs: [{ run_id: 'r1', workflow_id: 'rich', root_run_id: 'r1', parent_run_id: null, parent_node_key: null, kind: 'task' as const, mode: 'single_node' as const, base_version: 7, status: 'success' as const, duration_ms: 42, error: null }],
    nodes: [{ run_id: 'r1', execution_id: 'e1', node_key: 'fetch', node_type: 'python', status: 'success' as 'running' | 'success' | 'failed', attempt: 1, iteration_index: null as number | null, sub_run_id: null as string | null, inputs: { payload: { text: 'hi' } }, outputs: { answer: 'hi' }, error: null, duration_ms: 42, tokens: null, meta: {} }],
    process_incomplete: false, process_reasons: [] as ('record_limit' | 'byte_limit' | 'recorder_error')[], result_omitted: false,
    projection_issues: [] as { kind: 'text_truncated' | 'payload_omitted' | 'non_json_value'; path: string[] }[],
  }
}
export function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (error: unknown) => void
  const promise = new Promise<T>((yes, no) => { resolve = yes; reject = no })
  void promise.catch(() => {}) // Observer keeps unconsumed RED-stage doubles from becoming unhandled rejections.
  return { promise, resolve, reject }
}

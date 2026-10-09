import type { FieldDefDTO, WorkflowDefinitionV2DTO } from './v2Model'

export type DebugJson = null | boolean | number | string | DebugJson[] | { [key: string]: DebugJson }
export interface DebugBinding { path: string[]; value: DebugJson }
export interface DebugContext {
  iteration_index?: number
  iteration_item?: DebugJson
  history?: { role: 'user' | 'assistant'; content: string }[]
}
export interface DebugExecuteRequest { definition: WorkflowDefinitionV2DTO; definition_hash: string; bindings: DebugBinding[]; context: DebugContext }
export interface DebugRequirement {
  path: string[]
  binding_path: string[] | null
  type: string
  fields: FieldDefDTO[] | null
  required: boolean
  source: 'binding' | 'definition' | 'host' | 'generated' | 'context'
  uses: string[][]
  has_default: boolean
  default: DebugJson
}
export interface DebugPrepareResponse {
  definition: WorkflowDefinitionV2DTO
  definition_hash: string
  base_version: number
  node_key: string
  node_type: string
  requirements: DebugRequirement[]
  loop_context: { loop_key: string; mode: 'foreach' | 'while'; index_default: 0; item_required: boolean } | null
  warnings: { code: string; field: string; message: string }[]
  limits: { timeout_seconds: number; request_bytes: number; process_nodes: number; process_bytes: number; result_bytes: number }
}
export interface DebugRunView {
  run_id: string; workflow_id: string; root_run_id: string; parent_run_id: string | null; parent_node_key: string | null
  kind: 'task' | 'chat'; mode: 'single_node'; base_version: number; status: 'running' | 'success' | 'failed'; duration_ms: number | null; error: string | null
}
export interface DebugNodeView {
  run_id: string; execution_id: string; node_key: string; node_type: string; status: 'running' | 'success' | 'failed'
  attempt: number; iteration_index: number | null; sub_run_id: string | null; inputs: Record<string, DebugJson> | null
  outputs: Record<string, DebugJson> | null; error: string | null; duration_ms: number | null; tokens: Record<string, number> | null; meta: Record<string, DebugJson> | null
}
export interface DebugResult {
  run_id: string; workflow_id: string; node_key: string; node_type: string; mode: 'single_node'; definition_source: 'temporary_draft'
  base_version: number; definition_hash: string; status: 'success' | 'failed'; failure_reason: 'EXECUTION_FAILED' | 'TIMEOUT' | null
  outputs: Record<string, DebugJson> | null; diagnostic_outputs: Record<string, DebugJson> | null; error: string | null; duration_ms: number
  runs: DebugRunView[]; nodes: DebugNodeView[]; process_incomplete: boolean; process_reasons: ('record_limit' | 'byte_limit' | 'recorder_error')[]
  result_omitted: boolean; projection_issues: { kind: 'text_truncated' | 'payload_omitted' | 'non_json_value'; path: string[] }[]
}

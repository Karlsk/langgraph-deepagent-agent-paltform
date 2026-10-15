/**
 * Workflow API 模块：对接后端 workflow 资源（GET /workflows 列表、GET /workflows/{id}
 * 详情、PUT /workflows/{id} 全量注册、DELETE /workflows/{id} 删除、
 * POST /workflows/{id}/tasks 执行及发布、版本历史）。
 *
 * 约定：
 * - 响应信封 {code, message, data} 已由 request.ts 拦截器解包，本模块函数
 *   返回值即 data 载荷；
 * - 行字段一律 snake_case（与后端 WorkflowDefinition / ExecutionLog Pydantic
 *   schema 对齐）；
 * - task 端点可能长时间运行，timeout 透传 600s（10 分钟）。
 */
import type { NodeDescriptorCollectionDTO } from '@/workflow/nodeDescriptors'
import { AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { getUserToken } from '@/utils/authStorage'
import { parseSnippetJson, type SnippetDocumentDTO, type SnippetBindingDTO, type SnippetExportResponseDTO, type SnippetPrepareResponseDTO } from '@/workflow/v2Snippet'
import type { DebugExecuteRequest, DebugPrepareResponse, DebugResult } from '@/workflow/v2NodeDebug'
import { del, get, post, put } from '@/utils/request'
import { sseFetch } from '@/utils/sse'
import type { StreamEvent } from '@/types'
import type { VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import type { WorkflowVersionContractDTO } from '@/workflow/versionContract'
import type { VariableCandidatesDTO, WorkflowPreviewRequestDTO } from '@/workflow/variableCandidates'
export type { WorkflowPreviewRequestDTO } from '@/workflow/variableCandidates'

export interface WorkflowSummary {
  workflow_id: string
  node_count: number
  entry_point: string
  description?: string
  kind?: 'task' | 'chat'
  name?: string
  version?: number
  status?: 'draft' | 'published'
}

export interface StateFieldDTO {
  type: string
  default?: unknown
  description?: string
  reducer?: 'add' | 'last' | null
}

/** S18 节点类型白名单的前端镜像（安全边界在后端，此处仅用于编排体验与预校验）。 */
export type WorkflowNodeType = 'llm' | 'http' | 'python' | 'subworkflow' | 'react' | 'loop' | 'output'

export interface NodeDTO {
  name: string
  type: WorkflowNodeType
  config: Record<string, unknown>
}

export interface EdgeDTO {
  source: string
  target: string
  condition?: string | null
}

export interface UiLayoutDTO {
  nodes?: Record<string, { x: number; y: number }>
}

export interface WorkflowDefinitionDTO {
  workflow_id: string
  entry_point: string
  nodes: NodeDTO[]
  edges: EdgeDTO[]
  state_schema: Record<string, StateFieldDTO>
  ui_layout?: UiLayoutDTO
}

export interface ExecutionLogView {
  node_name: string
  node_type: string
  timestamp: string
  input_data: unknown
  output_data: unknown
  execution_time_ms: number
  error: string | null
}

export interface WorkflowCapabilities {
  can_edit: boolean
}

export function listWorkflows(): Promise<WorkflowSummary[]> {
  return get<WorkflowSummary[]>('/workflows')
}

export function getWorkflow(
  id: string,
  format: 'json' | 'yaml' = 'json',
): Promise<WorkflowDefinitionDTO | WorkflowDefinitionV2DTO | { yaml_text: string }> {
  return get<WorkflowDefinitionDTO | WorkflowDefinitionV2DTO | { yaml_text: string }>('/workflows/' + id, {
    params: { format },
  })
}

export function getWorkflowCapabilities(): Promise<WorkflowCapabilities> {
  return get<WorkflowCapabilities>('/workflows/capabilities')
}

export function saveWorkflow(
  id: string,
  definition: WorkflowDefinitionDTO | WorkflowDefinitionV2DTO,
): Promise<WorkflowDefinitionDTO | WorkflowDefinitionV2DTO> {
  return put<WorkflowDefinitionDTO | WorkflowDefinitionV2DTO>('/workflows/' + id, definition)
}

export interface WorkflowValidationPreview {
  definition: WorkflowDefinitionV2DTO
  catalog: VariableCatalogDTO
  warnings: unknown[]
  candidates?: VariableCandidatesDTO
}

export function validateWorkflow(request: WorkflowPreviewRequestDTO): Promise<WorkflowValidationPreview> {
  return post<WorkflowValidationPreview>('/workflows/validate', request)
}

export function deleteWorkflow(id: string): Promise<{ result: null; metadata: Record<string, unknown> }> {
  return del<{ result: null; metadata: Record<string, unknown> }>('/workflows/' + id)
}

export interface WorkflowTaskResult {
  outputs: Record<string, unknown>
  /** outputs 的 JSON 文本形态，供直接展示/透传的消费方使用。 */
  output_json: string
  run_id: string
  workflow_version: number
  duration_ms: number
}

export function runTask(id: string, inputs: Record<string, unknown>): Promise<WorkflowTaskResult> {
  return post(`/workflows/${encodeURIComponent(id)}/tasks`, inputs, { timeout: 600000 })
}

export interface TaskStreamUpdatesResponse {
  events: StreamEvent[]
  status: 'running' | 'done' | 'error'
  next_cursor: number
  replay_state: 'pending' | 'complete' | 'incomplete'
  replay_incomplete: boolean
  run_id: string | null
}

export function streamTask(
  id: string, inputs: Record<string, unknown>, onFrame: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  return sseFetch({
    url: `/api/v1/workflows/${encodeURIComponent(id)}/tasks/stream`, body: inputs, signal,
    onEvent: data => onFrame(JSON.parse(data) as StreamEvent),
  })
}

export function fetchTaskStreamUpdates(id: string, taskId: string, cursor: number): Promise<TaskStreamUpdatesResponse> {
  return get<TaskStreamUpdatesResponse>(`/workflows/${encodeURIComponent(id)}/tasks/updates`, {
    params: { task_id: taskId, cursor },
  })
}

export interface WorkflowPublishResult { version: number; published_at: string; no_change?: boolean }
export function publishWorkflow(id: string, comment?: string): Promise<WorkflowPublishResult> {
  return post(`/workflows/${encodeURIComponent(id)}/publish`, comment === undefined ? undefined : { comment })
}

export interface WorkflowRunTreeRow {
  run_id: string
  workflow_id: string
  workflow_version: number
  parent_run_id: string | null
  parent_node_key: string | null
  status: 'running' | 'success' | 'failed'
}
export function getWorkflowRunTree(id: string, rootRunId: string): Promise<WorkflowRunTreeRow[]> {
  return get(`/workflows/${encodeURIComponent(id)}/runs`, { params: { root_run_id: rootRunId } })
}

export interface WorkflowRunSummary {
  id: number
  workflow_id: string
  run_id: string
  status: 'running' | 'success' | 'failed'
  duration_ms: number
  node_count: number
  error_message: string | null
  created_by: string | null
  created_at: string
  /** 运行树字段：根/父运行、触发方式与版本快照（spec-p3 审计列）。 */
  root_run_id?: string | null
  parent_run_id?: string | null
  parent_node_key?: string | null
  session_id?: string | null
  trace_id?: string | null
  workflow_version?: number
  kind?: 'task' | 'chat'
  mode?: 'debug' | 'release' | 'single_node'
  trigger?: 'api' | 'chat' | 'subworkflow'
}

export interface WorkflowNodeAudit {
  id: number
  run_id: string
  node_key: string
  node_type: string
  status: 'running' | 'success' | 'failed'
  iteration_index: number | null
  sub_run_id: string | null
  attempt?: number
  inputs?: Record<string, unknown>
  outputs?: Record<string, unknown>
  error?: string | null
  span_id?: string | null
  started_at?: string | null
  finished_at?: string | null
  duration_ms?: number | null
  tokens?: Record<string, unknown> | null
  meta?: Record<string, unknown>
}

export interface WorkflowRunDetail extends WorkflowRunSummary {
  nodes?: WorkflowNodeAudit[]
  input_data: Record<string, unknown>
  output_data: Record<string, unknown>
  /** output_data 的 JSON 文本形态。 */
  output_json: string
  execution_logs: ExecutionLogView[]
  definition_snapshot?: string | null
}

/** 运行日志筛选：任一条件生效即为受支持的查询形态（不再返回弃用响应头）。 */
export interface WorkflowRunListQuery {
  page?: number
  pageSize?: number
  status?: 'running' | 'success' | 'failed'
  q?: string
  startTime?: string
  endTime?: string
}

export function listWorkflowRuns(
  workflowId: string,
  query: WorkflowRunListQuery = {},
): Promise<import('@/types').PageResult<WorkflowRunSummary>> {
  return get<import('@/types').PageResult<WorkflowRunSummary>>(
    `/workflows/${encodeURIComponent(workflowId)}/runs`,
    {
      params: {
        page: query.page,
        pageSize: query.pageSize,
        status: query.status,
        q: query.q,
        start_time: query.startTime,
        end_time: query.endTime,
      },
    },
  )
}

export function getWorkflowRun(workflowId: string, runId: string): Promise<WorkflowRunDetail> {
  return get<WorkflowRunDetail>(
    `/workflows/${encodeURIComponent(workflowId)}/runs/${encodeURIComponent(runId)}`,
  )
}

/** 监测序列：按 UTC 自然日对齐，无流量的日期由后端补零，前端无需填充。 */
export interface WorkflowStatistics {
  workflow_id: string
  days: number
  labels: string[]
  runs: number[]
  active_users: number[]
  token_cost: number[]
  avg_runs_per_user: number[]
  totals: {
    runs: number
    active_users: number
    token_cost: number
    avg_runs_per_user: number
  }
}

export function getWorkflowStatistics(workflowId: string, days = 7): Promise<WorkflowStatistics> {
  return get<WorkflowStatistics>(`/workflows/${encodeURIComponent(workflowId)}/statistics`, {
    params: { days },
  })
}

export function getWorkflowCatalog(id: string): Promise<VariableCatalogDTO> {
  return get<VariableCatalogDTO>(`/workflows/${encodeURIComponent(id)}/catalog`)
}

export interface WorkflowVersionSummary {
  version: number
  kind: 'task' | 'chat'
  status: 'draft' | 'published'
  created_at: string
  comment: string | null
}
export function listWorkflowVersions(id: string, page = 1, pageSize = 20): Promise<import('@/types').PageResult<WorkflowVersionSummary>> {
  return get(`/workflows/${encodeURIComponent(id)}/versions`, { params: { page, pageSize } })
}

export function getWorkflowVersionContract(id: string, version: number): Promise<WorkflowVersionContractDTO> {
  return get(`/workflows/${encodeURIComponent(id)}/versions/${version}/contract`)
}



/** Temporary snapshots never go through the definition save/preflight endpoints. */
export function prepareNodeDebug(id: string, key: string, definition: WorkflowDefinitionV2DTO, signal?: AbortSignal): Promise<DebugPrepareResponse> {
  return post(`/workflows/${encodeURIComponent(id)}/nodes/${encodeURIComponent(key)}/debug/prepare`, { definition }, { signal, allowAuthReplay: false })
}

export function executeNodeDebug(id: string, key: string, request: DebugExecuteRequest, timeoutSeconds: number, signal?: AbortSignal): Promise<DebugResult> {
  return post(`/workflows/${encodeURIComponent(id)}/nodes/${encodeURIComponent(key)}/debug`, request, { timeout: (timeoutSeconds + 15) * 1000, signal, allowAuthReplay: false })
}

/** Read-only snippet requests never replay authentication or normalize unsafe raw JSON. */
function snippetRequestConfig(signal?: AbortSignal) {
  const token = getUserToken()
  return { signal, allowAuthReplay: false, authReplayMessage: '认证已过期，请重新登录后重新预览片段。', isCurrent: () => getUserToken() === token,
    transformResponse: [function(this: InternalAxiosRequestConfig, data: unknown) {
      if (signal?.aborted || getUserToken() !== token || typeof data !== 'string') return data
      try { return parseSnippetJson(data) }
      catch (reason) { throw AxiosError.from(reason, AxiosError.ERR_BAD_RESPONSE, this) }
    }] }
}

export function exportWorkflowSnippet(workflowId: string, definition: WorkflowDefinitionV2DTO, nodeKeys: string[], signal?: AbortSignal): Promise<SnippetExportResponseDTO> {
  return post<SnippetExportResponseDTO>('/workflows/' + workflowId + '/snippet', { definition, node_keys: nodeKeys }, snippetRequestConfig(signal))
}

export function prepareWorkflowSnippet(workflowId: string, definition: WorkflowDefinitionV2DTO, snippet: SnippetDocumentDTO, bindings: SnippetBindingDTO[], signal?: AbortSignal): Promise<SnippetPrepareResponseDTO> {
  return post<SnippetPrepareResponseDTO>('/workflows/' + workflowId + '/snippet/prepare', { definition, snippet, bindings }, snippetRequestConfig(signal))
}

/** Authenticated static semantics; request.ts unwraps the host envelope. */
export function listNodeDescriptors(): Promise<NodeDescriptorCollectionDTO> {
  return get<NodeDescriptorCollectionDTO>('/workflows/node-types')
}

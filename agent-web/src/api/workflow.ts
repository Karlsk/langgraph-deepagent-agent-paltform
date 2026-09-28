/**
 * Workflow API 模块：对接后端 workflow 资源（GET /workflows 列表、GET /workflows/{id}
 * 详情、PUT /workflows/{id} 全量注册、DELETE /workflows/{id} 删除、
 * POST /workflows/{id}/execute 执行）。
 *
 * 约定：
 * - 响应信封 {code, message, data} 已由 request.ts 拦截器解包，本模块函数
 *   返回值即 data 载荷；
 * - 行字段一律 snake_case（与后端 WorkflowDefinition / ExecutionLog Pydantic
 *   schema 对齐）；
 * - execute 端点可能长时间运行，timeout 透传 600s（10 分钟）。
 */
import { del, get, post, put } from '@/utils/request'
import type { VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'

export interface WorkflowSummary {
  workflow_id: string
  node_count: number
  entry_point: string
  description?: string
  kind?: 'task' | 'chat'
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
export type WorkflowNodeType = 'llm' | 'http' | 'python' | 'subworkflow' | 'react' | 'loop'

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

export interface WorkflowExecuteResult {
  metadata: Record<string, unknown> & { execution_logs?: ExecutionLogView[] }
  [key: string]: unknown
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
}

export function validateWorkflow(definition: WorkflowDefinitionV2DTO): Promise<WorkflowValidationPreview> {
  return post<WorkflowValidationPreview>('/workflows/validate', definition)
}

export function deleteWorkflow(id: string): Promise<{ result: null; metadata: Record<string, unknown> }> {
  return del<{ result: null; metadata: Record<string, unknown> }>('/workflows/' + id)
}

export function executeWorkflow(
  id: string,
  input: Record<string, unknown>,
): Promise<WorkflowExecuteResult> {
  return post<WorkflowExecuteResult>('/workflows/' + id + '/execute', { input }, { timeout: 600000 })
}

export interface WorkflowRunSummary {
  id: number
  workflow_id: string
  run_id: string
  status: 'success' | 'failed'
  duration_ms: number
  node_count: number
  error_message: string | null
  created_by: string | null
  created_at: string
}

export interface WorkflowRunDetail extends WorkflowRunSummary {
  input_data: Record<string, unknown>
  output_data: Record<string, unknown>
  execution_logs: ExecutionLogView[]
}

export function listWorkflowRuns(
  workflowId: string,
  query: { page?: number; pageSize?: number } = {},
): Promise<import('@/types').PageResult<WorkflowRunSummary>> {
  return get<import('@/types').PageResult<WorkflowRunSummary>>(
    `/workflows/${encodeURIComponent(workflowId)}/runs`,
    { params: { page: query.page, pageSize: query.pageSize } },
  )
}

export function getWorkflowRun(workflowId: string, runId: string): Promise<WorkflowRunDetail> {
  return get<WorkflowRunDetail>(
    `/workflows/${encodeURIComponent(workflowId)}/runs/${encodeURIComponent(runId)}`,
  )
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

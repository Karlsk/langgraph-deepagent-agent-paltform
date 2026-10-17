/**
 * Provider / Model API 模块：对接后端 provider 资源（POST/GET/PATCH/DELETE
 * /providers、/providers/{name}/models、/providers/{name}/test）。
 *
 * 约定（与 assets.ts 一致）：
 * - 响应信封 {code, message, data} 已由 request.ts 拦截器解包，本模块函数
 *   返回值即 data 载荷；
 * - 全量列表端点（GET /providers）返回裸数组；分页端点（GET /providers/page）
 *   返回 PageResult<ProviderRowWithMeta>（行含 provider + model_count + health）；
 * - 行字段一律 snake_case（与 ProviderRead / ModelConfigRead / ProviderHealthRead
 *   后端 Pydantic schema 对齐），仅 PageResult 的 pageSize 保持驼峰（后端别名）；
 * - token 注入与响应解包由现有 request.ts 拦截器处理；isCurrent 仅控制
 *   本地响应、错误通知及认证重放归属，不进入 HTTP 参数或 payload。
 */
import { del, get, patch, post } from '@/utils/request'
import type { PageQuery, PageResult } from '@/types'

/** 后端 Provider 资源类型枚举（与 SQLModel Provider.type 字段对齐） */
export type ProviderType =
  | 'OPENAI'
  | 'ANTHROPIC'
  | 'OLLAMA'
  | 'OPENAI_COMPATIBLE'

/** 提供商行（对应后端 ProviderRead，auth_config 物理剔除仅返回脱敏值 api_key_masked） */
export interface ProviderRow {
  id: number
  name: string
  type: ProviderType
  base_url: string
  api_key_masked: string
  enabled: boolean
  created_by: string | null
  created_at: string | null
  updated_at: string | null
}

/** 健康快照（对应后端 ProviderHealthRead；缺失时 status 默认 UNKNOWN） */
export interface ProviderHealthSnapshot {
  status: 'UP' | 'DOWN' | 'DEGRADED' | 'UNKNOWN'
  last_check_at: string | null
  last_success_at: string | null
  fail_count: number
  latency_ms: number | null
  error_message: string | null
}

/** 分页行（对应后端 ProviderRowWithMeta = provider + model_count + health） */
export interface ProviderRowWithMeta {
  provider: ProviderRow
  model_count: number
  health: ProviderHealthSnapshot
}

/** 模型配置行（对应后端 ModelConfigRead；ref 形如 "<provider_name>/<model_name>"） */
export interface ModelConfigRow {
  id: number
  provider_name: string
  name: string
  model_id: string
  ref: string
  context_size: number | null
  extra_params: Record<string, unknown>
  enabled: boolean
  created_by: string | null
  created_at: string | null
  updated_at: string | null
}

/** 连通性探测结果（对应后端 ConnectionTestResult；不持久化在响应里，由 /test 即时返回） */
export interface ConnectionTestResult {
  status: 'UP' | 'DOWN' | 'DEGRADED'
  latency_ms: number | null
  error_message: string | null
}

/** 创建 Provider 的请求载荷（对应后端 ProviderCreate） */
export interface ProviderCreatePayload {
  name: string
  type: ProviderType
  base_url?: string | null
  /**
   * 非 OLLAMA 必填：含 api_key。编辑时省略该键表示保留原值；
   * 显式传 { api_key: '' } 视为清空（仅 OLLAMA 合法）。
   */
  auth_config?: { api_key?: string } | null
  enabled?: boolean
}

/** 创建 Model 的请求载荷（对应后端 ModelConfigCreate） */
export interface ModelConfigCreatePayload {
  name: string
  model_id: string
  context_size?: number | null
  extra_params?: Record<string, unknown>
  enabled?: boolean
}

/** 把 PageQuery 透传为后端查询参数（page / pageSize / keyword） */
function toParams(query: PageQuery): Record<string, unknown> {
  return { page: query.page, pageSize: query.pageSize, keyword: query.keyword }
}

/** Preserve calls without a local owner; never add this callback to wire data. */
function requestContext(isCurrent?: () => boolean): [] | [{ isCurrent: () => boolean }] {
  return isCurrent ? [{ isCurrent }] : []
}

// ---------------------------------------------------------------------------
// Providers
// ---------------------------------------------------------------------------

/** 全量列表：GET /providers */
export function listProviders(): Promise<ProviderRow[]> {
  return get<ProviderRow[]>('/providers')
}

/** 分页列表：GET /providers/page — 行附 model_count + health */
export function listProvidersPage(
  query: PageQuery = {},
  isCurrent?: () => boolean,
): Promise<PageResult<ProviderRowWithMeta>> {
  return get<PageResult<ProviderRowWithMeta>>('/providers/page', {
    params: toParams(query),
    ...(isCurrent ? { isCurrent } : {}),
  })
}

/** 详情：GET /providers/{name} */
export function getProvider(name: string): Promise<ProviderRow> {
  return get<ProviderRow>(`/providers/${encodeURIComponent(name)}`)
}

/** 创建：POST /providers — 201，api_key 物理脱敏仅返回 api_key_masked */
export function createProvider(
  payload: ProviderCreatePayload,
  isCurrent?: () => boolean,
): Promise<ProviderRow> {
  return post<ProviderRow>('/providers', payload, ...requestContext(isCurrent))
}

/** 局部更新：PATCH /providers/{name} — auth_config 省略表示保留原值；name 不可改 */
export function updateProvider(
  name: string,
  payload: Partial<Omit<ProviderCreatePayload, 'name'>>,
  isCurrent?: () => boolean,
): Promise<ProviderRow> {
  return patch<ProviderRow>(`/providers/${encodeURIComponent(name)}`, payload, ...requestContext(isCurrent))
}

/** 软删：DELETE /providers/{name} — default 保护 / 被引用时 422 */
export function deleteProvider(
  name: string,
  isCurrent?: () => boolean,
): Promise<null> {
  return del<null>(`/providers/${encodeURIComponent(name)}`, ...requestContext(isCurrent))
}

/** 按需连通性探测：POST /providers/{name}/test — disabled 时 422 */
export function testProviderConnection(
  name: string,
  isCurrent?: () => boolean,
): Promise<ConnectionTestResult> {
  const url = `/providers/${encodeURIComponent(name)}/test`
  return isCurrent ? post<ConnectionTestResult>(url, undefined, { isCurrent }) : post<ConnectionTestResult>(url)
}

/** 上游 /models 条目投影（对应后端 RemoteModelInfo）；ANTHROPIC 端点直接 422 不返回 */
export interface RemoteModelInfo {
  id: string
  owned_by: string | null
  raw: Record<string, unknown>
}

/** 从上游发现模型：POST /providers/{name}/discover-models — ANTHROPIC / 上游失败 422/502 */
export function discoverProviderModels(
  name: string,
  isCurrent?: () => boolean,
): Promise<RemoteModelInfo[]> {
  const url = `/providers/${encodeURIComponent(name)}/discover-models`
  return isCurrent ? post<RemoteModelInfo[]>(url, undefined, { isCurrent }) : post<RemoteModelInfo[]>(url)
}

// ---------------------------------------------------------------------------
// Model configs (nested under providers)
// ---------------------------------------------------------------------------

/** 模型清单：GET /providers/{name}/models */
export function listProviderModels(
  name: string,
  isCurrent?: () => boolean,
): Promise<ModelConfigRow[]> {
  return get<ModelConfigRow[]>(
    `/providers/${encodeURIComponent(name)}/models`,
    ...requestContext(isCurrent),
  )
}

/**
 * 全量模型下拉选项：聚合所有 enabled provider 的 models（SubAgent model 字段来源）。
 *
 * 实现：
 * 1. `listProviders()` 拉全量 provider（不分页），过滤 `enabled=true`；
 * 2. 并行 `listProviderModels(providerName)` 拉每个 provider 的 model 列表；
 * 3. `flat()` 合并；任一 provider 拉取失败降级为空数组，不阻塞其他 provider；
 * 4. 返回数组按 `ref` 升序（去重交给调用方处理）。
 *
 * 之所以不在后端做：当前后端无 /models 跨 provider 聚合端点；改为并行
 * GET /providers/{name}/models（N+1）后端实测 ~80ms（3-5 provider 时），
 * 在弹窗打开时一次性拉取体验可接受。
 */
export async function listAllProviderModels(): Promise<ModelConfigRow[]> {
  const providers = await listProviders()
  const enabled = providers.filter((p) => p.enabled)
  const perProvider = await Promise.all(
    enabled.map((p) => listProviderModels(p.name).catch(() => [] as ModelConfigRow[])),
  )
  return perProvider
    .flat()
    .slice()
    .sort((left, right) => left.ref.localeCompare(right.ref))
}

/** 创建模型：POST /providers/{name}/models — 201 */
export function createProviderModel(
  name: string,
  payload: ModelConfigCreatePayload,
  isCurrent?: () => boolean,
): Promise<ModelConfigRow> {
  return post<ModelConfigRow>(
    `/providers/${encodeURIComponent(name)}/models`,
    payload,
    ...requestContext(isCurrent),
  )
}

/** 局部更新模型：PATCH /providers/{name}/models/{model} */
export function updateProviderModel(
  name: string,
  model: string,
  payload: Partial<ModelConfigCreatePayload>,
  isCurrent?: () => boolean,
): Promise<ModelConfigRow> {
  return patch<ModelConfigRow>(
    `/providers/${encodeURIComponent(name)}/models/${encodeURIComponent(model)}`,
    payload,
    ...requestContext(isCurrent),
  )
}

/** 软删模型：DELETE /providers/{name}/models/{model} — default/default 保护 / 被引用时 422 */
export function deleteProviderModel(
  name: string, model: string,
  isCurrent?: () => boolean,
): Promise<null> {
  return del<null>(
    `/providers/${encodeURIComponent(name)}/models/${encodeURIComponent(model)}`,
    ...requestContext(isCurrent),
  )
}

// ---------------------------------------------------------------------------
// Trash（软删墓碑视图 + 硬删除逃生口）
// ---------------------------------------------------------------------------

/**
 * 回收站 provider 行（对应后端 _provider_trash_read 投影）。
 *
 * 投影物理剔除 auth_config 原始字典，仅暴露 api_key_masked；
 * deleted 恒为 true（trash 端点只返回软删行）。
 */
export interface DeletedProviderRow {
  id: number
  name: string
  type: ProviderType
  base_url: string
  api_key_masked: string
  enabled: boolean
  deleted: true
  created_by: string | null
  created_at: string | null
  /** 软删时间（墓碑行的 updated_at 即最近一次状态变更） */
  updated_at: string | null
}

/** 回收站 model 行：ModelConfigRead 投影 + deleted 墓碑标记 */
export interface DeletedModelConfigRow extends ModelConfigRow {
  deleted: boolean
}

/** 硬删除二次确认头的固定值（与后端 HARD_DELETE_CONFIRM_VALUE 对齐） */
const HARD_DELETE_CONFIRM_HEADER = 'X-Confirm-Hard-Delete'

/** 回收站 provider 全量列表：GET /providers/deleted — 按 updated_at desc */
export function listDeletedProviders(isCurrent?: () => boolean): Promise<DeletedProviderRow[]> {
  return get<DeletedProviderRow[]>('/providers/deleted', ...requestContext(isCurrent))
}

/** 按 name 查回收站行：GET /providers/deleted/{name} — active/未知均 404 */
export function getDeletedProvider(name: string): Promise<DeletedProviderRow> {
  return get<DeletedProviderRow>(`/providers/deleted/${encodeURIComponent(name)}`)
}

/** 回收站 provider 下的 model 清单：GET /providers/deleted/{name}/models（含 deleted 标记） */
export function listDeletedProviderModels(
  name: string,
  isCurrent?: () => boolean,
): Promise<DeletedModelConfigRow[]> {
  return get<DeletedModelConfigRow[]>(
    `/providers/deleted/${encodeURIComponent(name)}/models`,
    ...requestContext(isCurrent),
  )
}

/**
 * 硬删 provider 逃生口：DELETE /providers/{name}?hard=true。
 *
 * 必须携带 X-Confirm-Hard-Delete: true 头（缺失时后端 422）；
 * 成功响应 data 为 null（与软删一致），不可逆操作由调用方负责二次确认。
 */
export function hardDeleteProvider(
  name: string,
  isCurrent?: () => boolean,
): Promise<null> {
  return del<null>(`/providers/${encodeURIComponent(name)}`, {
    ...(isCurrent ? { isCurrent } : {}),
    params: { hard: true },
    headers: { [HARD_DELETE_CONFIRM_HEADER]: 'true' },
  })
}

/** 硬删 model 逃生口：DELETE /providers/{name}/models/{model}?hard=true（同样需要确认头） */
export function hardDeleteProviderModel(
  name: string,
  model: string,
  isCurrent?: () => boolean,
): Promise<null> {
  return del<null>(
    `/providers/${encodeURIComponent(name)}/models/${encodeURIComponent(model)}`,
    { ...(isCurrent ? { isCurrent } : {}), params: { hard: true }, headers: { [HARD_DELETE_CONFIRM_HEADER]: 'true' } },
  )
}
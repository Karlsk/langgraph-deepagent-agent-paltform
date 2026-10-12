/** DSL v2 wire shapes. Keep the document intact; canvas projections are disposable. */
export type FieldTypeDTO = 'str' | 'int' | 'float' | 'bool' | 'json' | 'list' | 'object'

export interface FieldDefDTO {
  key: string
  type: FieldTypeDTO
  required: boolean
  default?: unknown | null
  description: string
  fields?: FieldDefDTO[] | null
}

export interface SecretRefDTO { env?: string | null; provider?: string | null }
export interface StateVarDTO { type: FieldTypeDTO; default: unknown | null; reducer: 'add' | 'last' }
export interface MemoryConfigDTO { enabled: boolean; strategy: 'full' | 'window'; window: number | null }
export interface IoPositionDTO { x: number; y: number }
export interface CanvasCommentDTO { id: string; x: number; y: number; width: number; height: number; text: string }
/** 输出节点的一个字段草稿；type 不落库，永远由 ref 推导（见 v2Catalog.resolveRefType）。 */
export interface OutputFieldDraftDTO { key: string; ref: string[] | null; description: string }
/** source = 绑定的终端节点 key；null 表示尚未连线的悬空输出节点。 */
export interface OutputNodeDTO { id: string; source: string | null; x: number; y: number; fields: OutputFieldDraftDTO[] }
export interface FeaturesConfigDTO {
  memory: MemoryConfigDTO | null
  streaming: boolean
  timeout: number
  allow_private_networks: boolean
}

export type ConditionOpDTO = 'eq' | 'ne' | 'contains' | 'not_contains' | 'gt' | 'ge' | 'lt' | 'le' | 'is_empty' | 'not_empty' | 'truthy' | 'in' | 'not_in'
export interface ConditionTreeDTO { op: ConditionOpDTO; left: unknown; right: unknown | null }
export interface EdgeV2DTO { source: string; target: string; condition: ConditionTreeDTO | null; label: string | null }
export interface NodeV2DTO {
  key: string
  type: string
  name: string
  inputs: Record<string, unknown>
  config: Record<string, unknown>
  outputs: FieldDefDTO[]
  is_answer: boolean
}
export interface WorkflowDefinitionV2DTO {
  schema_version: '2'
  workflow_id: string
  kind: 'chat' | 'task'
  name: string
  description: string
  status: 'draft' | 'published'
  entry_point: string
  version: number
  inputs: FieldDefDTO[]
  outputs: FieldDefDTO[]
  features: FeaturesConfigDTO
  config: Record<string, unknown>
  secrets: Record<string, SecretRefDTO>
  state: Record<string, StateVarDTO>
  max_cycles: number
  nodes: NodeV2DTO[]
  edges: EdgeV2DTO[]
  ui_layout: Record<string, unknown> & {
    nodes?: Record<string, { x: number; y: number; [key: string]: unknown }>
    pseudo?: { input?: IoPositionDTO }
    comments?: CanvasCommentDTO[]
    outputs?: OutputNodeDTO[]
  }
}

export interface CatalogEntryDTO { path: string[]; type: string; description: string }
export interface NodeCatalogDTO {
  key: string
  kind: string
  outputs: CatalogEntryDTO[]
  meta: CatalogEntryDTO[]
  scope: 'global' | 'loop_body'
  loop_key: string | null
}
export interface VariableCatalogDTO {
  sys: CatalogEntryDTO[]
  input: CatalogEntryDTO[]
  config: CatalogEntryDTO[]
  state: CatalogEntryDTO[]
  nodes: Record<string, NodeCatalogDTO>
}

export function cloneV2Value<T>(value: T): T {
  if (value === undefined) return value
  return JSON.parse(JSON.stringify(value)) as T
}

export function cloneWorkflow(definition: WorkflowDefinitionV2DTO): WorkflowDefinitionV2DTO {
  return cloneV2Value(definition)
}

export function createBlankWorkflow(id: string, kind: 'chat' | 'task'): WorkflowDefinitionV2DTO {
  return {
    schema_version: '2', workflow_id: id, kind, name: '', description: '', status: 'draft',
    entry_point: '', version: 1, inputs: [], outputs: [],
    features: { memory: null, streaming: false, timeout: 600, allow_private_networks: true },
    config: {}, secrets: {}, state: {}, max_cycles: 25, nodes: [], edges: [], ui_layout: {},
  }
}

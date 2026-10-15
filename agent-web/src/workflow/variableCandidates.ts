/** Editor-only contracts; no samples, resolved secrets or duplicate scope algorithm. */
import type { FieldTypeDTO, VariableCatalogDTO, WorkflowDefinitionV2DTO } from './v2Model'
import type { NodeDescriptorCollectionDTO } from './nodeDescriptors'
import { catalogEntries } from './v2Catalog'
import { refLabelOf } from './labels'

export interface VariableConsumerDTO {
  node_key: string
  field_path: string[]
  phase: 'input' | 'edge-condition' | 'loop-condition-initial' | 'loop-condition-late'
  binding_mode: 'ref' | 'template'
}
export interface VariableCandidateDTO {
  path: string[]
  label: string
  source: 'input' | 'node' | 'sys' | 'config' | 'meta' | 'state'
  type: FieldTypeDTO
  available: boolean
  reason: string | null
  declaration_path: string[]
}
export interface VariableCandidatesDTO { revision: string; entries: VariableCandidateDTO[] }
export interface WorkflowPreviewRequestDTO {
  definition: WorkflowDefinitionV2DTO
  consumer?: VariableConsumerDTO | null
  accepted_types?: FieldTypeDTO[] | null
}
const FIELD_TYPES = new Set(['str', 'int', 'float', 'bool', 'json', 'list', 'object'])
function record(value: unknown): value is Record<string, unknown> { return value !== null && typeof value === 'object' && !Array.isArray(value) }
function segments(value: unknown): value is string[] { return Array.isArray(value) && value.every(item => typeof item === 'string' && item.length > 0) }
function compatible(types: FieldTypeDTO[], actual: FieldTypeDTO): boolean { return types.includes(actual) || (actual === 'int' && types.includes('float')) }
/** Explain the declared proof result without requiring users to know validator issue codes. */
export function candidateReasonLabel(reason: string | null): string {
  if (!reason) return ''
  const labels: Record<string, string> = {
    REF_TYPE_INCOMPATIBLE: '与当前字段类型不匹配', REF_DOWNSTREAM: '后续节点尚未执行',
    REF_NOT_GUARANTEED: '当前位置不保证已产生该值', REF_SIBLING_INVISIBLE: '其他分支的值在此不可见',
    REF_LOOP_SCOPE: '不在该循环的可见范围', CHECK_BEFORE_FIRST_SCOPE: '首次判断前尚无循环体结果或迭代游标',
    CYCLE_MEMBER_INVISIBLE: '循环外只能读取退出节点的末轮结果', REF_NOT_FOUND: '对应声明不存在',
    REF_DEPTH_EXCEEDED: '未声明该层子字段', JSON_BLACKBOX_PATH: 'JSON 整体值未声明子字段',
    '尚未完成服务端作用域检查': '尚未完成服务端作用域检查',
  }
  return labels[reason] ?? '当前不可用，请刷新候选并查看预检结果'
}
export function isVariableCandidates(value: unknown): value is VariableCandidatesDTO {
  if (!record(value) || typeof value.revision !== 'string' || !/^[a-f0-9]{64}$/.test(value.revision) || !Array.isArray(value.entries)
    || Object.keys(value).some(key => !['revision', 'entries'].includes(key))) return false
  const seen = new Set<string>()
  return value.entries.every(item => {
    if (!record(item) || !segments(item.path) || item.path.length < 2 || !segments(item.declaration_path)
      || typeof item.label !== 'string' || typeof item.type !== 'string' || !FIELD_TYPES.has(item.type)
      || typeof item.available !== 'boolean' || (item.reason !== null && typeof item.reason !== 'string')
      || Object.keys(item).some(key => !['path', 'label', 'source', 'type', 'available', 'reason', 'declaration_path'].includes(key))) return false
    const identity = JSON.stringify(item.path)
    if (seen.has(identity)) return false
    seen.add(identity)
    return item.source === 'node' ? item.path[0] === 'nodes' && item.path[2] === 'outputs'
      : item.source === 'meta' ? item.path[0] === 'nodes' && item.path[2] === 'meta'
        : typeof item.source === 'string' && ['input', 'sys', 'config', 'state'].includes(item.source) && item.path[0] === item.source
  })
}

/** Local declarations can seed editing; node/round availability always awaits the server proof. */
export function provisionalCandidates(
  definition: WorkflowDefinitionV2DTO, descriptors: NodeDescriptorCollectionDTO | null,
  consumer: VariableConsumerDTO | null = null, acceptedTypes?: FieldTypeDTO[] | null, catalog: VariableCatalogDTO | null = null,
): VariableCandidateDTO[] {
  const node = definition.nodes.find(item => item.key === consumer?.node_key)
  const slot = consumer?.field_path[2] === 'inputs' && consumer.field_path.length === 4
    ? descriptors?.node_types.find(item => item.type === node?.type)?.input_slots[consumer.field_path[3] ?? ''] : null
  const slotTypes = slot?.accepted_types ?? [...FIELD_TYPES] as FieldTypeDTO[]
  const outputTypes = acceptedTypes ?? [...FIELD_TYPES] as FieldTypeDTO[]
  return catalogEntries(definition, catalog, descriptors).filter(entry => FIELD_TYPES.has(entry.type)).map(entry => {
    const source = entry.path[0] === 'nodes' ? (entry.path[2] === 'meta' ? 'meta' : 'node') : entry.path[0] as VariableCandidateDTO['source']
    const cursor = entry.path[0] === 'sys' && entry.path[1]?.startsWith('iteration_')
    const type = entry.type as FieldTypeDTO
    const template = consumer?.binding_mode === 'template'
    const typeAllowed = template
      ? (slot?.supports_template !== false && (slotTypes.includes('str') || (slotTypes.length === 1 && slotTypes[0] === 'json')) && outputTypes.includes('str'))
      : slot?.supports_ref !== false && compatible(slotTypes, type) && compatible(outputTypes, type)
    const unproved = source === 'node' || source === 'meta' || cursor
    const reason = unproved ? '尚未完成服务端作用域检查' : !typeAllowed ? 'REF_TYPE_INCOMPATIBLE' : null
    return { path: [...entry.path], label: refLabelOf(definition, entry.path), source, type,
      available: reason === null, reason, declaration_path: [] }
  })
}

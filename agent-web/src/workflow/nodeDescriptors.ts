import { cloneV2Value } from './v2Model'
import type { FieldDefDTO, FieldTypeDTO } from './v2Model'

export interface NodeDescriptorDTO {
  type: string
  revision: string
  config_schema: Record<string, unknown>
  defaults: Record<string, unknown>
  input_slots: Record<string, { accepted_types: FieldTypeDTO[]; required: boolean; supports_ref: boolean; supports_template: boolean; exclusive_with: string[] }>
  inputs_open: boolean
  output_mode: 'fixed' | 'declared' | 'dependency' | 'response-schema'
  default_outputs: FieldDefDTO[]
  capabilities: { debug_supported: boolean; topology: 'ordinary' | 'loop'; side_effects: boolean }
  editor_hints: Record<string, unknown>
}
export interface NodeDescriptorCollectionDTO { revision: string; node_types: NodeDescriptorDTO[] }
export function createNodeDefaults(type: string, descriptor: NodeDescriptorDTO): { config: Record<string, unknown>; inputs: Record<string, unknown>; outputs: FieldDefDTO[] } {
  if (descriptor.type !== type) throw new Error('node_descriptor_type_mismatch')
  const configPlaceholders = isRecord(descriptor.editor_hints.config_placeholders) ? descriptor.editor_hints.config_placeholders : {}
  const inputs = isRecord(descriptor.editor_hints.input_placeholders) ? descriptor.editor_hints.input_placeholders : {}
  // Placeholders initialize required editor fields; they are not model defaults.
  // Preserve the v2 implicit output contract rather than inventing structured results.
  return { config: cloneV2Value({ ...configPlaceholders, ...descriptor.defaults }), inputs: cloneV2Value(inputs), outputs: [] }
}

/** Known controls stay local; configuration and output semantics come from the server. */
export const OUTPUT_MODE_LABELS: Record<NodeDescriptorDTO['output_mode'], string> = {
  fixed: '固定契约', declared: '字段声明', dependency: '所钉子流', 'response-schema': '响应声明',
}
const FIELD_TYPES = new Set(['str', 'int', 'float', 'bool', 'json', 'list', 'object'])
function isRecord(value: unknown): value is Record<string, unknown> { return value !== null && typeof value === 'object' && !Array.isArray(value) }
function isFieldList(value: unknown): boolean {
  return Array.isArray(value) && value.every(item => isRecord(item) && typeof item.key === 'string' && FIELD_TYPES.has(String(item.type))
    && (item.fields === undefined || item.fields === null || isFieldList(item.fields)))
}
export function isNodeDescriptorCollection(value: unknown): value is NodeDescriptorCollectionDTO {
  if (!isRecord(value) || typeof value.revision !== 'string' || !value.revision || !Array.isArray(value.node_types) || !value.node_types.length) return false
  const types = new Set<string>()
  return value.node_types.every(item => {
    if (!isRecord(item) || typeof item.type !== 'string' || !item.type || types.has(item.type)) return false
    types.add(item.type)
    return typeof item.revision === 'string' && !!item.revision && isRecord(item.config_schema) && isRecord(item.defaults)
      && isRecord(item.editor_hints) && typeof item.inputs_open === 'boolean' && isRecord(item.input_slots)
      && Object.values(item.input_slots).every(slot => isRecord(slot) && Array.isArray(slot.accepted_types) && slot.accepted_types.every(type => FIELD_TYPES.has(String(type)))
        && typeof slot.required === 'boolean' && typeof slot.supports_ref === 'boolean' && typeof slot.supports_template === 'boolean'
        && Array.isArray(slot.exclusive_with) && slot.exclusive_with.every(key => typeof key === 'string'))
      && typeof item.output_mode === 'string' && Object.hasOwn(OUTPUT_MODE_LABELS, item.output_mode)
      && isFieldList(item.default_outputs) && isRecord(item.capabilities)
      && typeof item.capabilities.debug_supported === 'boolean' && typeof item.capabilities.side_effects === 'boolean'
      && ['ordinary', 'loop'].includes(String(item.capabilities.topology))
  })
}

/** Current generation contract; model metadata always comes from the server descriptor. */
export function llmGenerationOutputs(config: Record<string, unknown>, descriptors: NodeDescriptorCollectionDTO | null): FieldDefDTO[] | null {
  const descriptor = descriptors?.node_types.find(item => item.type === 'llm')
  if (!descriptor) return null
  const fields = cloneV2Value(descriptor.default_outputs)
  const mode = config.output_mode ?? 'text'
  if (mode === 'text') return fields
  if (mode !== 'structured') return null
  const business = businessFieldView(config, descriptors)
  if (business === null) return null
  return fields.map(field => field.key === 'response'
    ? { key: 'result', type: 'object', required: true, default: null, description: '', fields: cloneV2Value(business) }
    : field)
}
/** Compare FieldDef semantics, including current optional wire omissions. */
export function sameFieldDeclarations(left: FieldDefDTO[], right: FieldDefDTO[]): boolean {
  const canonical = (fields: FieldDefDTO[]): unknown => fields.map(field => ({ key: field.key, type: field.type, required: field.required, default: field.default ?? null, description: field.description, fields: field.fields == null ? null : canonical(field.fields) }))
  return JSON.stringify(canonical(left)) === JSON.stringify(canonical(right))
}
export function isBusinessFieldList(value: unknown): value is FieldDefDTO[] { return isFieldList(value) }

/** Resolve current FieldDef omissions using the authoritative config schema defaults. */
export function businessFieldView(config: Record<string, unknown>, descriptors: NodeDescriptorCollectionDTO | null): FieldDefDTO[] | null {
  const descriptor = descriptors?.node_types.find(item => item.type === 'llm')
  const definitions = descriptor?.config_schema.$defs
  const fieldSchema = isRecord(definitions) ? definitions.FieldDef : undefined
  const properties = isRecord(fieldSchema) && isRecord(fieldSchema.properties) ? fieldSchema.properties : {}
  const defaults = Object.fromEntries(Object.entries(properties).flatMap(([key, value]) => isRecord(value) && Object.hasOwn(value, 'default') ? [[key, value.default]] : []))
  function fields(raw: unknown): FieldDefDTO[] | null {
    if (!Array.isArray(raw)) return null
    const result: FieldDefDTO[] = []
    for (const item of raw) {
      if (!isRecord(item) || typeof item.key !== 'string') return null
      const field = { ...defaults, ...item }
      if (!FIELD_TYPES.has(String(field.type)) || typeof field.required !== 'boolean' || typeof field.description !== 'string') return null
      let children: FieldDefDTO[] | null = null
      if (field.fields != null) { children = fields(field.fields); if (children === null) return null }
      result.push({ ...field, fields: children } as unknown as FieldDefDTO)
    }
    return result
  }
  return fields(config.business_schema ?? [])
}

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

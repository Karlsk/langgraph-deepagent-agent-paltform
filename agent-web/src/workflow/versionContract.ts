import type { FieldDefDTO } from './v2Model'

export interface WorkflowVersionContractDTO {
  workflow_id: string
  version: number
  schema_version: '2'
  kind: 'task' | 'chat'
  status: 'draft' | 'published'
  body_hash: string
  inputs: FieldDefDTO[]
  outputs: FieldDefDTO[]
  descriptor_revision: string
}
const TYPES = new Set(['str', 'int', 'float', 'bool', 'json', 'object', 'list'])
const CONTRACT_KEYS = new Set(['workflow_id', 'version', 'schema_version', 'kind', 'status', 'body_hash', 'inputs', 'outputs', 'descriptor_revision'])
function record(value: unknown): value is Record<string, unknown> { return value !== null && typeof value === 'object' && !Array.isArray(value) }
function finite(value: unknown, ancestors = new Set<object>()): boolean {
  if (value === null || typeof value === 'string' || typeof value === 'boolean') return true
  if (typeof value === 'number') return Number.isFinite(value)
  if (typeof value !== 'object' || ancestors.has(value)) return false
  ancestors.add(value)
  const valid = (Array.isArray(value) || Object.getPrototypeOf(value) === Object.prototype)
    && Object.values(value).every(child => finite(child, ancestors))
  ancestors.delete(value)
  return valid
}
function fields(value: unknown): value is FieldDefDTO[] {
  if (!Array.isArray(value)) return false
  const keys = new Set<string>()
  return value.every(field => {
    if (!record(field) || typeof field.key !== 'string' || !field.key || keys.has(field.key)) return false
    keys.add(field.key)
    return typeof field.type === 'string' && TYPES.has(field.type) && typeof field.required === 'boolean' && typeof field.description === 'string'
      && Object.keys(field).every(key => ['key', 'type', 'required', 'description', 'default', 'fields'].includes(key))
      && (!Object.hasOwn(field, 'default') || finite(field.default))
      && (field.fields == null || field.type === 'object' && fields(field.fields))
  })
}
/** Recheck server/cache identity and the closed current DTO before showing authoritative rows. */
export function isWorkflowVersionContract(value: unknown, workflowId: string, version: number): value is WorkflowVersionContractDTO {
  return record(value) && Object.keys(value).length === CONTRACT_KEYS.size && Object.keys(value).every(key => CONTRACT_KEYS.has(key))
    && value.workflow_id === workflowId && value.version === version && Number.isSafeInteger(version) && version > 0
    && value.schema_version === '2' && (value.kind === 'task' || value.kind === 'chat') && (value.status === 'draft' || value.status === 'published')
    && typeof value.body_hash === 'string' && /^[a-f0-9]{64}$/.test(value.body_hash)
    && typeof value.descriptor_revision === 'string' && /^[a-f0-9]{64}$/.test(value.descriptor_revision)
    && fields(value.inputs) && fields(value.outputs)
}

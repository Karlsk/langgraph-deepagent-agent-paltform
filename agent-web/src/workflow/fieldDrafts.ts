/** Transient editor ownership; none of these records belong to the workflow DSL. */
import type { ComputedRef, InjectionKey } from 'vue'
import type { FieldTypeDTO, WorkflowDefinitionV2DTO } from './v2Model'

export interface DraftOwner { nodeKey: string; fieldPath: string[] }
export interface FieldDraft {
  raw: string
  mode: 'fixed' | 'number' | 'json' | 'text' | 'ref' | 'template'
  error: string | null
  baseValue?: string
  kind?: FieldTypeDTO
}
export interface DraftBlocker { owner: DraftOwner; error: string }
export interface FieldDraftRegistration { setError(error: string | null): void; dispose(): void }
export interface WorkflowFieldDrafts {
  register(owner: DraftOwner): FieldDraftRegistration
  read(owner: DraftOwner): Readonly<FieldDraft> | null
  write(owner: DraftOwner, draft: FieldDraft): void
  clear(owner: DraftOwner): void
  discardField(owner: DraftOwner): void
  discardNode(nodeKey: string): void
  reset(): void
  blockingReasons: ComputedRef<DraftBlocker[]>
}
export interface WorkflowFieldContext {
  nodeKey: ComputedRef<string>
  definition: ComputedRef<WorkflowDefinitionV2DTO | undefined>
}
export const WORKFLOW_FIELD_DRAFTS: InjectionKey<WorkflowFieldDrafts> = Symbol('workflow_field_drafts')
export const WORKFLOW_FIELD_CONTEXT: InjectionKey<WorkflowFieldContext> = Symbol('workflow_field_context')
export function draftOwnerId(owner: DraftOwner): string { return JSON.stringify([owner.nodeKey, owner.fieldPath]) }
export function draftWithin(parent: DraftOwner, child: DraftOwner): boolean {
  return parent.nodeKey === child.nodeKey && parent.fieldPath.every((segment, index) => segment === child.fieldPath[index])
}
export function valueIdentity(value: unknown): string { return JSON.stringify(value) ?? 'undefined' }
export function parseFiniteJson(raw: string): unknown {
  return JSON.parse(raw, (_key: string, value: unknown) => {
    if (typeof value === 'number' && !Number.isFinite(value)) throw new Error('nonfinite_json_number')
    return value
  })
}

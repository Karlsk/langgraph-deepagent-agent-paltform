/** Read-only declarations and authorized persistent audit values. No runtime state reconstruction. */
import type { WorkflowRunDetail } from '@/api/workflow'
import type { NodeDescriptorCollectionDTO } from './nodeDescriptors'
import type { RunInstanceKey } from './runIdentity'
import type { VariableCatalogDTO, WorkflowDefinitionV2DTO } from './v2Model'
import { catalogEntries } from './v2Catalog'
import { refLabelOf } from './labels'

export interface InspectionTarget {
  workflowId: string
  rootRunId: string
  runId: string
  instance: RunInstanceKey | null
}
export interface InspectionSelection { target: InspectionTarget; side: 'inputs' | 'outputs'; path: string[] }
export interface InspectionValue { state: 'recorded' | 'unrecorded' | 'unavailable'; value?: unknown; canCopy: boolean }
export interface DeclarationRow { path: string[]; label: string; type: string; namespace: string; description: string; scopeHint: string }

export function declarationRows(definition: WorkflowDefinitionV2DTO, catalog: VariableCatalogDTO | null, descriptors: NodeDescriptorCollectionDTO | null): DeclarationRow[] {
  return catalogEntries(definition, catalog, descriptors)
    .filter(entry => ['input', 'sys', 'config', 'state', 'nodes'].includes(entry.path[0] ?? ''))
    .map(entry => {
      const node = entry.path[0] === 'nodes' ? entry.path[1] : null
      const owner = node ? catalog?.nodes[node] : null
      const localLoop = node ? definition.nodes.find(item => item.type === 'loop' && Array.isArray(item.config.body) && item.config.body.includes(node)) : null
      const loop = owner?.scope === 'loop_body' ? owner.loop_key : catalog ? null : localLoop?.key
      return { path: [...entry.path], label: refLabelOf(definition, entry.path), type: entry.type,
        namespace: entry.path[0]!, description: entry.description,
        scopeHint: loop ? `循环体 ${loop}；运行可用性未判定` : '已声明；运行可用性未判定' }
    })
}

export function sameInspectionTarget(a: InspectionTarget, b: InspectionTarget): boolean {
  return a.workflowId === b.workflowId && a.rootRunId === b.rootRunId && a.runId === b.runId
    && (a.instance === null ? b.instance === null : b.instance !== null && a.instance.runId === b.instance.runId && a.instance.kind === b.instance.kind && a.instance.id === b.instance.id)
}

/** Undefined collections/missing keys are unknown; a returned field containing null is recorded. */
export function inspectAuditValue(detail: WorkflowRunDetail | null, target: InspectionTarget, selection: InspectionSelection): InspectionValue {
  const unavailable: InspectionValue = { state: 'unavailable', canCopy: false }
  if (!sameInspectionTarget(target, selection.target) || !detail || detail.run_id !== target.runId
    || detail.workflow_id !== target.workflowId || (detail.root_run_id ?? detail.run_id) !== target.rootRunId) return unavailable
  let value: unknown
  if (target.instance) {
    if (target.instance.kind !== 'audit' || target.instance.runId !== target.runId) return unavailable
    const node = detail.nodes?.find(row => row.run_id === target.runId && String(row.id) === target.instance!.id)
    if (!node) return unavailable
    value = node[selection.side]
  } else value = selection.side === 'inputs' ? detail.input_data : detail.output_data
  if (value === null || value === undefined) return { state: 'unrecorded', canCopy: false }
  for (const segment of selection.path) {
    if (value === null || typeof value !== 'object' || !Object.prototype.hasOwnProperty.call(value, segment)) return { state: 'unrecorded', canCopy: false }
    value = (value as Record<string, unknown>)[segment]
  }
  return value === undefined ? { state: 'unrecorded', canCopy: false } : { state: 'recorded', value, canCopy: true }
}

import { onScopeDispose, ref, shallowRef } from 'vue'
import { executeNodeDebug, prepareNodeDebug } from '@/api/workflow'
import { cloneV2Value, type WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import type { DebugBinding, DebugContext, DebugPrepareResponse, DebugResult } from '@/workflow/v2NodeDebug'
import { issuesFromV2Error, mapV2Issues, type LocatedV2Issue } from '@/workflow/v2Issues'

/** One panel owns one generation and its entire temporary snapshot. No persistent state. */
export function useNodeDebug() {
  const phase = ref<'idle' | 'preparing' | 'ready' | 'running' | 'finished' | 'not_received'>('idle')
  const prepared = shallowRef<DebugPrepareResponse | null>(null)
  const result = shallowRef<DebugResult | null>(null)
  const fieldIssues = ref<LocatedV2Issue[]>([])
  let generation = 0
  let controller: AbortController | null = null

  function invalidate(): void {
    generation++
    controller?.abort()
    controller = null
    prepared.value = null
    result.value = null
    fieldIssues.value = []
    phase.value = 'idle'
  }
  function issues(error: unknown, definition: WorkflowDefinitionV2DTO): void {
    fieldIssues.value = issuesFromV2Error(error, definition).map(issue => {
      if (!issue.field.startsWith('definition/')) return issue
      const [located] = mapV2Issues([{ ...issue, field: issue.field.slice('definition/'.length) }], definition)
      return { ...located, field: issue.field }
    })
  }
  async function prepare(definition: WorkflowDefinitionV2DTO, key: string): Promise<void> {
    if (phase.value === 'preparing' || phase.value === 'running') return
    invalidate()
    const current = generation
    controller = new AbortController()
    const signal = controller.signal
    const snapshot = cloneV2Value(definition)
    phase.value = 'preparing'
    try {
      const data = await prepareNodeDebug(snapshot.workflow_id, key, snapshot, signal)
      if (current !== generation || signal.aborted) return
      prepared.value = cloneV2Value(data)
      phase.value = 'ready'
    } catch (error) {
      if (current !== generation || signal.aborted) return
      issues(error, snapshot)
      phase.value = 'idle'
    }
  }
  async function execute(bindings: DebugBinding[], context: DebugContext): Promise<void> {
    if (!prepared.value || phase.value === 'running' || phase.value === 'preparing') return
    const current = generation
    controller?.abort()
    controller = new AbortController()
    const signal = controller.signal
    const snapshot = cloneV2Value(prepared.value)
    phase.value = 'running'
    result.value = null
    fieldIssues.value = []
    try {
      const data = await executeNodeDebug(snapshot.definition.workflow_id, snapshot.node_key, {
        definition: snapshot.definition, definition_hash: snapshot.definition_hash, bindings: cloneV2Value(bindings), context: cloneV2Value(context),
      }, snapshot.limits.timeout_seconds, signal)
      if (current !== generation || signal.aborted) return
      result.value = data
      phase.value = 'finished'
    } catch (error) {
      if (current !== generation || signal.aborted) return
      const status = (error as { response?: { status?: number } })?.response?.status
      if (status === 401 || status === 403 || status === 404) {
        prepared.value = null
        phase.value = 'idle'
      } else if ((status && status >= 400 && status < 500) || status === 503) {
        phase.value = 'ready'
      } else {
        phase.value = 'not_received'
      }
      issues(error, snapshot.definition)
    }
  }
  onScopeDispose(invalidate)
  return { phase, prepared, result, fieldIssues, prepare, execute, invalidate }
}

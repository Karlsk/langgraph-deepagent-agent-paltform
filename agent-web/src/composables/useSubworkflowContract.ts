import { computed, onScopeDispose, ref, shallowRef, watch } from 'vue'
import { getWorkflowVersionContract, listWorkflowVersions } from '@/api/workflow'
import { cloneV2Value } from '@/workflow/v2Model'
import { isWorkflowVersionContract, type WorkflowVersionContractDTO } from '@/workflow/versionContract'

interface ContractSource { workflowId: string; version: unknown }
/** Always verify the exact server snapshot; cached successful I/O never bypasses hash validation. */
export function useSubworkflowContract(source: () => ContractSource, refreshRevision: () => number = () => 0) {
  const loading = ref(false), error = ref<string | null>(null)
  const contract = shallowRef<WorkflowVersionContractDTO | null>(null)
  const cache = new Map<string, WorkflowVersionContractDTO>()
  const identity = computed(() => { const request = source(); return JSON.stringify([request.workflowId, typeof request.version, request.version, refreshRevision()]) })
  const successfulIdentity = ref<string | null>(null)
  let generation = 0
  function invalidate(): void { generation++; contract.value = null; successfulIdentity.value = null; loading.value = false; error.value = null }
  watch(identity, invalidate, { flush: 'sync' })
  onScopeDispose(() => { invalidate(); cache.clear() })
  async function refresh(): Promise<void> {
    const { workflowId, version } = source()
    invalidate()
    if (!workflowId) return
    const token = ++generation, started = identity.value
    loading.value = true
    let reason = '快照契约读取失败；原映射与 pin 保留，请重试或选择明确版本。'
    try {
      let selected: number
      if (version === null) {
        const latest = await listWorkflowVersions(workflowId, 1, 1)
        if (token !== generation || started !== identity.value) return
        const first = latest.items[0]
        reason = '最高版本不存在或不是 task；不会跳选较旧版本，请检查目标。'
        if (latest.items.length !== 1 || !first || first.kind !== 'task' || !Number.isSafeInteger(first.version) || first.version <= 0) throw new Error('latest_task_unavailable')
        selected = first.version
      } else {
        reason = 'pin 必须是正整数；原值保留，请修正后重试。'
        if (typeof version !== 'number' || !Number.isSafeInteger(version) || version <= 0) throw new Error('invalid_pin')
        selected = version
      }
      reason = '精确版本契约不可用或校验未通过；原映射与 pin 保留，不回退当前定义。'
      const fresh = await getWorkflowVersionContract(workflowId, selected)
      if (token !== generation || started !== identity.value) return
      if (!isWorkflowVersionContract(fresh, workflowId, selected) || fresh.kind !== 'task') throw new Error('invalid_version_contract')
      const key = JSON.stringify([workflowId, selected, fresh.body_hash])
      const cached = cache.get(key)
      const projection = cached && isWorkflowVersionContract(cached, workflowId, selected)
        && cached.descriptor_revision === fresh.descriptor_revision && JSON.stringify(cached) === JSON.stringify(fresh) ? cached : fresh
      cache.set(key, cloneV2Value(projection))
      if (cache.size > 32) cache.delete(cache.keys().next().value!)
      contract.value = cloneV2Value(projection)
      successfulIdentity.value = started
    } catch {
      if (token === generation && started === identity.value) error.value = reason
    } finally { if (token === generation) loading.value = false }
  }
  const authoritative = computed(() => contract.value !== null && successfulIdentity.value === identity.value && !loading.value && !error.value)
  return { contract, loading, error, authoritative, refresh, invalidate }
}

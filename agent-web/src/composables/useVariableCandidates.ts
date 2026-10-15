import { computed, onScopeDispose, ref, shallowRef, watch } from 'vue'
import { validateWorkflow } from '@/api/workflow'
import { cloneV2Value } from '@/workflow/v2Model'
import { isVariableCandidates, type VariableCandidatesDTO, type WorkflowPreviewRequestDTO } from '@/workflow/variableCandidates'

/** One page/field owns successful projections; changing any request fact invalidates immediately. */
export function useVariableCandidates(source: () => WorkflowPreviewRequestDTO | null, descriptorRevision: () => string | null = () => null) {
  const loading = ref(false)
  const error = ref<string | null>(null)
  const projection = shallowRef<VariableCandidatesDTO | null>(null)
  const identity = computed(() => JSON.stringify([source(), descriptorRevision()]))
  const successfulIdentity = ref<string | null>(null)
  let generation = 0
  function invalidate(): void {
    generation++
    projection.value = null
    successfulIdentity.value = null
    loading.value = false
    error.value = null
  }
  watch(identity, invalidate, { flush: 'sync' })
  onScopeDispose(invalidate)
  async function refresh(): Promise<void> {
    const request = source()
    if (!request?.consumer) { invalidate(); return }
    const started = identity.value
    const token = ++generation
    projection.value = null
    successfulIdentity.value = null
    loading.value = true
    error.value = null
    try {
      const response = await validateWorkflow(cloneV2Value(request))
      if (token !== generation || identity.value !== started) return
      if (!isVariableCandidates(response.candidates)) throw new Error('invalid_variable_candidates')
      projection.value = cloneV2Value(response.candidates)
      successfulIdentity.value = started
    } catch {
      if (token === generation && identity.value === started) error.value = '候选预检未完成；可继续编辑声明变量，节点输出等待服务端证明。'
    } finally {
      if (token === generation) loading.value = false
    }
  }
  const authoritative = computed(() => projection.value !== null && successfulIdentity.value === identity.value && !loading.value && error.value === null)
  return { loading, error, authoritative, refresh, invalidate,
    revision: computed(() => authoritative.value ? projection.value?.revision ?? null : null),
    entries: computed(() => authoritative.value ? projection.value?.entries ?? [] : []) }
}

import { onScopeDispose, ref, watch } from 'vue'
import { listWorkflowVersions, type WorkflowVersionSummary } from '@/api/workflow'

/** One target-scoped read owner for immutable version summaries. */
export function useWorkflowVersions(options: { workflowId: () => string; active: () => boolean; savedVersion: () => number | null }) {
  const items = ref<WorkflowVersionSummary[]>([]), page = ref(1), total = ref(0)
  const loading = ref(false), error = ref(''), requestedPage = ref(1), hasLoaded = ref(false)
  let generation = 0, disposed = false
  let abort: AbortController | null = null, pending: Promise<void> | null = null
  function stop(): void { generation++; abort?.abort(); abort = null; pending = null; loading.value = false }
  function load(next: number): Promise<void> {
    if (disposed || !options.active() || !options.workflowId() || !Number.isInteger(next) || next < 1) return Promise.resolve()
    if (pending && requestedPage.value === next) return pending
    stop()
    const current = generation, id = options.workflowId(), signal = new AbortController()
    abort = signal; requestedPage.value = next; loading.value = true; error.value = ''
    pending = (async () => {
      try {
        const response = await listWorkflowVersions(id, next, 20, signal.signal)
        if (disposed || generation !== current || signal.signal.aborted || options.workflowId() !== id) return
        items.value = response.items; page.value = response.page; total.value = response.total; hasLoaded.value = true
      } catch { if (!disposed && generation === current && !signal.signal.aborted) error.value = `第 ${next} 页请求失败，请重试。` }
      finally { if (!disposed && generation === current) { loading.value = false; pending = null } }
    })()
    return pending
  }
  watch([options.workflowId, options.savedVersion, options.active], ([id, version, active], previous) => {
    const changed = id !== previous?.[0] || version !== previous?.[1]
    if (changed) { stop(); items.value = []; page.value = 1; total.value = 0; requestedPage.value = 1; error.value = ''; hasLoaded.value = false }
    if (!active) stop()
    else if (changed || !previous?.[2]) void load(1)
  }, { immediate: true, flush: 'sync' })
  onScopeDispose(() => { disposed = true; stop() })
  return { items, page, total, loading, error, requestedPage, hasLoaded, load, retry: () => load(requestedPage.value), refresh: () => load(1) }
}

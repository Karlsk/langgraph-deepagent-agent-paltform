import { onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import type { Ref } from 'vue'

export interface LatestListState<T> {
  rows: Ref<T[]>
  loading: Ref<boolean>
  error: Ref<unknown>
  hasLoaded: Ref<boolean>
  refresh(): Promise<void>
}

/** Full-array pages keep only their latest accepted read; this does not paginate. */
export function useLatestList<T>(api: () => Promise<T[]>, options?: { immediate?: boolean }): LatestListState<T> {
  const rows = shallowRef<T[]>([])
  const loading = ref(false)
  const error = shallowRef<unknown>(null)
  const hasLoaded = ref(false)
  let generation = 0
  let disposed = false
  async function refresh(): Promise<void> {
    if (disposed) return
    const request = ++generation
    const current = () => !disposed && request === generation
    loading.value = true
    error.value = null
    try {
      const result = await api()
      if (current()) {
        rows.value = result
        hasLoaded.value = true
      }
    } catch (cause: unknown) {
      if (current()) error.value = cause
    } finally {
      if (current()) loading.value = false
    }
  }
  onMounted(() => { if (options?.immediate !== false) void refresh() })
  onBeforeUnmount(() => { disposed = true; generation++ })
  return { rows, loading, error, hasLoaded, refresh }
}

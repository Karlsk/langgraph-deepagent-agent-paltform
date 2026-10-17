import { onBeforeUnmount, onMounted, ref, shallowRef, toValue, watch } from 'vue'
import type { MaybeRefOrGetter, Ref } from 'vue'
import type { PageQuery, PageResult } from '@/types'

export interface UsePaginationOptions<T> {
  api: (query: PageQuery) => Promise<PageResult<T>>
  query?: MaybeRefOrGetter<Record<string, unknown> | undefined>
  pagination?: MaybeRefOrGetter<boolean>
  immediate?: boolean
  defaultPageSize?: number
}

export interface PaginationState<T> {
  rows: Ref<T[]>
  total: Ref<number>
  page: Ref<number>
  pageSize: Ref<number>
  loading: Ref<boolean>
  error: Ref<unknown>
  setPage(page: number): void
  setPageSize(size: number): void
  refresh(): Promise<void>
}

/** Snapshot wire query values in stable key order, without sharing nested filters. */
function snapshot(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(snapshot)
  if (value instanceof Date) return value.toISOString()
  if (value !== null && typeof value === 'object') {
    return Object.fromEntries(Object.entries(value).sort(([a], [b]) => a.localeCompare(b))
      .map(([key, child]) => [key, snapshot(child)]))
  }
  return value
}

/** Shared request ownership for paged consumers; errors belong to state, not another toast. */
export function usePagination<T>(options: UsePaginationOptions<T>): PaginationState<T> {
  const rows = shallowRef<T[]>([])
  const total = ref(0)
  const page = ref(1)
  const pageSize = ref(options.defaultPageSize ?? 10)
  const loading = ref(false)
  const error = shallowRef<unknown>(null)
  let generation = 0
  let disposed = false
  const querySnapshot = () => snapshot(toValue(options.query) ?? {}) as Record<string, unknown>

  async function refresh(): Promise<void> {
    if (disposed) return
    const request = ++generation
    const current = () => !disposed && request === generation
    const filters = querySnapshot()
    const size = pageSize.value
    const paginated = toValue(options.pagination) ?? true
    let requestedPage = page.value
    loading.value = true
    error.value = null
    try {
      for (let attempt = 0; attempt < 2; attempt++) {
        const result = await options.api({ ...filters, page: requestedPage, pageSize: size })
        if (!current()) return
        if (paginated && result.total === 0) {
          page.value = 1
          rows.value = []
          total.value = 0
          return
        }
        const last = Math.max(1, Math.ceil(result.total / size))
        if (paginated && requestedPage > last) {
          if (attempt === 1) throw new Error('列表数据已变化，请刷新重试。')
          requestedPage = last
          page.value = last
          continue
        }
        rows.value = result.items
        total.value = result.total
        return
      }
    } catch (cause: unknown) {
      if (current()) error.value = cause
    } finally {
      if (current()) loading.value = false
    }
  }

  function setPage(next: number): void {
    if (next === page.value) return
    page.value = next
    void refresh()
  }
  function setPageSize(size: number): void {
    if (size === pageSize.value) return
    pageSize.value = size
    page.value = 1
    void refresh()
  }

  watch(() => JSON.stringify(querySnapshot()), () => {
    page.value = 1
    void refresh()
  }, { flush: 'sync' })
  onMounted(() => { if (options.immediate !== false) void refresh() })
  onBeforeUnmount(() => { disposed = true; generation++ })

  return { rows, total, page, pageSize, loading, error, setPage, setPageSize, refresh }
}

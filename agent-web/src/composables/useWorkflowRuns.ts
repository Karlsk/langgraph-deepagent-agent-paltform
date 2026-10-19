/** 运行日志筛选、分页与选择；每次读取只属于其工作流和查询目标。 */
import { computed, onScopeDispose, reactive, ref, shallowRef, watch } from 'vue'
import type { ComputedRef, Ref } from 'vue'

import { listWorkflowRuns, type WorkflowRunListQuery, type WorkflowRunSummary } from '@/api/workflow'
import type { PageResult } from '@/types'

export type RunStatusFilter = 'all' | 'running' | 'success' | 'failed'
export type RunRangeFilter = 'all' | '1d' | '7d' | '30d'

export interface WorkflowRunFilters {
  status: RunStatusFilter
  range: RunRangeFilter
  term: string
}

const RANGE_DAYS: Record<Exclude<RunRangeFilter, 'all'>, number> = { '1d': 1, '7d': 7, '30d': 30 }
const DAY_MS = 86_400_000

export interface UseWorkflowRunsOptions {
  pageSize?: number
  /** 注入时钟，便于测试「近 N 天」窗口。 */
  now?: () => number
}

export interface UseWorkflowRunsReturn {
  filters: WorkflowRunFilters
  rows: ComputedRef<WorkflowRunSummary[]>
  total: ComputedRef<number>
  page: Ref<number>
  pageCount: ComputedRef<number>
  pageSize: number
  loading: Ref<boolean>
  error: Ref<unknown>
  hasAppliedFilters: ComputedRef<boolean>
  selectedRunId: Ref<string | null>
  selected: ComputedRef<WorkflowRunSummary | null>
  buildQuery: (target: number) => WorkflowRunListQuery
  load: (target?: number) => Promise<void>
  apply: () => Promise<void>
  refresh: () => Promise<void>
  select: (runId: string | null) => void
}

export function useWorkflowRuns(
  workflowId: () => string,
  options: UseWorkflowRunsOptions = {},
): UseWorkflowRunsReturn {
  const pageSize = options.pageSize ?? 20
  const now = options.now ?? ((): number => Date.now())
  const filters = reactive<WorkflowRunFilters>({ status: 'all', range: 'all', term: '' })
  const page = ref(1)
  const selectedRunId = ref<string | null>(null)
  const data = shallowRef<PageResult<WorkflowRunSummary> | null>(null)
  const loading = ref(false), error = ref<unknown>(null)
  const appliedQuery = shallowRef<WorkflowRunListQuery | null>(null)
  const hasAppliedFilters = computed(() => !!(appliedQuery.value?.status || appliedQuery.value?.q || appliedQuery.value?.startTime))
  let generation = 0, disposed = false, requested = false
  let abort: AbortController | null = null, pending: Promise<void> | null = null
  let pendingKey = '', dataScope = ''
  let preferredRunId: string | null = null
  function stop(): void { generation++; abort?.abort(); abort = null; pending = null; pendingKey = ''; loading.value = false }

  const rows = computed<WorkflowRunSummary[]>(() => data.value?.items ?? [])
  const total = computed(() => data.value?.total ?? 0)
  const pageCount = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))
  const selected = computed(() => rows.value.find((row) => row.run_id === selectedRunId.value) ?? null)

  function buildQuery(target: number): WorkflowRunListQuery {
    const term = filters.term.trim()
    const days = filters.range === 'all' ? null : RANGE_DAYS[filters.range]
    return {
      page: target,
      pageSize,
      status: filters.status === 'all' ? undefined : filters.status,
      q: term === '' ? undefined : term,
      startTime: days === null ? undefined : new Date(now() - days * DAY_MS).toISOString(),
    }
  }

  /** 翻页或改筛选后，选中项若已不在当前页则回落到首行，避免右侧空转。 */
  function keepSelection(): void {
    const ids = rows.value.map((row) => row.run_id)
    selectedRunId.value = preferredRunId !== null && ids.includes(preferredRunId) ? preferredRunId : ids[0] ?? null
    preferredRunId = selectedRunId.value
  }

  function load(target = page.value): Promise<void> {
    const id = workflowId()
    if (disposed || !id || !Number.isInteger(target) || target < 1) return Promise.resolve()
    requested = true
    const context = JSON.stringify([id, filters.status, filters.range, filters.term.trim()])
    const key = JSON.stringify([context, target])
    if (pending && pendingKey === key) return pending
    stop()
    const query = buildQuery(target), current = generation, controller = new AbortController()
    abort = controller; pendingKey = key
    if (dataScope !== context) { data.value = null; selectedRunId.value = null; appliedQuery.value = null }
    loading.value = true; error.value = null
    pending = (async () => {
      try {
        const result = await listWorkflowRuns(id, query, controller.signal)
        if (disposed || current !== generation || controller.signal.aborted || workflowId() !== id) return
        data.value = result; dataScope = context; appliedQuery.value = query; page.value = result.page
        keepSelection()
      } catch (cause) { if (!disposed && current === generation && !controller.signal.aborted) error.value = cause }
      finally { if (!disposed && current === generation) { loading.value = false; pending = null } }
    })()
    return pending
  }

  watch(workflowId, () => {
    stop(); data.value = null; dataScope = ''; appliedQuery.value = null; error.value = null
    selectedRunId.value = null; preferredRunId = null; page.value = 1
    filters.status = 'all'; filters.range = 'all'; filters.term = ''
    if (requested) void load(1)
  }, { flush: 'sync' })
  onScopeDispose(() => { disposed = true; stop() })

  async function apply(): Promise<void> {
    page.value = 1
    await load(1)
  }

  function select(runId: string | null): void {
    if (runId !== null && !rows.value.some(row => row.run_id === runId)) return
    selectedRunId.value = runId; preferredRunId = runId
  }

  return {
    filters,
    rows,
    total,
    page,
    pageCount,
    pageSize,
    loading,
    error,
    hasAppliedFilters,
    selectedRunId,
    selected,
    buildQuery,
    load,
    apply,
    refresh: (): Promise<void> => load(page.value),
    select,
  }
}

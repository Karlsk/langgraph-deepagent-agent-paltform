/**
 * 运行日志（trace）列表状态：筛选条件、分页与选中态。
 *
 * 后端 `GET /workflows/{id}/runs` 的无筛选平铺页是已弃用形态（响应带
 * Deprecation/Sunset 头），因此本 composable 只要设置了任一筛选条件就发送
 * `status` / `q` / `start_time`；授权仍由服务端按会话归属收敛，前端不做补偿。
 */
import { computed, reactive, ref } from 'vue'
import type { ComputedRef, Ref } from 'vue'

import { listWorkflowRuns, type WorkflowRunListQuery, type WorkflowRunSummary } from '@/api/workflow'
import { useRequest } from '@/composables/useRequest'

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
  const { data, loading, error, execute } = useRequest(listWorkflowRuns)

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
    if (selectedRunId.value !== null && ids.includes(selectedRunId.value)) return
    selectedRunId.value = ids[0] ?? null
  }

  async function load(target = page.value): Promise<void> {
    const result = await execute(workflowId(), buildQuery(target))
    if (result === null) return
    page.value = result.page
    keepSelection()
  }

  async function apply(): Promise<void> {
    page.value = 1
    await load(1)
  }

  function select(runId: string | null): void {
    selectedRunId.value = runId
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
    selectedRunId,
    selected,
    buildQuery,
    load,
    apply,
    refresh: (): Promise<void> => load(page.value),
    select,
  }
}

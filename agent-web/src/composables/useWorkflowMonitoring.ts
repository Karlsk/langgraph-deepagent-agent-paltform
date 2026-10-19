/**
 * 监测数据 composable：包装 `getWorkflowStatistics`，把列式序列展开成卡片可直接渲染的形状。
 *
 * 后端已按 UTC 自然日补零对齐，这里不再做填充或排序，只负责窗口切换与派生展示字段。
 */
import { computed, onScopeDispose, ref, shallowRef, watch } from 'vue'
import type { ComputedRef, Ref } from 'vue'

import { getWorkflowStatistics, type WorkflowStatistics } from '@/api/workflow'

export type MonitoringRange = 7 | 30

export type MonitoringMetric = 'runs' | 'active_users' | 'token_cost' | 'avg_runs_per_user'

export interface MonitoringRangeOption {
  value: MonitoringRange
  label: string
}

export interface MonitoringSeries {
  key: MonitoringMetric
  title: string
  unit: string
  values: number[]
  total: number
}

export const MONITORING_RANGES: MonitoringRangeOption[] = [
  { value: 7, label: '近 7 天' },
  { value: 30, label: '近 30 天' },
]

const METRICS: { key: MonitoringMetric; title: string; unit: string }[] = [
  { key: 'runs', title: '运行次数', unit: '次' },
  { key: 'active_users', title: '活跃用户', unit: '人' },
  { key: 'token_cost', title: 'Token 消耗', unit: 'tokens' },
  { key: 'avg_runs_per_user', title: '人均调用次数', unit: '次/人' },
]

export interface UseWorkflowMonitoringReturn {
  days: Ref<MonitoringRange>
  labels: ComputedRef<string[]>
  series: ComputedRef<MonitoringSeries[]>
  loading: Ref<boolean>
  error: Ref<unknown>
  load: () => Promise<WorkflowStatistics | null>
  setRange: (value: MonitoringRange) => Promise<WorkflowStatistics | null>
}

export function useWorkflowMonitoring(workflowId: () => string): UseWorkflowMonitoringReturn {
  const days = ref<MonitoringRange>(7)
  const data = shallowRef<WorkflowStatistics | null>(null)
  const loading = ref(false), error = ref<unknown>(null)
  let generation = 0, disposed = false, requested = false
  let abort: AbortController | null = null, pending: Promise<WorkflowStatistics | null> | null = null
  let pendingKey = ''
  const dataKey = ref('')
  const targetKey = () => JSON.stringify([workflowId(), days.value])
  function stop(): void { generation++; abort?.abort(); abort = null; pending = null; pendingKey = ''; loading.value = false }

  const labels = computed<string[]>(() => dataKey.value === targetKey() ? data.value?.labels ?? [] : [])

  const series = computed<MonitoringSeries[]>(() => {
    const stats = dataKey.value === targetKey() ? data.value : null
    return METRICS.map((metric) => {
      const values = stats?.[metric.key] ?? []
      return {
        ...metric,
        values,
        total: stats?.totals[metric.key] ?? 0,
      }
    })
  })

  function load(): Promise<WorkflowStatistics | null> {
    const id = workflowId(), range = days.value, key = targetKey()
    if (disposed || !id) return Promise.resolve(null)
    requested = true
    if (pending && pendingKey === key) return pending
    stop()
    const current = generation, controller = new AbortController()
    abort = controller; pendingKey = key
    if (dataKey.value !== key) data.value = null
    loading.value = true; error.value = null
    pending = (async () => {
      try {
        const result = await getWorkflowStatistics(id, range, controller.signal)
        if (disposed || current !== generation || controller.signal.aborted || targetKey() !== key) return null
        if (result.workflow_id !== id || result.days !== range) throw new Error('statistics_identity_mismatch')
        dataKey.value = key; data.value = result
        return result
      } catch (cause) { if (!disposed && current === generation && !controller.signal.aborted) error.value = cause; return null }
      finally { if (!disposed && current === generation) { loading.value = false; pending = null } }
    })()
    return pending
  }

  function setRange(value: MonitoringRange): Promise<WorkflowStatistics | null> {
    days.value = value
    return load()
  }

  watch(workflowId, () => {
    stop(); data.value = null; dataKey.value = ''; error.value = null
    if (requested) void load()
  }, { flush: 'sync' })
  onScopeDispose(() => { disposed = true; stop() })
  return { days, labels, series, loading, error, load, setRange }
}

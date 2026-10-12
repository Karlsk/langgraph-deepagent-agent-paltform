/**
 * 监测数据 composable：包装 `getWorkflowStatistics`，把列式序列展开成卡片可直接渲染的形状。
 *
 * 后端已按 UTC 自然日补零对齐，这里不再做填充或排序，只负责窗口切换与派生展示字段。
 */
import { computed, ref } from 'vue'
import type { ComputedRef, Ref } from 'vue'

import { getWorkflowStatistics, type WorkflowStatistics } from '@/api/workflow'
import { useRequest } from '@/composables/useRequest'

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
  const { data, loading, error, execute } = useRequest(getWorkflowStatistics)

  const labels = computed<string[]>(() => data.value?.labels ?? [])

  const series = computed<MonitoringSeries[]>(() => {
    const stats = data.value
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
    return execute(workflowId(), days.value)
  }

  function setRange(value: MonitoringRange): Promise<WorkflowStatistics | null> {
    days.value = value
    return load()
  }

  return { days, labels, series, loading, error, load, setRange }
}

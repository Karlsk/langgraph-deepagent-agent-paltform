<script setup lang="ts">
/**
 * 「日志」页：运行 trace 列表 + 右侧轨迹分栏（仿 Dify 日志页）。
 *
 * 列表走 `GET /workflows/{id}/runs` 的筛选形态（status / q / start_time），
 * 该形态是受支持的查询，不再返回弃用响应头；右侧详情走单 run + 运行树端点。
 */
import { computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'

import WorkflowRunTracePanel from '@/views/workflow/panel/WorkflowRunTracePanel.vue'
import { useWorkflowRuns, type RunRangeFilter, type RunStatusFilter } from '@/composables/useWorkflowRuns'
import type { WorkflowRunSummary } from '@/api/workflow'

const STATUS_FILTERS: { value: RunStatusFilter; label: string }[] = [
  { value: 'all', label: '全部' },
  { value: 'running', label: '运行中' },
  { value: 'success', label: '成功' },
  { value: 'failed', label: '失败' },
]

const RANGE_FILTERS: { value: RunRangeFilter; label: string }[] = [
  { value: 'all', label: '全部时间' },
  { value: '1d', label: '近 1 天' },
  { value: '7d', label: '近 7 天' },
  { value: '30d', label: '近 30 天' },
]

const STATUS_LABEL: Record<string, string> = { running: '运行中', success: '成功', failed: '失败' }

const route = useRoute()
const workflowId = computed(() => String(route.params.workflowId ?? ''))

const {
  filters, rows, total, page, pageCount, loading, error, hasAppliedFilters, selectedRunId, load, apply, refresh, select,
} = useWorkflowRuns(() => workflowId.value, { pageSize: 20 })

onMounted(() => {
  void load()
})

function pickStatus(value: RunStatusFilter): void {
  filters.status = value
  void apply()
}

function pickRange(value: RunRangeFilter): void {
  filters.range = value
  void apply()
}

function resetFilters(): void {
  filters.status = 'all'
  filters.range = 'all'
  filters.term = ''
  void apply()
}

function formatDuration(ms: number): string {
  if (ms < 1000) return `${Math.round(ms)}ms`
  return `${(ms / 1000).toFixed(2)}s`
}

function createdLabel(iso: string): string {
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString(undefined, { hour12: false })
}

function rowLabel(row: WorkflowRunSummary): string {
  return `${STATUS_LABEL[row.status] ?? row.status} · ${row.run_id}`
}
</script>

<template>
    <section class="workflow-logs page-view" data-testid="workflow-logs-view">
      <header class="workflow-logs__head page-view__header">
        <div>
          <h1 class="workflow-logs__title page-view__title">日志</h1>
          <p class="workflow-logs__desc">{{ workflowId }} · 运行轨迹与逐节点审计</p>
        </div>
        <button type="button" class="workflow-logs__action app-btn app-btn--secondary" data-testid="logs-refresh" :disabled="loading" @click="refresh()">
          {{ loading ? '加载中…' : '刷新' }}
        </button>
      </header>

      <div class="workflow-logs__toolbar">
        <input
          v-model="filters.term"
          class="workflow-logs__search"
          type="search"
          data-testid="run-search"
          placeholder="搜索 run ID 或错误信息"
          @keyup.enter="apply()"
        />
        <div class="workflow-logs__group" role="group" aria-label="按状态筛选">
          <button
            v-for="item in STATUS_FILTERS"
            :key="item.value"
            type="button"
            class="workflow-logs__chip app-btn app-btn--secondary"
            :class="{ 'is-active': filters.status === item.value }"
            :data-testid="`run-filter-status-${item.value}`"
            :aria-pressed="filters.status === item.value"
            @click="pickStatus(item.value)"
          >
            {{ item.label }}
          </button>
        </div>
        <div class="workflow-logs__group" role="group" aria-label="按时间范围筛选">
          <button
            v-for="item in RANGE_FILTERS"
            :key="item.value"
            type="button"
            class="workflow-logs__chip app-btn app-btn--secondary"
            :class="{ 'is-active': filters.range === item.value }"
            :data-testid="`run-filter-range-${item.value}`"
            :aria-pressed="filters.range === item.value"
            @click="pickRange(item.value)"
          >
            {{ item.label }}
          </button>
        </div>
        <button type="button" class="workflow-logs__action app-btn app-btn--secondary" data-testid="run-filter-apply" @click="apply()">筛选</button>
        <button type="button" class="workflow-logs__action app-btn app-btn--secondary" data-testid="run-filter-reset" @click="resetFilters">重置</button>
      </div>

      <p v-if="error" class="workflow-logs__error" data-testid="run-list-error" role="alert">
        运行记录加载失败，请重试。 <button type="button" data-testid="run-list-retry" class="app-btn app-btn--secondary" :disabled="loading" @click="refresh()">重试</button>
      </p>

      <div class="workflow-logs__body">
        <div class="workflow-logs__list content-card">
          <div v-if="loading && !rows.length" class="workflow-logs__hint" data-testid="run-list-loading">加载中…</div>
          <div v-else-if="!error && !rows.length" class="workflow-logs__hint" data-testid="run-list-empty">
            {{ hasAppliedFilters ? '没有符合条件的运行记录。' : '暂无运行记录。' }}
          </div>
          <ul v-else-if="rows.length" class="workflow-logs__runs" data-testid="run-list">
            <li v-for="row in rows" :key="row.run_id">
              <button
                type="button"
                class="workflow-logs__run"
                :class="{ 'is-active': row.run_id === selectedRunId }"
                :data-testid="`run-list-item-${row.run_id}`"
                :aria-current="row.run_id === selectedRunId ? 'true' : undefined"
                :title="rowLabel(row)"
                @click="select(row.run_id)"
              >
                <span class="workflow-logs__badge" :data-status="row.status">{{ STATUS_LABEL[row.status] ?? row.status }}</span>
                <code class="workflow-logs__run-id">{{ row.run_id }}</code>
                <span class="workflow-logs__run-meta">{{ formatDuration(row.duration_ms) }} · {{ createdLabel(row.created_at) }}</span>
                <span v-if="row.error_message" class="workflow-logs__run-error">{{ row.error_message }}</span>
              </button>
            </li>
          </ul>

          <div v-if="total > 0" class="workflow-logs__pager">
            <button
              type="button"
              class="workflow-logs__action app-btn app-btn--secondary"
              data-testid="run-page-prev"
              :disabled="page <= 1"
              @click="load(page - 1)"
            >
              上一页
            </button>
            <span class="workflow-logs__page-info" data-testid="run-page-info">{{ page }} / {{ pageCount }} · 共 {{ total }} 条</span>
            <button
              type="button"
              class="workflow-logs__action app-btn app-btn--secondary"
              data-testid="run-page-next"
              :disabled="page >= pageCount"
              @click="load(page + 1)"
            >
              下一页
            </button>
          </div>
        </div>

        <div class="workflow-logs__detail">
          <WorkflowRunTracePanel :workflow-id="workflowId" :run-id="selectedRunId" />
        </div>
      </div>
    </section>
</template>

<style scoped>
.workflow-logs { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
.workflow-logs__head { display: flex; align-items: flex-start; gap: 12px; justify-content: space-between; }
.workflow-logs__title { margin: 0; font-size: 18px; color: var(--color-text-primary); }
.workflow-logs__desc { margin: 4px 0 0; color: var(--color-text-secondary); font-size: 12px; }
.workflow-logs__toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.workflow-logs__search {
  flex: 1;
  min-width: min(200px, 100%);
  padding: 6px 10px;
  border: 1px solid var(--color-border-control);
  border-radius: var(--radius-md);
  background: var(--color-bg-surface);
  color: var(--color-text-primary);
  font-size: 13px;
}
.workflow-logs__group { display: flex; gap: 6px; }
.workflow-logs__chip {
  padding: 5px 12px;
  border: 1px solid var(--color-border-control);
  border-radius: var(--radius-md);
  background: var(--color-bg-surface);
  color: var(--color-text-secondary);
  font-size: 12px;
  cursor: pointer;
}
.workflow-logs__chip.is-active {
  border-color: var(--color-primary-500);
  background: var(--color-primary-50);
  color: var(--color-primary-600);
}
.workflow-logs__action {
  padding: 5px 12px;
  border: 1px solid var(--color-border-control);
  border-radius: var(--radius-md);
  background: var(--color-bg-surface);
  color: var(--color-text-secondary);
  font-size: 12px;
  cursor: pointer;
}
.workflow-logs__action:disabled { opacity: .6; cursor: not-allowed; }
.workflow-logs__body {
  display: grid;
  grid-template-columns: minmax(280px, 380px) minmax(0, 1fr);
  gap: 12px;
  align-items: start;
}
.workflow-logs__list { display: flex; flex-direction: column; gap: 8px; min-width: 0; }
.workflow-logs__runs {
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-height: 60vh;
  margin: 0;
  padding: 0;
  overflow-y: auto;
  list-style: none;
}
.workflow-logs__run {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 8px;
  width: 100%;
  padding: 8px 10px;
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-md);
  background: var(--color-bg-surface);
  text-align: left;
  cursor: pointer;
}
.workflow-logs__run:hover { border-color: var(--color-border-strong); }
.workflow-logs__run.is-active { border-color: var(--color-primary-500); background: var(--color-primary-50); }
.workflow-logs__badge {
  padding: 1px 8px;
  border-radius: var(--radius-sm);
  background: var(--color-bg-subtle);
  color: var(--color-text-secondary);
  font-size: 12px;
}
.workflow-logs__badge[data-status='success'] {
  background: color-mix(in srgb, var(--color-success-600) 12%, var(--color-bg-surface));
  color: var(--color-success-600);
}
.workflow-logs__badge[data-status='failed'] {
  background: color-mix(in srgb, var(--color-danger-600) 12%, var(--color-bg-surface));
  color: var(--color-danger-600);
}
.workflow-logs__badge[data-status='running'] { background: var(--color-primary-50); color: var(--color-primary-600); }
.workflow-logs__run-id {
  overflow: hidden;
  color: var(--color-text-primary);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.workflow-logs__run-meta { width: 100%; color: var(--color-text-tertiary); font-size: 12px; }
.workflow-logs__run-error {
  width: 100%;
  overflow: hidden;
  color: var(--color-danger-600);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.workflow-logs__pager { display: flex; align-items: center; gap: 8px; justify-content: flex-end; }
.workflow-logs__page-info { color: var(--color-text-tertiary); font-size: 12px; }
.workflow-logs__detail { min-width: 0; }
.workflow-logs__hint { padding: 24px 12px; color: var(--color-text-tertiary); font-size: 13px; text-align: center; }
.workflow-logs__error { margin: 0; color: var(--color-danger-600); font-size: 13px; }

@media (max-width: 1024px) {
  .workflow-logs__body { grid-template-columns: minmax(0, 1fr); }
}
</style>

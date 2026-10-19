<script setup lang="ts">
/**
 * 「监测」页：运行次数 / 活跃用户 / Token 消耗 / 人均调用次数四条日曲线（仿 Dify 监测页）。
 *
 * 数据源是 `GET /workflows/{id}/statistics`，后端已按 UTC 自然日补零对齐，
 * 因此这里只负责窗口切换与卡片渲染，不做任何本地聚合。
 */
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import EChartCard from '@/components/EChartCard.vue'
import { MONITORING_RANGES, useWorkflowMonitoring } from '@/composables/useWorkflowMonitoring'

const route = useRoute()
const workflowId = computed(() => String(route.params.workflowId ?? ''))

const { days, labels, series, loading, error, load, setRange } = useWorkflowMonitoring(() => workflowId.value)

const isEmpty = computed(() => series.value.every((item) => item.total === 0))

const requested = ref(false)
onMounted(() => {
  requested.value = true
  void load()
})

</script>

<template>
    <section class="workflow-monitoring page-view" data-testid="workflow-monitoring-view">
      <header class="workflow-monitoring__head page-view__header">
        <div>
          <h1 class="workflow-monitoring__title page-view__title">监测</h1>
          <p class="workflow-monitoring__desc">{{ workflowId }} · 按 UTC 自然日聚合的运行指标</p>
        </div>
        <div class="workflow-monitoring__tools">
          <div class="workflow-monitoring__group" role="group" aria-label="按时间范围筛选">
            <button
              v-for="item in MONITORING_RANGES"
              :key="item.value"
              type="button"
              class="workflow-monitoring__chip app-btn app-btn--secondary"
              :class="{ 'is-active': days === item.value }"
              :data-testid="`monitoring-range-${item.value}`"
              :aria-pressed="days === item.value"
              @click="setRange(item.value)"
            >
              {{ item.label }}
            </button>
          </div>
          <button
            type="button"
            class="workflow-monitoring__action app-btn app-btn--secondary"
            data-testid="monitoring-refresh"
            :disabled="loading"
            @click="load()"
          >
            {{ loading ? '加载中…' : '刷新' }}
          </button>
        </div>
      </header>

      <p v-if="error" class="workflow-monitoring__error" data-testid="monitoring-error" role="alert">
        监测数据加载失败，请重试。 <button type="button" data-testid="monitoring-retry" class="app-btn app-btn--secondary" :disabled="loading" @click="load()">重试</button>
      </p>
      <div v-if="!requested || (loading && !labels.length)" class="workflow-monitoring__hint" data-testid="monitoring-loading">
        加载中…
      </div>
      <p v-if="loading && labels.length" role="status" class="workflow-monitoring__hint">正在更新当前统计…</p>
      <div v-if="requested && (labels.length || (!loading && !error))" :aria-busy="loading" class="workflow-monitoring__grid" data-testid="monitoring-grid">
        <p v-if="isEmpty" class="workflow-monitoring__hint" data-testid="monitoring-empty">
          该时间范围内还没有运行记录。
        </p>
        <div
          v-for="item in series"
          :key="item.key"
          class="workflow-monitoring__cell"
          :data-testid="`monitoring-card-${item.key}`"
        >
          <EChartCard
            :title="item.title"
            :unit="item.unit"
            :labels="labels"
            :values="item.values"
            :total="item.total"
          />
        </div>
      </div>
    </section>
</template>

<style scoped>
.workflow-monitoring { display: flex; flex-direction: column; gap: 14px; }
.workflow-monitoring__head { display: flex; flex-wrap: wrap; align-items: flex-end; gap: 12px; justify-content: space-between; }
.workflow-monitoring__title { margin: 0; color: var(--color-text-primary); font-size: 18px; font-weight: 600; }
.workflow-monitoring__desc { margin: 4px 0 0; color: var(--color-text-tertiary); font-size: 12px; }
.workflow-monitoring__tools { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.workflow-monitoring__group { display: flex; gap: 6px; }
.workflow-monitoring__chip {
  padding: 5px 12px;
  border: 1px solid var(--color-border-control);
  border-radius: var(--radius-md);
  background: var(--color-bg-surface);
  color: var(--color-text-secondary);
  font-size: 12px;
  cursor: pointer;
}
.workflow-monitoring__chip.is-active {
  border-color: var(--color-primary-500);
  background: var(--color-primary-50);
  color: var(--color-primary-600);
}
.workflow-monitoring__action {
  padding: 5px 12px;
  border: 1px solid var(--color-border-control);
  border-radius: var(--radius-md);
  background: var(--color-bg-surface);
  color: var(--color-text-secondary);
  font-size: 12px;
  cursor: pointer;
}
.workflow-monitoring__action:disabled { opacity: .6; cursor: not-allowed; }
.workflow-monitoring__grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 320px), 1fr));
  gap: 16px;
}
.workflow-monitoring__cell { min-width: 0; }
.workflow-monitoring__hint,
.workflow-monitoring__error {
  grid-column: 1 / -1;
  margin: 0;
  padding: 12px 0;
  font-size: 13px;
}
.workflow-monitoring__hint { color: var(--color-text-tertiary); text-align: center; }
.workflow-monitoring__error { color: var(--color-danger-600); }
</style>

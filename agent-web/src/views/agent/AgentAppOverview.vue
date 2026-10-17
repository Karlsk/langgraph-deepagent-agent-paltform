<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import AgentAppCard from '@/views/agent/AgentAppCard.vue'
import WebAgentResourceGrid from '@/components/WebAgentResourceGrid.vue'
import { useLatestList } from '@/composables/useLatestList'
import { listAgentApps, type AgentAppRow } from '@/api/agentapps'
import { listWorkflows } from '@/api/workflow'

const router = useRouter()
const { rows: allRows, loading, error, hasLoaded, refresh: refreshApps } = useLatestList(listAgentApps)
const { rows: workflows, loading: workflowsLoading, error: workflowsError, refresh: refreshWorkflows } = useLatestList(listWorkflows)
const keyword = ref('')
const workflowsById = computed(() => new Map(workflows.value.map(row => [row.workflow_id, row])))
const totalCount = computed(() => allRows.value.length)
const publishedCount = computed(() => allRows.value.filter(row => row.status === 'published').length)
const draftCount = computed(() => totalCount.value - publishedCount.value)
const statisticsStatus = computed(() => {
  if (loading.value) return hasLoaded.value ? '统计刷新中，显示上次成功统计。' : '统计加载中…'
  if (error.value) return hasLoaded.value ? '统计刷新失败，显示上次成功统计。' : '统计尚未加载成功，请重试。'
  return ''
})
const visibleRows = computed(() => {
  const needle = keyword.value.trim().toLowerCase()
  return allRows.value.filter(row => !needle || [row.name, String(row.id), row.workflow_id ?? ''].some(value => value.toLowerCase().includes(needle)))
})
async function handleRefresh(): Promise<void> {
  await Promise.all([refreshApps(), refreshWorkflows()])
}
function bindingHint(row: AgentAppRow): string | undefined {
  if (row.engine !== 'workflow') return undefined
  if (!row.workflow_id?.trim()) return '未绑定工作流，请前往 Agent 管理修正绑定。'
  if (workflowsLoading.value) return '正在核对绑定工作流…'
  if (workflowsError.value) return '绑定工作流读取失败，请重试。'
  if (!workflowsById.value.has(row.workflow_id)) return '绑定的工作流不存在，请前往 Agent 管理修正绑定。'
  return undefined
}
function handleManage(row: AgentAppRow): void {
  if (row.engine === 'deepagents') { void router.push('/agent'); return }
  if (bindingHint(row) || !row.workflow_id) return
  void router.push({ name: 'workflow-design', params: { workflowId: row.workflow_id } })
}
</script>

<template>
  <div class="page-view">
    <header class="page-view__header">
      <div>
        <h1 class="page-view__title">AgentApp 总览</h1>
        <p class="page-view__desc">全平台 AgentApp 只读视图；配置与发布请前往管理页。工作流应用显示自身 pin，编排入口打开当前工作流。</p>
      </div>
      <div class="page-view__actions"><el-button class="app-btn app-btn--secondary" @click="handleRefresh">刷新</el-button></div>
    </header>
    <section class="content-card page-view__body">
      <section aria-label="应用统计" :aria-busy="loading">
        <div class="overview-stats">
          <div class="overview-stats__card"><span class="overview-stats__value">{{ hasLoaded ? totalCount : '—' }}</span><span class="overview-stats__label">总数</span></div>
          <div class="overview-stats__card"><span class="overview-stats__value overview-stats__value--published">{{ hasLoaded ? publishedCount : '—' }}</span><span class="overview-stats__label">已发布</span></div>
          <div class="overview-stats__card"><span class="overview-stats__value overview-stats__value--draft">{{ hasLoaded ? draftCount : '—' }}</span><span class="overview-stats__label">草稿</span></div>
        </div>
        <p v-if="statisticsStatus" class="overview-stats__status" role="status">{{ statisticsStatus }}</p>
      </section>
      <div class="overview-toolbar">
        <el-input v-model="keyword" placeholder="搜索应用名称、ID 或绑定工作流" clearable />
        <router-link class="app-btn app-btn--secondary" to="/agent">前往 Agent 管理创建 / 修正绑定</router-link>
      </div>
      <div v-if="workflowsError" class="overview-binding-error" role="alert"><span>绑定工作流目录读取失败，工作流入口暂不可用。</span><button type="button" class="app-btn app-btn--secondary" @click="refreshWorkflows()">重新核对绑定</button></div>
      <WebAgentResourceGrid :loading="loading" :error="error" :has-data="visibleRows.length > 0" :filtered="!!keyword.trim()" empty-message="还没有应用，可前往 Agent 管理创建。" @retry="handleRefresh">
        <template #create><router-link to="/agent">＋ 前往 Agent 管理创建应用</router-link></template>
        <AgentAppCard v-for="row in visibleRows" :key="row.id" :app="row" mode="overview" :primary-disabled="!!bindingHint(row)" :primary-hint="bindingHint(row)" @open="handleManage(row)" />
      </WebAgentResourceGrid>
    </section>
  </div>
</template>

<style scoped>
.overview-stats { display: flex; flex-wrap: wrap; gap: 16px; margin-bottom: 20px; }
.overview-stats__card { flex: 1; display: flex; flex-direction: column; gap: 4px; min-width: 0; padding: 16px; border: 1px solid var(--color-border-default); border-radius: var(--radius-md); background: var(--color-bg-subtle); }
.overview-stats__value { font-size: 24px; font-weight: 600; color: var(--color-text-primary); }
.overview-stats__value--published { color: var(--color-success-600); }
.overview-stats__value--draft { color: var(--color-warning-600); }
.overview-stats__label { font-size: 13px; color: var(--color-text-secondary); }
.overview-stats__status { margin: -8px 0 16px; color: var(--color-text-secondary); font-size: 13px; }
.overview-toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; margin-bottom: 16px; }
.overview-toolbar :deep(.el-input) { width: min(360px, 100%); }
.overview-toolbar a { text-decoration: none; }
.overview-binding-error { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 16px; color: var(--color-danger-600); font-size: 13px; }
</style>

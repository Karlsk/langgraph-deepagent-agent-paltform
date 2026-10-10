<script setup lang="ts">
/**
 * 工作流管理页（仿 Dify 应用列表）：卡片网格 + 关键字/类型筛选 + 新建弹窗。
 *
 * 数据源：`listWorkflows()` 返回裸数组（服务端暂无分页），前端本地筛选。
 * 卡片操作：编排 / 日志 / 监测走路由；试运行打开 spec-07 对话框；
 * 删除走 useConfirm + deleteWorkflow，成功后 refresh。
 */
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'

import WorkflowAppCard from '@/views/workflow/WorkflowAppCard.vue'
import WorkflowCreateDialog, { type WorkflowCreateInit } from '@/views/workflow/WorkflowCreateDialog.vue'
import WorkflowExecuteDialog from '@/views/workflow/WorkflowExecuteDialog.vue'
import { deleteWorkflow, listWorkflows, type WorkflowSummary } from '@/api/workflow'
import { useConfirm } from '@/composables/useConfirm'
import { useRequest } from '@/composables/useRequest'

type KindFilter = 'all' | 'task' | 'chat'

const KIND_FILTERS: { value: KindFilter; label: string }[] = [
  { value: 'all', label: '全部' },
  { value: 'task', label: '任务型' },
  { value: 'chat', label: '对话型' },
]

const router = useRouter()
const { data, loading, error, execute: refresh } = useRequest(listWorkflows, { immediate: true })
const keyword = ref('')
const kindFilter = ref<KindFilter>('all')
const createDialog = ref<InstanceType<typeof WorkflowCreateDialog>>()
const executeDialogVisible = ref(false)
const executeWorkflowId = ref<string | null>(null)

const summaries = computed<WorkflowSummary[]>(() => data.value ?? [])
const visibleSummaries = computed(() => {
  const needle = keyword.value.trim().toLowerCase()
  return summaries.value.filter((row) => {
    const kind = row.kind ?? 'task'
    if (kindFilter.value !== 'all' && kind !== kindFilter.value) return false
    if (!needle) return true
    return [row.workflow_id, row.name, row.description].some((field) =>
      typeof field === 'string' && field.toLowerCase().includes(needle))
  })
})

function openCreate(): void {
  createDialog.value?.open()
}

function onCreated(init: WorkflowCreateInit): void {
  void router.push({
    name: 'workflow-new-design',
    query: { workflowId: init.workflowId, kind: init.kind, name: init.name, description: init.description },
  })
}

function openDesign(row: WorkflowSummary): void {
  void router.push({ name: 'workflow-design', params: { workflowId: row.workflow_id } })
}

function openPage(row: WorkflowSummary, page: 'logs' | 'monitoring' | 'api'): void {
  void router.push(`/workflow/${row.workflow_id}/${page}`)
}

function handleExecute(row: WorkflowSummary): void {
  // chat 型经已发布 AgentApp 会话运行，没有独立 task 入口
  if ((row.kind ?? 'task') !== 'task') { openDesign(row); return }
  executeWorkflowId.value = row.workflow_id
  executeDialogVisible.value = true
}

function handleDelete(row: WorkflowSummary): void {
  const confirmAndDelete = useConfirm(
    `确定删除工作流「${row.workflow_id}」吗？此操作不可恢复。`,
    () => deleteWorkflow(row.workflow_id),
    { title: '删除确认', successMessage: '已删除' },
  )
  void confirmAndDelete().then((done) => {
    if (done) void refresh()
  })
}
</script>

<template>
  <div class="page-view">
    <header class="page-view__header">
      <div>
        <h1 class="page-view__title">工作流管理</h1>
        <p class="page-view__desc">编排、试运行并观测已注册的声明式工作流。</p>
      </div>
      <button type="button" class="workflow-list__create app-btn app-btn--primary" data-testid="workflow-create-open" @click="openCreate">
        新建工作流
      </button>
    </header>

    <section class="content-card page-view__body workflow-list">
      <div class="workflow-list__toolbar">
        <input
          v-model="keyword"
          class="workflow-list__search"
          type="search"
          data-testid="workflow-search"
          placeholder="搜索名称、ID 或描述"
        />
        <div class="workflow-list__kinds" role="group" aria-label="按类型筛选">
          <button
            v-for="item in KIND_FILTERS"
            :key="item.value"
            type="button"
            class="workflow-list__kind"
            :class="{ 'is-active': kindFilter === item.value }"
            :data-testid="`workflow-kind-${item.value}`"
            :aria-pressed="kindFilter === item.value"
            @click="kindFilter = item.value"
          >
            {{ item.label }}
          </button>
        </div>
        <button type="button" class="workflow-list__refresh" data-testid="workflow-refresh" :disabled="loading" @click="refresh()">
          {{ loading ? '加载中…' : '刷新' }}
        </button>
      </div>

      <p v-if="error" class="workflow-list__error" data-testid="workflow-error" role="alert">
        工作流列表加载失败，请重试。
      </p>
      <div v-if="loading && !summaries.length" class="workflow-list__loading" data-testid="workflow-loading">加载中…</div>
      <div v-else-if="!visibleSummaries.length" class="workflow-list__empty" data-testid="workflow-empty">
        {{ summaries.length ? '没有匹配的工作流，试试调整筛选条件。' : '还没有工作流，点右上角「新建工作流」开始编排。' }}
      </div>
      <div v-else class="workflow-list__grid" data-testid="workflow-grid">
        <WorkflowAppCard
          v-for="row in visibleSummaries"
          :key="row.workflow_id"
          :summary="row"
          @design="openDesign(row)"
          @logs="openPage(row, 'logs')"
          @monitoring="openPage(row, 'monitoring')"
          @api="openPage(row, 'api')"
          @execute="handleExecute(row)"
          @remove="handleDelete(row)"
        />
      </div>
    </section>

    <WorkflowCreateDialog ref="createDialog" @created="onCreated" />

    <WorkflowExecuteDialog
      v-if="executeWorkflowId"
      v-model="executeDialogVisible"
      :workflow-id="executeWorkflowId"
      @executed="() => refresh()"
    />
  </div>
</template>

<style scoped>
.workflow-list { display: flex; flex-direction: column; gap: 16px; }
.workflow-list__create { padding: 8px 16px; border: 0; border-radius: var(--radius-md); cursor: pointer; }
.workflow-list__toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
.workflow-list__search {
  flex: 1;
  min-width: 200px;
  padding: 6px 10px;
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-md);
  background: var(--color-bg-surface);
  font-size: 13px;
}
.workflow-list__kinds { display: flex; gap: 6px; }
.workflow-list__kind {
  padding: 5px 12px;
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-md);
  background: var(--color-bg-surface);
  color: var(--color-text-secondary);
  font-size: 12px;
  cursor: pointer;
}
.workflow-list__kind.is-active {
  border-color: var(--color-primary-500);
  background: var(--color-primary-50);
  color: var(--color-primary-600);
}
.workflow-list__refresh {
  padding: 5px 12px;
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-md);
  background: var(--color-bg-surface);
  color: var(--color-text-secondary);
  font-size: 12px;
  cursor: pointer;
}
.workflow-list__refresh:disabled { opacity: .6; cursor: not-allowed; }
.workflow-list__grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 16px;
}
.workflow-list__empty,
.workflow-list__loading {
  padding: 40px 16px;
  color: var(--color-text-tertiary);
  font-size: 13px;
  text-align: center;
}
.workflow-list__error { margin: 0; color: var(--color-danger-600); font-size: 13px; }
</style>

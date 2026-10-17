<script setup lang="ts">
import { computed, ref } from 'vue'
import WebAgentResourceCard from '@/components/WebAgentResourceCard.vue'
import type { ResourceCardAction } from '@/components/WebAgentResourceCard.vue'
import type { WorkflowSummary } from '@/api/workflow'

const props = defineProps<{ summary: WorkflowSummary }>()
const emit = defineEmits<{ design: []; logs: []; monitoring: []; api: []; execute: []; remove: [] }>()
const detailsVisible = ref(false)
const title = computed(() => props.summary.name?.trim() || props.summary.workflow_id)
const kind = computed(() => props.summary.kind ?? 'task')
const statusLabel = computed(() => props.summary.status === 'published' ? '已发布' : props.summary.status === 'draft' ? '草稿' : '状态未知')
const actions = computed<ResourceCardAction[]>(() => [
  { key: 'logs', label: '日志' }, { key: 'monitoring', label: '监测' }, { key: 'api', label: '访问 API' },
  ...(kind.value === 'task' ? [{ key: 'execute', label: '试运行' }] : []),
  { key: 'details', label: '详细信息' }, { key: 'remove', label: '删除', danger: true },
])
function pick(key: string): void {
  if (key === 'details') detailsVisible.value = true
  else if (key === 'logs') emit('logs')
  else if (key === 'monitoring') emit('monitoring')
  else if (key === 'api') emit('api')
  else if (key === 'execute' && kind.value === 'task') emit('execute')
  else if (key === 'remove') emit('remove')
}
</script>

<template>
  <WebAgentResourceCard :data-testid="`workflow-card-${summary.workflow_id}`" :data-kind="kind" :title="title" identity-label="工作流" :description="summary.description" primary-label="编排" :status-text="statusLabel" :status-type="summary.status === 'published' ? 'success' : 'info'" :actions="actions" @open="emit('design')" @action="pick">
    <template #metadata>
      <span>{{ kind === 'chat' ? '对话型' : '任务型' }}</span>
      <span>{{ summary.version == null ? '版本未记录' : `v${summary.version}` }}</span>
      <span>{{ summary.node_count }} 节点</span>
    </template>
  </WebAgentResourceCard>
  <el-dialog v-model="detailsVisible" :title="`${title} · 详细信息`" width="min(560px, calc(100vw - 32px))">
    <dl class="workflow-card-details"><dt>工作流 ID</dt><dd>{{ summary.workflow_id }}</dd><dt>入口节点</dt><dd>{{ summary.entry_point || '未记录' }}</dd></dl>
    <template #footer><button type="button" class="app-btn app-btn--secondary" @click="detailsVisible = false">关闭</button></template>
  </el-dialog>
</template>

<style scoped>
.workflow-card-details { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 10px 16px; font-size: 13px; }
.workflow-card-details dt { color: var(--color-text-secondary); }
.workflow-card-details dd { margin: 0; overflow-wrap: anywhere; color: var(--color-text-primary); }
</style>

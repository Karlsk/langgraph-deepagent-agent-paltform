<script setup lang="ts">
import { computed } from 'vue'
import WebAgentResourceCard from '@/components/WebAgentResourceCard.vue'
import type { ResourceCardAction } from '@/components/WebAgentResourceCard.vue'
import type { AgentAppRow } from '@/api/agentapps'

const props = defineProps<{ app: AgentAppRow; mode: 'manage' | 'overview'; publishing?: boolean; primaryDisabled?: boolean; primaryHint?: string }>()
const emit = defineEmits<{ open: []; edit: []; publish: []; remove: [] }>()
const actions = computed<ResourceCardAction[]>(() => props.mode === 'overview' ? [] : [
  { key: 'publish', label: '发布', loading: props.publishing },
  { key: 'edit', label: '编辑' },
  { key: 'remove', label: '删除', danger: true, disabled: props.app.name === 'default', hint: props.app.name === 'default' ? '系统 default 应用不可删除' : undefined },
])
function open(): void { if (props.mode === 'manage') emit('edit'); else emit('open') }
function pick(key: string): void {
  if (props.mode !== 'manage') return
  if (key === 'publish' && !props.publishing) emit('publish')
  else if (key === 'edit') emit('edit')
  else if (key === 'remove' && props.app.name !== 'default') emit('remove')
}
</script>

<template>
  <WebAgentResourceCard :data-testid="`app-card-${app.id}`" :title="app.name" identity-label="AgentApp" :primary-label="mode === 'manage' ? '编辑' : '管理'" :primary-disabled="primaryDisabled" :primary-hint="primaryHint" :status-text="app.status === 'published' ? '已发布' : '草稿'" :status-type="app.status === 'published' ? 'success' : 'warning'" :actions="actions" @open="open" @action="pick">
    <template #metadata>
      <span>{{ app.engine === 'workflow' ? '工作流应用' : 'Agent' }}</span>
      <span>应用 v{{ app.version }}</span>
      <template v-if="app.engine === 'workflow'">
        <span>{{ app.workflow_id || '未绑定工作流' }}</span>
        <span>{{ app.workflow_version == null ? '工作流未钉选' : `工作流 pin v${app.workflow_version}` }}</span>
      </template>
      <template v-else>
        <span>模型：{{ app.model ?? '默认' }}</span>
        <span>{{ app.skill_names.length }} 技能 · {{ app.subagent_names.length }} 子代理</span>
        <span>{{ app.mcp_server_names.length }} MCP</span>
      </template>
    </template>
  </WebAgentResourceCard>
</template>

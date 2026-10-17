<script lang="ts">
export interface McpHealthView { status: 'up' | 'down' | 'timeout' | 'unknown'; message: string; toolCount?: number }
</script>
<script setup lang="ts">
import { computed } from 'vue'
import { Connection } from '@element-plus/icons-vue'
import WebAgentResourceCard from '@/components/WebAgentResourceCard.vue'
import type { ResourceCardAction } from '@/components/WebAgentResourceCard.vue'
import type { McpServerRow } from '@/api/mcp'
const props = defineProps<{ server: McpServerRow; health?: McpHealthView; testing?: boolean }>()
const emit = defineEmits<{ edit: []; tools: []; test: []; remove: [] }>()
const actions = computed<ResourceCardAction[]>(() => [
 {key:'tools',label:'查看工具'}, {key:'test',label:'测试连接',loading:props.testing}, {key:'edit',label:'编辑'}, {key:'remove',label:'删除',danger:true},
])
function pick(key: string): void {
 if(key==='tools') emit('tools')
 else if(key==='test'&&!props.testing) emit('test')
 else if(key==='edit') emit('edit')
 else if(key==='remove') emit('remove')
}
</script>
<template>
 <WebAgentResourceCard :data-testid="`mcp-card-${server.name}`" :title="server.name" identity-label="MCP" :description="server.description" primary-label="编辑" :status-text="server.enabled ? '启用' : '禁用'" :status-type="server.enabled ? 'success' : 'info'" :actions="actions" @open="emit('edit')" @action="pick">
  <template #icon><el-icon><Connection /></el-icon></template>
  <template #metadata><span>{{ server.transport }}</span><span :title="health?.message">健康：{{ health?.message || '未探测' }}</span><span>{{ health?.toolCount == null ? '工具数未读取' : `${health.toolCount} 工具` }}</span></template>
 </WebAgentResourceCard>
</template>

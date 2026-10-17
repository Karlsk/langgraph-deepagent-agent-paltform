<script setup lang="ts">
import { User } from '@element-plus/icons-vue'
import WebAgentResourceCard from '@/components/WebAgentResourceCard.vue'
import type { ResourceCardAction } from '@/components/WebAgentResourceCard.vue'
import type { SubAgentRow } from '@/api/subagents'
defineProps<{agent:SubAgentRow}>()
const emit = defineEmits<{edit:[];test:[];history:[];remove:[]}>()
const actions: ResourceCardAction[] = [{key:'test',label:'测试'}, {key:'history',label:'历史'}, {key:'edit',label:'编辑'}, {key:'remove',label:'删除',danger:true}]
function pick(key:string):void {
  if(key==='edit')emit('edit')
  else if(key==='test')emit('test')
  else if(key==='history')emit('history')
  else if(key==='remove')emit('remove')
}
</script>
<template>
  <WebAgentResourceCard :data-testid="`subagent-card-${agent.name}`" :title="agent.name" identity-label="子代理" :description="agent.description" primary-label="编辑" :actions="actions" @open="emit('edit')" @action="pick">
    <template #icon><el-icon><User /></el-icon></template>
    <template #metadata>
      <span>v{{ agent.version }}</span><span :title="agent.model || '继承父应用'">模型：{{ agent.model ?? '继承父应用' }}</span>
      <span>{{ agent.allowed_tools == null ? '工具：继承' : `${agent.allowed_tools.length} 工具` }}</span>
      <span>{{ agent.skill_names == null ? '技能：继承' : `${agent.skill_names.length} 技能` }}</span>
      <span>{{ agent.mcp_server_names?.length ?? 0 }} MCP</span>
    </template>
  </WebAgentResourceCard>
</template>

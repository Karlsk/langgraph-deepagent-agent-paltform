<script setup lang="ts">
import { computed } from 'vue'
import { Document } from '@element-plus/icons-vue'
import WebAgentResourceCard from '@/components/WebAgentResourceCard.vue'
import type { ResourceCardAction } from '@/components/WebAgentResourceCard.vue'
import type { SkillRow } from '@/api/assets'
const props = defineProps<{ skill: SkillRow; syncing?: boolean }>()
const emit = defineEmits<{edit:[];content:[];generate:[];sync:[];remove:[]}>()
const actions = computed<ResourceCardAction[]>(() => [
  {key:'content',label:'查看正文'}, {key:'edit',label:'编辑'}, {key:'generate',label:'生成正文'},
  {key:'sync',label:'同步',loading:props.syncing}, {key:'remove',label:'删除',danger:true},
])
function pick(key:string):void {
  if(key==='content')emit('content')
  else if(key==='edit')emit('edit')
  else if(key==='generate')emit('generate')
  else if(key==='sync'&&!props.syncing)emit('sync')
  else if(key==='remove')emit('remove')
}
</script>
<template>
  <WebAgentResourceCard :data-testid="`skill-card-${skill.name}`" :title="skill.name" identity-label="技能" :description="skill.description" primary-label="编辑" :actions="actions" @open="emit('edit')" @action="pick">
    <template #icon><el-icon><Document /></el-icon></template>
    <template #metadata><span>v{{ skill.version }}</span><span>创建者：{{ skill.created_by || '—' }}</span></template>
  </WebAgentResourceCard>
</template>

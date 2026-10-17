<script setup lang="ts">
import { computed } from 'vue'
import { Connection } from '@element-plus/icons-vue'
import WebAgentResourceCard from '@/components/WebAgentResourceCard.vue'
import type { ResourceCardAction } from '@/components/WebAgentResourceCard.vue'
import type { ProviderRowWithMeta } from '@/api/provider'
const props = defineProps<{ row: ProviderRowWithMeta; testing?: boolean }>()
const emit = defineEmits<{ models: []; edit: []; test: []; remove: [] }>()
const typeLabels = { OPENAI: 'OpenAI', ANTHROPIC: 'Anthropic', OLLAMA: 'Ollama', OPENAI_COMPATIBLE: 'OpenAI 兼容' }
const healthLabels = { UP: '正常', DOWN: '不可用', DEGRADED: '缓慢', UNKNOWN: '未探测' }
const healthTypes = { UP: 'success', DOWN: 'danger', DEGRADED: 'warning', UNKNOWN: 'info' } as const
const actions = computed<ResourceCardAction[]>(() => [
  { key: 'edit', label: '编辑' },
  { key: 'test', label: '测试连接', disabled: !props.row.provider.enabled, loading: props.testing, hint: !props.row.provider.enabled ? '提供商已禁用，无法测试连接' : undefined },
  { key: 'remove', label: '软删除', danger: true },
])
const healthTooltip = computed(() => {
  const h = props.row.health
  return [h.latency_ms !== null ? `延迟：${h.latency_ms}ms` : '', h.error_message, h.last_check_at ? `最近探测：${h.last_check_at}` : ''].filter(Boolean).join('\n') || '尚未探测'
})
function pick(key: string): void {
  if (key === 'edit') emit('edit')
  else if (key === 'test' && props.row.provider.enabled && !props.testing) emit('test')
  else if (key === 'remove') emit('remove')
}
</script>
<template>
  <WebAgentResourceCard :data-testid="`provider-card-${row.provider.id}`" :title="row.provider.name" :identity-label="typeLabels[row.provider.type]" :description="row.provider.base_url || '未设置接入地址'" primary-label="模型管理" :actions="actions" @open="emit('models')" @action="pick">
    <template #icon><el-icon><Connection /></el-icon></template>
    <template #metadata>
      <el-tag :type="row.provider.enabled ? 'success' : 'info'" size="small">{{ row.provider.enabled ? '启用' : '禁用' }}</el-tag>
      <el-tag :type="healthTypes[row.health.status] || 'info'" :title="healthTooltip" size="small">{{ healthLabels[row.health.status] || '未探测' }}</el-tag>
      <span>已启用模型：{{ row.model_count ?? '未知' }}</span>
      <span>API密钥：{{ row.provider.api_key_masked || '—' }}</span>
      <span v-if="!row.provider.enabled">已禁用，无法测试连接</span>
    </template>
  </WebAgentResourceCard>
</template>

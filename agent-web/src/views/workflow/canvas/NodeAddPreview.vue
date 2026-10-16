<script setup lang="ts">
import { ref, watch } from 'vue'
import type { NodeV2DTO } from '@/workflow/v2Model'
const props = defineProps<{ proposal: { node: NodeV2DTO; sourceLabel: string; canConnect: boolean; reason: string } | null; readonly?: boolean }>()
const emit = defineEmits<{ confirm: [connect: boolean]; cancel: [] }>()
const connect = ref(false)
watch(() => props.proposal, value => { connect.value = value?.canConnect ?? false }, { immediate: true })
</script>
<template>
  <el-dialog :model-value="proposal !== null" title="添加节点预览" :close-on-click-modal="false" @update:model-value="$event !== true && emit('cancel')">
    <template v-if="proposal">
      <p>添加 {{ proposal.node.name }}（{{ proposal.node.type }}），确认后打开配置。</p>
      <label><input data-testid="add-preview-connect" type="checkbox" v-model="connect" :disabled="readonly || !proposal.canConnect" />从 {{ proposal.sourceLabel }} 连到新节点</label>
      <p v-if="proposal.reason" role="status">{{ proposal.reason }}</p>
      <p>仅创建当前预览的节点和所选连线；配置完成后请预检。</p>
    </template>
    <template #footer>
      <button class="app-btn app-btn--secondary" data-testid="add-preview-cancel" @click="emit('cancel')">取消</button>
      <button class="app-btn app-btn--primary" data-testid="add-preview-confirm" :disabled="readonly || !proposal" @click="emit('confirm', connect && !!proposal?.canConnect)">确认添加</button>
    </template>
  </el-dialog>
</template>

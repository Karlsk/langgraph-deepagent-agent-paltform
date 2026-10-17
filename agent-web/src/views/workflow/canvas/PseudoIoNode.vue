<script setup lang="ts">
import { computed } from 'vue'
import { Handle, Position } from '@vue-flow/core'
import type { PseudoIoNodeData } from '@/workflow/v2IoNodes'

const props = defineProps<{ data: PseudoIoNodeData }>()
const fieldCount = computed(() => props.data.fields.length)
</script>

<template>
  <div
    class="pseudo-io-node"
    :class="[`pseudo-io-node--${data.io}`, { 'pseudo-io-node--invalid': data.invalid }]"
    data-testid="io-node-input"
  >
    <Handle type="source" :position="Position.Right" />
    <strong class="pseudo-io-node__title">开始</strong>
    <span class="pseudo-io-node__count">{{ fieldCount }} 个字段</span>
    <span class="pseudo-io-node__hint">用户输入 Schema</span>
    <p v-if="data.kind === 'chat'" class="pseudo-io-node__note">chat 输入由会话提供</p>
    <p v-if="data.invalid" class="pseudo-io-node__alert" role="alert">
      chat 工作流的 inputs 必须为空
    </p>
  </div>
</template>

<style scoped>
.pseudo-io-node {
  display: flex;
  flex-direction: column;
  gap: 2px;
  box-sizing: border-box;
  width: 220px;
  padding: 10px 14px;
  border: 1.5px dashed var(--color-border-control);
  border-radius: var(--radius-lg);
  background: var(--color-bg-raised);
  color: var(--color-text-secondary);
  font-size: 12px;
}
.pseudo-io-node--invalid { border-color: var(--color-danger-600); }
.pseudo-io-node__title { font-size: 13px; color: var(--color-text-primary); }
.pseudo-io-node__count { color: var(--color-text-tertiary); }
.pseudo-io-node__hint { color: var(--color-text-tertiary); }
.pseudo-io-node__note { margin: 2px 0 0; color: var(--color-text-tertiary); }
.pseudo-io-node__alert { margin: 4px 0 0; color: var(--color-danger-600); }
</style>

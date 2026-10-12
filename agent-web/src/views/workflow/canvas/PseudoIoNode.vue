<script setup lang="ts">
import { Handle, Position } from '@vue-flow/core'
import type { PseudoIoNodeData } from '@/workflow/v2IoNodes'

defineProps<{ data: PseudoIoNodeData }>()
</script>

<template>
  <div
    class="pseudo-io-node"
    :class="[`pseudo-io-node--${data.io}`, { 'pseudo-io-node--invalid': data.invalid }]"
    :data-testid="`io-node-${data.io}`"
  >
    <Handle v-if="data.io === 'input'" type="source" :position="Position.Bottom" />
    <Handle v-else type="target" :position="Position.Top" />
    <strong class="pseudo-io-node__title">{{ data.io === 'input' ? '开始' : '输出' }}</strong>
    <span class="pseudo-io-node__count">{{ data.fields.length }} 个字段</span>
    <span v-if="data.io === 'input'" class="pseudo-io-node__hint">用户输入 Schema</span>
    <span v-else class="pseudo-io-node__hint">输出 Schema · END</span>
    <p v-if="data.io === 'input' && data.kind === 'chat'" class="pseudo-io-node__note">chat 输入由会话提供</p>
    <p v-else-if="data.io === 'output' && data.kind === 'task' && !data.fields.length" class="pseudo-io-node__note">task 需要至少一个输出字段</p>
    <p v-if="data.invalid" class="pseudo-io-node__alert" role="alert">
      {{ data.io === 'input' ? 'chat 工作流的 inputs 必须为空' : '缺少输出字段' }}
    </p>
  </div>
</template>

<style scoped>
.pseudo-io-node {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 148px;
  padding: 10px 14px;
  border: 1.5px dashed var(--color-border-default);
  border-radius: var(--radius-lg);
  background: var(--color-bg-elevated);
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

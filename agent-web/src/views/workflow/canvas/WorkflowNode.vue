<script setup lang="ts">
import { Handle, Position } from '@vue-flow/core'
import type { WorkflowNodeType } from '@/api/workflow'
import type { NodeV2DTO } from '@/workflow/v2Model'
import { computed } from 'vue'

interface Props {
  data: { name: string; type: WorkflowNodeType; config: Record<string, unknown> } | { node: NodeV2DTO; loopOwners?: string[] }
}

const props = defineProps<Props>()
const node = computed(() => 'node' in props.data ? props.data.node : props.data)
</script>

<template>
  <div class="workflow-node" :class="`workflow-node--${node.type}`">
    <div class="workflow-node__icon">
      <span v-if="node.type === 'llm'">🤖</span>
      <span v-else-if="node.type === 'http'">🌐</span>
      <span v-else-if="node.type === 'python'">🐍</span>
      <span v-else-if="node.type === 'subworkflow'">🧩</span>
      <span v-else>⬡</span>
    </div>
    <div class="workflow-node__name">{{ node.name || ('key' in node ? node.key : '') }}<small v-if="'loopOwners' in data && data.loopOwners?.length" class="workflow-node__scope">body · {{ data.loopOwners.join(', ') }}</small></div>
    <Handle type="target" :position="Position.Top" />
    <Handle type="source" :position="Position.Bottom" />
  </div>
</template>

<style scoped>
.workflow-node {
  padding: 12px 16px;
  border-radius: var(--radius-md);
  border: 2px solid var(--color-node-llm);
  background: var(--color-bg-surface);
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 120px;
}

.workflow-node--llm {
  border-color: var(--color-node-llm);
}

.workflow-node--http {
  border-color: var(--color-node-http);
}

.workflow-node--python {
  border-color: var(--color-node-python);
}

.workflow-node--subworkflow {
  border-color: var(--color-node-subworkflow);
}

.workflow-node__icon {
  font-size: 18px;
}

.workflow-node__scope { display: block; font-weight: normal; color: var(--color-text-secondary); }
.workflow-node__name {
  font-weight: 500;
  color: var(--color-text-primary);
}
</style>

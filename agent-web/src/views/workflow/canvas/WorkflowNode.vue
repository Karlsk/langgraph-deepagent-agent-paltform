<script setup lang="ts">
import { computed } from 'vue'
import { Handle, Position } from '@vue-flow/core'
import type { NodeV2DTO } from '@/workflow/v2Model'
import type { CanvasExecution } from '@/workflow/v2RunOverlay'
import { nodeSummary, executionSummary } from '@/workflow/nodePresentation'

interface Props {
  data: { node: NodeV2DTO; loopOwners?: string[]; loopOwnerNames?: string[]; executionInstances?: CanvasExecution[]; onSelectExecution?: () => void; executionSelected?: boolean; displayLabel?: string; onAdd?: () => void }
}
const props = defineProps<Props>()
const node = computed(() => props.data.node)
const title = computed(() => props.data.displayLabel || node.value.name || node.value.key)
const summary = computed(() => nodeSummary(node.value))
const executions = computed(() => executionSummary(props.data.executionInstances ?? []))
const icons: Record<string, string> = { llm: '🤖', react: '🧠', output: '🏁', http: '🌐', python: '🐍', subworkflow: '🧩' }
</script>

<template>
  <div class="workflow-node" :class="[`workflow-node--${node.type}`, { 'is-selected-run': data.executionSelected, 'has-failed': executions.failed > 0, 'is-running': executions.running > 0, 'all-success': executions.total > 0 && executions.success === executions.total }]">
    <header>
      <span class="workflow-node__icon" aria-hidden="true">{{ icons[node.type] ?? '⬡' }}</span>
      <strong class="workflow-node__name" :title="title">{{ title }}</strong>
      <button v-if="data.onAdd" type="button" class="workflow-node__add app-btn app-btn--secondary nodrag nopan" :data-testid="`node-add-${node.key}`" aria-label="在节点旁添加" @click.stop="data.onAdd()">＋</button>
    </header>
    <p class="workflow-node__summary" :title="summary">{{ summary }}</p>
    <small v-if="data.loopOwners?.length" class="workflow-node__scope" :title="(data.loopOwnerNames ?? data.loopOwners).join(', ')">body · {{ (data.loopOwnerNames ?? data.loopOwners).join(', ') }}</small>
    <button v-if="executions.total" type="button" class="workflow-node__status nodrag nopan" data-testid="node-execution-summary" :aria-label="`查看 ${title} 的 ${executions.total} 个运行实例`" @pointerdown.stop @mousedown.stop @keydown.stop @click.stop="data.onSelectExecution?.()">
      <span aria-hidden="true">{{ executions.failed ? '×' : executions.running ? '◷' : executions.success === executions.total ? '✓' : '○' }}</span>
      {{ executions.total }} 次 · 失败 {{ executions.failed }} · 运行中 {{ executions.running }} · 成功 {{ executions.success }}<span v-if="executions.other"> · 其他 {{ executions.other }}</span>
    </button>
    <Handle type="target" :position="Position.Left" />
    <Handle type="source" :position="Position.Right" />
  </div>
</template>

<style scoped>
.workflow-node { box-sizing: border-box; width: 220px; padding: 10px 12px; border-radius: var(--radius-lg); border: 1px solid var(--color-border-control); background: var(--color-bg-surface); color: var(--color-text-primary); }
header { display: flex; align-items: center; gap: 8px; min-width: 0; }
.workflow-node__name { font-size: 13px; font-weight: 600; min-width: 0; flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.workflow-node__icon { flex-shrink: 0; font-size: 17px; }
.workflow-node--llm .workflow-node__icon { color: var(--color-node-llm); }
.workflow-node--http .workflow-node__icon { color: var(--color-node-http); }
.workflow-node--python .workflow-node__icon { color: var(--color-node-python); }
.workflow-node--subworkflow .workflow-node__icon { color: var(--color-node-subworkflow); }
.workflow-node__summary { margin: 8px 0 0; font-size: 12px; color: var(--color-text-secondary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.workflow-node__scope { display: block; margin-top: 4px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--color-text-tertiary); }
.workflow-node__status { display: block; margin-top: 6px; font-size: 10px; line-height: 1.5; color: var(--color-text-secondary); }
.workflow-node__add { flex-shrink: 0; padding: 0 3px; min-height: 20px; }
.workflow-node.all-success { border-color: var(--color-success-600); }
.workflow-node.is-running { border-color: var(--color-primary-500); }
.workflow-node.has-failed { border-color: var(--color-danger-600); }
.is-selected-run { outline: 2px solid var(--color-primary-500); outline-offset: 3px; }
button[data-testid="node-execution-summary"] { color:var(--color-text-secondary);background:var(--color-bg-surface);border:1px solid var(--color-border-default);border-radius:var(--radius-sm);cursor:pointer;text-align:left; }
</style>

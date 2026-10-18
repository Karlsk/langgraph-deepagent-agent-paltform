<script setup lang="ts">
import { computed } from 'vue'
import { Handle, Position } from '@vue-flow/core'
import type { NodeV2DTO } from '@/workflow/v2Model'
import type { CanvasExecution } from '@/workflow/v2RunOverlay'
import { nodeSummary, executionSummary } from '@/workflow/nodePresentation'
const props = defineProps<{ data: { node: NodeV2DTO; displayLabel?: string; loopBounds: { width: number; height: number }; onAdjust?: () => void; onAdd?: () => void; adjusting?: boolean; executionInstances?: CanvasExecution[]; onSelectExecution?: () => void; executionSelected?: boolean } }>()
const summary = computed(() => nodeSummary(props.data.node))
const executions = computed(() => executionSummary(props.data.executionInstances ?? []))
</script>
<template>
  <section class="loop-container" :class="{ 'is-selected-run': data.executionSelected, 'has-failed': executions.failed > 0, 'is-running': executions.running > 0, 'all-success': executions.total > 0 && executions.success === executions.total }" :data-testid="`loop-container-${data.node.key}`" :style="{ width: `${data.loopBounds.width}px`, height: `${data.loopBounds.height}px` }">
    <header>
      <strong :title="data.displayLabel || data.node.name">↻ {{ data.displayLabel || data.node.name }}</strong>
      <p class="loop-summary" :title="summary">{{ summary }}</p>
      <div class="loop-actions">
        <button v-if="data.onAdjust" class="app-btn app-btn--secondary nodrag nopan" :data-testid="`loop-adjust-${data.node.key}`" @click.stop="data.onAdjust()">{{ data.adjusting ? '结束调整成员' : '调整成员' }}</button>
        <button v-if="data.onAdd" class="app-btn app-btn--secondary nodrag nopan" :data-testid="`node-add-${data.node.key}`" aria-label="在循环旁添加" @click.stop="data.onAdd()">＋</button>
      </div>
      <button v-if="executions.total" type="button" class="nodrag nopan" data-testid="node-execution-summary" :aria-label="`查看 ${data.displayLabel || data.node.name || data.node.key} 的 ${executions.total} 个运行实例`" @pointerdown.stop @mousedown.stop @keydown.stop @click.stop="data.onSelectExecution?.()">{{ executions.failed ? '×' : executions.running ? '◷' : executions.success === executions.total ? '✓' : '○' }} {{ executions.total }} 次 · 失败 {{ executions.failed }} · 运行中 {{ executions.running }} · 成功 {{ executions.success }}<span v-if="executions.other"> · 其他 {{ executions.other }}</span></button>
    </header>
    <Handle type="target" :position="Position.Left" />
    <Handle type="source" :position="Position.Right" />
  </section>
</template>
<style scoped>
.loop-container { box-sizing: border-box; border: 2px dashed var(--color-border-control); border-radius: var(--radius-lg); background: color-mix(in srgb, var(--color-bg-surface) 88%, transparent); }
header { box-sizing: border-box; padding: 8px 10px; width: 240px; max-width: 100%; font-size: 11px; }
strong, .loop-summary { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
strong { font-size: 13px; }
p { margin: 4px 0; color: var(--color-text-secondary); }
.loop-actions { display: flex; gap: 4px; }
.loop-actions .app-btn { min-height: 20px; padding: 1px 6px; font-size: 11px; }
[role="status"] { display: block; margin-top: 4px; font-size: 10px; }
.loop-container.all-success { border-color: var(--color-success-600); }
.loop-container.is-running { border-color: var(--color-primary-500); }
.loop-container.has-failed { border-color: var(--color-danger-600); }
.is-selected-run { outline: 2px solid var(--color-primary-500); outline-offset: 3px; }
button[data-testid="node-execution-summary"] { color:var(--color-text-secondary);background:var(--color-bg-surface);border:1px solid var(--color-border-default);border-radius:var(--radius-sm);cursor:pointer;text-align:left; }
</style>

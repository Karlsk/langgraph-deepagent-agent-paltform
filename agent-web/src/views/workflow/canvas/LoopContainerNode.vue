<script setup lang="ts">
import { computed } from 'vue'
import { Handle, Position } from '@vue-flow/core'
import type { NodeV2DTO } from '@/workflow/v2Model'
import type { CanvasExecution } from '@/workflow/v2RunOverlay'
const props = defineProps<{ data: { node: NodeV2DTO; displayLabel?: string; loopBounds: { width: number; height: number }; onAdjust?: () => void; onAdd?: () => void; adjusting?: boolean; executionInstances?: CanvasExecution[] } }>()
const mode = computed(() => props.data.node.config.parallel === true ? 'parallel foreach' : props.data.node.config.while != null ? 'while' : 'foreach')
</script>
<template>
  <section class="loop-container" :data-testid="`loop-container-${data.node.key}`" :style="{ width: `${data.loopBounds.width}px`, height: `${data.loopBounds.height}px` }">
    <header><strong>{{ data.displayLabel || data.node.name }}</strong> · {{ mode }} · 上限 {{ data.node.config.max_iterations ?? '未设置' }}
      <button v-if="data.onAdjust" class="app-btn app-btn--secondary nodrag nopan" :data-testid="`loop-adjust-${data.node.key}`" @click.stop="data.onAdjust()">{{ data.adjusting ? '结束调整成员' : '调整成员' }}</button>
      <button v-if="data.onAdd" class="app-btn app-btn--secondary nodrag nopan" :data-testid="`node-add-${data.node.key}`" @click.stop="data.onAdd()">＋</button>
      <p>成员由显式 body 声明；内部执行顺序由连线决定。</p>
      <ul v-if="data.executionInstances?.length"><li v-for="instance in data.executionInstances" :key="instance.instance_id" :data-instance-id="instance.instance_id">{{ instance.status }} · {{ instance.run_id }} / {{ instance.execution_id }}<span v-if="instance.iteration_index !== null"> · 轮次 {{ instance.iteration_index }}</span><span v-if="instance.sub_run_id"> · 子流 {{ instance.sub_run_id }}</span><span v-if="instance.parent_run_id"> · 子流 · 上级 {{ instance.parent_run_id }}</span></li></ul>
    </header>
    <Handle type="target" :position="Position.Top" />
    <Handle type="source" :position="Position.Bottom" />
  </section>
</template>
<style scoped>
.loop-container { box-sizing: border-box; border: 2px dashed var(--color-border-default); border-radius: var(--radius-md); background: color-mix(in srgb, var(--color-bg-surface) 88%, transparent); }
header { padding: 8px; font-size: 12px; max-width: 500px; }
p { margin: 4px 0; }
ul { max-height: 100px; overflow: auto; }
</style>

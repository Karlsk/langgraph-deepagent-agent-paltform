<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { nodeLabelOf } from '@/workflow/labels'
const props = defineProps<{ definition: WorkflowDefinitionV2DTO; revision: number; source?: string | null; readonly?: boolean }>()
const emit = defineEmits<{ reorder: [payload: { source: string; orderedIndexes: number[]; revision: number }]; edit: [payload: { index: number; revision: number }]; remove: [payload: { index: number; revision: number }] }>()
const sourceKey = ref(props.source ?? props.definition.edges[0]?.source ?? props.definition.nodes[0]?.key ?? '')
watch(() => props.source, value => { if (value && props.definition.nodes.some(node => node.key === value)) sourceKey.value = value })
watch(() => props.definition, value => { if (!value.nodes.some(node => node.key === sourceKey.value)) sourceKey.value = value.edges[0]?.source ?? value.nodes[0]?.key ?? '' })
const rows = computed(() => props.definition.edges.flatMap((edge, index) => edge.source === sourceKey.value ? [{ edge, index }] : []))
const mixed = computed(() => rows.value.some(item => item.edge.condition !== null) && rows.value.some(item => item.edge.condition === null))
function reorder(at: number, offset: number): void {
  if (props.readonly || at + offset < 0 || at + offset >= rows.value.length) return
  const order = rows.value.map(row => row.index)
  ;[order[at], order[at + offset]] = [order[at + offset]!, order[at]!]
  emit('reorder', { source: sourceKey.value, orderedIndexes: order, revision: props.revision })
}
</script>
<template>
  <section class="branch-panel" data-testid="branch-panel" aria-label="有序分支">
    <label>分支来源 <select data-testid="branch-source" v-model="sourceKey"><option v-for="node in definition.nodes" :key="node.key" :value="node.key">{{ nodeLabelOf(definition, node.key) }}</option></select></label>
    <p>条件从上到下 first-match；全部未命中会报错。多个无条件出口表示并行。</p>
    <p v-if="mixed" role="alert">条件出口与无条件出口不能混用，请修正并预检。</p>
    <ol><li v-for="(row, position) in rows" :key="`${revision}:${row.index}`" :data-edge-index="row.index">
      <span>{{ row.edge.label || row.edge.condition?.op || '无条件' }} → {{ nodeLabelOf(definition, row.edge.target) }}</span>
      <button class="app-btn app-btn--secondary" :data-testid="`branch-up-${row.index}`" :disabled="readonly || position === 0" @click="reorder(position, -1)">上移</button>
      <button class="app-btn app-btn--secondary" :data-testid="`branch-down-${row.index}`" :disabled="readonly || position === rows.length - 1" @click="reorder(position, 1)">下移</button>
      <button class="app-btn app-btn--secondary" :data-testid="`branch-edit-${row.index}`" :disabled="readonly" @click="!readonly && emit('edit', { index: row.index, revision })">编辑</button>
      <button class="app-btn app-btn--danger" :data-testid="`branch-remove-${row.index}`" :disabled="readonly" @click="!readonly && emit('remove', { index: row.index, revision })">删除</button>
    </li></ol>
    <p v-if="!rows.length">暂无出口。拖动节点 handle 创建连线后，可在这里配置条件与顺序。</p>
  </section>
</template>
<style scoped>
.branch-panel { max-height: 180px; overflow: auto; font-size: 12px; }
p { margin: 4px 0; }
li { padding: 3px; display: flex; align-items: center; gap: 4px; }
li span { flex: 1; min-width: 0; overflow-wrap: anywhere; }
ol { padding-left: 20px; margin: 4px 0; }
</style>

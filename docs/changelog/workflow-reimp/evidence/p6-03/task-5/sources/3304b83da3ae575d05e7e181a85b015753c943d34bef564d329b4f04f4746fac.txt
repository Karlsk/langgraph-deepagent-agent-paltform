<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { CatalogEntryDTO, FieldDefDTO, VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { DEFAULT_OUTPUTS } from '../canvas/nodeCatalog'
const props = withDefaults(defineProps<{ definition: WorkflowDefinitionV2DTO; catalog: VariableCatalogDTO | null; readonly?: boolean }>(), { readonly: false })
const emit = defineEmits<{ select: [value: { ref: string[] } | string] }>()
const selected = ref('')
function expand(fields: FieldDefDTO[], prefix: string[], depth = 1): CatalogEntryDTO[] {
  return fields.flatMap(field => {
    const path = [...prefix, field.key]
    return [{ path, type: field.type, description: field.description }, ...(field.type === 'object' && depth < 3 ? expand(field.fields ?? [], path, depth + 1) : [])]
  })
}
const entries = computed<CatalogEntryDTO[]>(() => {
  const catalog = props.catalog
  if (catalog) return [...catalog.sys, ...catalog.input, ...catalog.config, ...catalog.state,
    ...Object.values(catalog.nodes).flatMap(node => [...node.outputs, ...node.meta])]
  const def = props.definition
  const sys: CatalogEntryDTO[] = ['trace_id', 'run_id', 'started_at'].map(key => ({ path: ['sys', key], type: 'str', description: '' }))
  if (def.kind === 'chat') sys.push({ path: ['sys', 'history'], type: 'list', description: '' }, { path: ['sys', 'history_text'], type: 'str', description: '' })
  if (def.nodes.some(node => node.type === 'loop')) sys.push({ path: ['sys', 'iteration_index'], type: 'int', description: '仅 loop 内' }, { path: ['sys', 'iteration_item'], type: 'json', description: '仅 loop 内' })
  return [...sys, ...(def.kind === 'chat' ? [{ path: ['input', 'query'], type: 'str', description: '' }] : expand(def.inputs, ['input'])),
    ...Object.keys(def.config).map(key => ({ path: ['config', key], type: 'json', description: '' })),
    ...Object.entries(def.state).map(([key, value]) => ({ path: ['state', key], type: value.type, description: `reducer=${value.reducer}` })),
    ...def.nodes.flatMap(node => [...expand(node.outputs.length ? node.outputs : DEFAULT_OUTPUTS[node.type] ?? [], ['nodes', node.key, 'outputs']),
      { path: ['nodes', node.key, 'meta', 'finished_at'], type: 'str', description: '' }])]
})
const templateAllowed = computed(() => entries.value.find(entry => JSON.stringify(entry.path) === selected.value)?.path.every(segment => segment.length > 0 && !/[.{}]/.test(segment)) ?? false)
watch(entries, () => { selected.value = '' })
function insert(template: boolean): void {
  if (props.readonly) return
  const entry = entries.value.find(item => JSON.stringify(item.path) === selected.value)
  if (!entry || (template && !templateAllowed.value)) return
  emit('select', template ? '${' + entry.path.join('.') + '}' : { ref: [...entry.path] })
}
</script>
<template>
  <div class="variable-picker-v2">
    <p>{{ catalog ? '权威变量目录（服务端）' : '暂定变量候选（当前草稿，尚未预检）' }}；引用可见性与类型仍由后端校验。</p>
    <select data-testid="variable-path" v-model="selected" :disabled="readonly" aria-label="变量路径">
      <option value="">选择变量</option>
      <option v-for="entry in entries" :key="JSON.stringify(entry.path)" :value="JSON.stringify(entry.path)">{{ entry.path.join('.') }} · {{ entry.type }} {{ entry.description }}</option>
    </select>
    <button data-testid="insert-ref" class="app-btn app-btn--secondary" type="button" :disabled="readonly || !selected" @click="insert(false)">插入 ref</button>
    <button data-testid="insert-template" class="app-btn app-btn--secondary" type="button" :disabled="readonly || !selected || !templateAllowed" @click="insert(true)">插入模板</button>
  </div>
</template>
<style scoped>
.variable-picker-v2 p { font-size: 12px; color: var(--color-text-secondary); }
.variable-picker-v2 select { max-width: 100%; }
</style>

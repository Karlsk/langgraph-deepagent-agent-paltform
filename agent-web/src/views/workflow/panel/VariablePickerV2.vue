<script setup lang="ts">
import { useNodeDescriptorContext } from '@/composables/useNodeDescriptors'
import { computed, onMounted, ref, watch } from 'vue'
import { useVariableCandidates } from '@/composables/useVariableCandidates'
import type { FieldTypeDTO, VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { candidateReasonLabel, provisionalCandidates, type VariableCandidateDTO, type VariableConsumerDTO } from '@/workflow/variableCandidates'
import { refLabelOf } from '@/workflow/labels'
const descriptors = useNodeDescriptorContext()
const props = withDefaults(defineProps<{
  definition: WorkflowDefinitionV2DTO; catalog: VariableCatalogDTO | null; readonly?: boolean;
  consumer?: VariableConsumerDTO | null; acceptedTypes?: FieldTypeDTO[] | null; currentPath?: string[] | null;
}>(), { readonly: false, consumer: null, acceptedTypes: null, currentPath: null })
const emit = defineEmits<{ select: [value: { ref: string[] } | string] }>()
const selected = ref(props.currentPath ? JSON.stringify(props.currentPath) : '')
const search = ref('')
const state = useVariableCandidates(() => props.consumer ? {
  definition: props.definition, consumer: props.consumer,
  ...(props.acceptedTypes !== null ? { accepted_types: props.acceptedTypes } : {}),
} : null, () => descriptors.value?.revision ?? null)
const entries = computed(() => state.authoritative.value ? state.entries.value
  : provisionalCandidates(props.definition, descriptors.value, props.consumer, props.acceptedTypes, props.catalog))
const chosen = computed(() => entries.value.find(item => JSON.stringify(item.path) === selected.value))
const templateAllowed = computed(() => chosen.value?.path.every(segment => segment.length > 0 && !/[.{}]/.test(segment)) ?? false)
const refAllowed = computed(() => chosen.value?.available && (!props.consumer || props.consumer.binding_mode === 'ref'))
const interpolationAllowed = computed(() => chosen.value?.available && templateAllowed.value && (!props.consumer || props.consumer.binding_mode === 'template'))
const labels: Record<VariableCandidateDTO['source'], string> = {
  input: '工作流输入', node: '节点输出', sys: '系统变量', config: '工作流配置', meta: '节点元数据', state: '状态变量',
}
const groups = computed(() => (Object.keys(labels) as VariableCandidateDTO['source'][]).map(source => ({
  source, label: labels[source], entries: entries.value.filter(entry => entry.source === source
    && (!search.value || `${entry.label} ${entry.path.join('.')} ${entry.type} ${entry.reason ?? ''}`.toLowerCase().includes(search.value.toLowerCase()))),
})).filter(group => group.entries.length))
watch(() => props.currentPath, path => { if (path) selected.value = JSON.stringify(path) }, { deep: true })
watch(() => JSON.stringify(props.consumer), () => { if (props.consumer) void state.refresh() })
onMounted(() => { if (props.consumer) void state.refresh() })
function insert(template: boolean): void {
  const entry = chosen.value
  if (props.readonly || !entry || !(template ? interpolationAllowed.value : refAllowed.value)) return
  emit('select', template ? '${' + entry.path.join('.') + '}' : { ref: [...entry.path] })
}
</script>
<template>
  <div class="variable-picker-v2">
    <p>{{ state.authoritative.value ? '权威变量候选（当前字段预检）' : catalog ? '服务端声明目录（当前字段尚未预检）' : '暂定变量候选（当前草稿，尚未预检）' }}；声明、类型和作用域检查不保证运行值一定存在。</p>
    <p v-if="currentPath" data-testid="current-binding">当前绑定：{{ refLabelOf(definition, currentPath) }}{{ chosen?.available ? '' : '（保留原值，等待校验或修正）' }}</p>
    <p v-if="state.error.value" role="status">{{ state.error.value }}</p>
    <label>搜索变量 <input data-testid="variable-search" v-model="search" :disabled="readonly" /></label>
    <select data-testid="variable-path" v-model="selected" :disabled="readonly" aria-label="变量路径" @focus="consumer && !state.authoritative.value && !state.loading.value && state.refresh()">
      <option value="">选择变量</option>
      <option v-if="currentPath && !entries.some(entry => JSON.stringify(entry.path) === JSON.stringify(currentPath))" :value="JSON.stringify(currentPath)" disabled>{{ refLabelOf(definition, currentPath) }}（原绑定，当前目录不可用）</option>
      <optgroup v-for="group in groups" :key="group.source" :label="group.label">
        <option v-for="entry in group.entries" :key="JSON.stringify(entry.path)" :value="JSON.stringify(entry.path)" :disabled="!entry.available">{{ entry.label }} · {{ entry.type }}{{ entry.reason ? ` · ${candidateReasonLabel(entry.reason)}` : '' }}</option>
      </optgroup>
    </select>
    <button data-testid="insert-ref" class="app-btn app-btn--secondary" type="button" :disabled="readonly || !refAllowed" @click="insert(false)">插入 ref</button>
    <button data-testid="insert-template" class="app-btn app-btn--secondary" type="button" :disabled="readonly || !interpolationAllowed" @click="insert(true)">插入模板</button>
    <button v-if="consumer" data-testid="refresh-candidates" class="app-btn app-btn--secondary" type="button" :disabled="state.loading.value" @click="state.refresh()">{{ state.loading.value ? '预检中…' : '刷新候选' }}</button>
  </div>
</template>
<style scoped>
.variable-picker-v2 p { font-size: 12px; color: var(--color-text-secondary); }
.variable-picker-v2 label { display: flex; flex-direction: column; font-size: 12px; }
.variable-picker-v2 select, .variable-picker-v2 input { max-width: 100%; }
</style>

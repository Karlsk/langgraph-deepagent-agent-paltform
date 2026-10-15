<script setup lang="ts">
import { computed, ref } from 'vue'
import { useWorkflowFieldDrafts } from '@/composables/useWorkflowFieldDrafts'
import { draftWithin, type DraftOwner } from '@/workflow/fieldDrafts'
import type { FieldDefDTO, FieldTypeDTO, VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import BoundValueField from './BoundValueField.vue'
import type { VariableConsumerDTO } from '@/workflow/variableCandidates'

const props = withDefaults(defineProps<{
  modelValue: unknown; kind: 'object' | 'list'; owner: DraftOwner; field?: FieldDefDTO;
  testId?: string; readonly?: boolean; supportsRef?: boolean; supportsTemplate?: boolean; consumer?: VariableConsumerDTO | null; secretKeys?: string[]; itemType?: FieldTypeDTO; definition?: WorkflowDefinitionV2DTO; catalog?: VariableCatalogDTO | null;
}>(), { testId: '', readonly: false, catalog: null, supportsRef: true, supportsTemplate: true })
const emit = defineEmits<{ 'update:modelValue': [value: unknown]; 'draft-change': [] }>()
const drafts = useWorkflowFieldDrafts()
const newKey = ref('')
const newType = ref('str')
const array = computed(() => Array.isArray(props.modelValue) ? props.modelValue : [])
const object = computed<Record<string, unknown>>(() => props.modelValue !== null && typeof props.modelValue === 'object' && !Array.isArray(props.modelValue) ? props.modelValue as Record<string, unknown> : {})
const keys = computed(() => props.kind === 'list' ? array.value.map((_, i) => String(i)) : [...new Set([...(props.field?.fields?.map(field => field.key) ?? []), ...Object.keys(object.value)])])
const blocked = computed(() => drafts.blockingReasons.value.some(item => draftWithin(props.owner, item.owner)))
function ownerFor(key: string): DraftOwner { return { nodeKey: props.owner.nodeKey, fieldPath: [...props.owner.fieldPath, key] } }
function value(key: string): unknown { return props.kind === 'list' ? array.value[Number(key)] : object.value[key] }
function commit(key: string, updated: unknown): void {
  if (props.readonly) return
  const next = props.kind === 'list' ? [...array.value] : { ...object.value }
  if (Array.isArray(next)) next[Number(key)] = updated
  else Object.defineProperty(next, key, { value: updated, enumerable: true, configurable: true, writable: true })
  emit('draft-change'); emit('update:modelValue', next)
}
function remove(key: string): void {
  if (props.readonly || blocked.value) return
  const next = props.kind === 'list' ? array.value.filter((_, i) => i !== Number(key)) : { ...object.value }
  if (!Array.isArray(next)) delete next[key]
  drafts.discardField(ownerFor(key))
  emit('draft-change'); emit('update:modelValue', next)
}
function move(key: string, offset: number): void {
  if (props.readonly || blocked.value || props.kind !== 'list') return
  const next = [...array.value], index = Number(key), target = index + offset
  if (target < 0 || target >= next.length) return
  ;[next[index], next[target]] = [next[target], next[index]]
  // Only valid formatting drafts remain; discard index-owned formatting rather than assigning it to a different row.
  drafts.discardField(props.owner)
  emit('draft-change'); emit('update:modelValue', next)
}
function add(): void {
  if (props.readonly || blocked.value) return
  const values: Record<string, unknown> = { str: '', int: 0, float: 0, bool: false, object: {}, list: [], null: null }
  const added = values[newType.value]
  if (props.kind === 'list') { emit('draft-change'); emit('update:modelValue', [...array.value, added]); return }
  if (!newKey.value || Object.hasOwn(object.value, newKey.value) || props.field?.fields !== undefined && props.field.fields !== null) return
  emit('draft-change'); emit('update:modelValue', { ...object.value, [newKey.value]: added }); newKey.value = ''
}
</script>
<template>
  <fieldset class="structured-value-editor" :disabled="readonly">
    <legend>{{ kind === 'list' ? '数组条目' : '对象字段' }}</legend>
    <p v-if="!keys.length">{{ kind === 'list' ? '空数组 []' : '空对象 {}' }}{{ modelValue === undefined ? '（尚未设置）' : '' }}</p>
    <div v-for="key in keys" :key="key" class="structured-value-editor__row">
      <BoundValueField :model-value="value(key)" :type="itemType" :secret-keys="secretKeys" :field="field?.fields?.find(item => item.key === key)" :title="key" :owner="ownerFor(key)" :test-id="`${testId}-${key}`" :definition="definition" :catalog="catalog" :supports-ref="supportsRef" :supports-template="supportsTemplate" :consumer="consumer ? { ...consumer, field_path: [...consumer.field_path, key] } : null" :readonly="readonly" @update:model-value="commit(key, $event)" @clear="remove(key)" @draft-change="emit('draft-change')" />
      <template v-if="kind === 'list'">
        <button type="button" class="app-btn app-btn--secondary" :disabled="blocked || key === '0'" @click="move(key, -1)">上移</button>
        <button type="button" class="app-btn app-btn--secondary" :disabled="blocked || Number(key) === array.length - 1" @click="move(key, 1)">下移</button>
      </template>
    </div>
    <p v-if="blocked">存在未提交草稿；修复或放弃后才能删除或调整条目顺序。</p>
    <template v-if="kind === 'list' || field?.fields == null">
      <input v-if="kind === 'object'" v-model="newKey" :data-testid="`${testId}-new-key`" aria-label="新字段名" />
      <select v-model="newType" :data-testid="`${testId}-new-type`" aria-label="新值类型"><option v-for="type in ['str', 'int', 'float', 'bool', 'object', 'list', 'null']" :key="type" :value="type">{{ type }}</option></select>
      <button :data-testid="`${testId}-add`" class="app-btn app-btn--secondary" type="button" :disabled="blocked" @click="add">添加条目</button>
    </template>
  </fieldset>
</template>
<style scoped>
.structured-value-editor { min-width: 0; border: 1px solid var(--color-border-default); }
.structured-value-editor__row { margin-block: 6px; }
.structured-value-editor p { font-size: 12px; color: var(--color-text-secondary); }
</style>

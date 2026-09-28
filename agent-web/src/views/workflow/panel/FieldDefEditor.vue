<script setup lang="ts">
import { ref, watch } from 'vue'
import { cloneV2Value, type FieldDefDTO, type FieldTypeDTO } from '@/workflow/v2Model'

const props = withDefaults(defineProps<{ modelValue: FieldDefDTO[]; readonly?: boolean; path?: string }>(), { readonly: false, path: '' })
const emit = defineEmits<{ 'update:modelValue': [value: FieldDefDTO[]]; 'draft-validity': [invalid: boolean] }>()
const errors = ref<Record<number, string>>({})
const drafts = ref<Record<number, string>>({})
const childInvalid = ref<Record<number, boolean>>({})
let nextRowId = 0
const rowIds = ref<number[]>(props.modelValue.map(() => nextRowId++))
watch(() => props.modelValue.length, (length) => {
  while (rowIds.value.length < length) rowIds.value.push(nextRowId++)
  while (rowIds.value.length > length) rowIds.value.pop()
})
const types: FieldTypeDTO[] = ['str', 'int', 'float', 'bool', 'json', 'list', 'object']

function id(field: FieldDefDTO): string { return `${props.path}${field.key}` }
function rowId(index: number): number { return rowIds.value[index] }
function defaultText(value: unknown): string { return JSON.stringify(value) ?? 'null' }
function notifyValidity(): void { emit('draft-validity', Object.keys(errors.value).length > 0 || Object.values(childInvalid.value).some(Boolean)) }
function setChildValidity(key: number, invalid: boolean): void {
  childInvalid.value[key] = invalid
  notifyValidity()
}
function replace(index: number, patch: Partial<FieldDefDTO>): void {
  if (props.readonly) return
  const next = cloneV2Value(props.modelValue)
  next[index] = { ...next[index], ...patch }
  emit('update:modelValue', next)
}
function changeDefault(index: number, event: Event): void {
  const raw = (event.target as HTMLTextAreaElement).value
  const key = rowId(index)
  drafts.value[key] = raw
  try {
    const parsed: unknown = JSON.parse(raw)
    delete errors.value[key]
    delete drafts.value[key]
    replace(index, { default: parsed })
  } catch { errors.value[key] = '默认值必须是有效 JSON' }
  notifyValidity()
}
function changeType(index: number, event: Event): void {
  const type = (event.target as HTMLSelectElement).value as FieldTypeDTO
  const field = props.modelValue[index]
  if (type !== 'object') {
    delete childInvalid.value[rowId(index)]
    notifyValidity()
  }
  replace(index, { type, fields: type === 'object' ? (field.fields ?? []) : null })
}
function add(): void {
  if (props.readonly) return
  rowIds.value.push(nextRowId++)
  emit('update:modelValue', [...cloneV2Value(props.modelValue), { key: 'new_field', type: 'str', required: true, default: null, description: '' }])
}
function remove(index: number): void {
  if (props.readonly) return
  const key = rowId(index)
  delete errors.value[key]
  delete drafts.value[key]
  delete childInvalid.value[key]
  rowIds.value.splice(index, 1)
  emit('update:modelValue', props.modelValue.filter((_, position) => position !== index))
  notifyValidity()
}
function addChild(index: number): void {
  const field = props.modelValue[index]
  replace(index, { fields: [...(field.fields ?? []), { key: 'new_field', type: 'str', required: true, default: null, description: '' }] })
}
</script>

<template>
  <div class="field-def-editor">
    <div v-for="(field, index) in modelValue" :key="rowId(index)" class="field-def-editor__row">
      <label>字段 <input :data-testid="`field-${id(field)}-key`" :value="field.key" :disabled="readonly" @change="replace(index, { key: ($event.target as HTMLInputElement).value })" /></label>
      <label>类型 <select :data-testid="`field-${id(field)}-type`" :value="field.type" :disabled="readonly" @change="changeType(index, $event)">
        <option v-for="type in types" :key="type" :value="type">{{ type }}</option>
      </select></label>
      <label>必填 <input :data-testid="`field-${id(field)}-required`" type="checkbox" :checked="field.required" :disabled="readonly" @change="replace(index, { required: ($event.target as HTMLInputElement).checked })" /></label>
      <label>默认值 JSON <textarea :data-testid="`field-${id(field)}-default`" :value="drafts[rowId(index)] ?? defaultText(field.default)" :readonly="readonly" @input="changeDefault(index, $event)" /></label>
      <label>说明 <input :value="field.description" :disabled="readonly" @change="replace(index, { description: ($event.target as HTMLInputElement).value })" /></label>
      <span v-if="errors[rowId(index)]" role="alert">{{ errors[rowId(index)] }}</span>
      <button v-if="!readonly" class="app-btn app-btn--danger" type="button" @click="remove(index)">删除字段</button>
      <div v-if="field.type === 'object'" class="field-def-editor__children">
        <FieldDefEditor :model-value="field.fields ?? []" :readonly="readonly" :path="`${id(field)}-`" @update:model-value="replace(index, { fields: $event })" @draft-validity="setChildValidity(rowId(index), $event)" />
        <button v-if="!readonly" :data-testid="`field-${id(field)}-add-child`" class="app-btn app-btn--secondary" type="button" @click="addChild(index)">添加子字段</button>
      </div>
    </div>
    <button v-if="!readonly" class="app-btn app-btn--secondary" type="button" @click="add">添加字段</button>
  </div>
</template>

<style scoped>
.field-def-editor__row { display: flex; flex-wrap: wrap; gap: 8px; padding: 8px 0; border-bottom: 1px solid var(--color-border-default); }
.field-def-editor__children { width: 100%; margin-left: 16px; border-left: 2px solid var(--color-border-default); padding-left: 12px; }
.field-def-editor label { display: flex; flex-direction: column; gap: 3px; font-size: 12px; }
.field-def-editor textarea { min-height: 32px; }
</style>

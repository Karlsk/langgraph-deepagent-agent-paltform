<script setup lang="ts">
import { computed, inject, ref, watch } from 'vue'
import { useWorkflowFieldDrafts } from '@/composables/useWorkflowFieldDrafts'
import { WORKFLOW_FIELD_CONTEXT, draftWithin, parseFiniteJson, type DraftOwner } from '@/workflow/fieldDrafts'
import { cloneV2Value, type FieldDefDTO, type FieldTypeDTO } from '@/workflow/v2Model'

const props = withDefaults(defineProps<{ modelValue: FieldDefDTO[]; readonly?: boolean; path?: string; lockTypes?: boolean; depth?: number; maxDepth?: number; fieldPath?: string[] }>(), { readonly: false, path: '', lockTypes: false, depth: 1, maxDepth: 3 })
const emit = defineEmits<{ 'update:modelValue': [value: FieldDefDTO[]]; 'draft-validity': [invalid: boolean] }>()
const owned = useWorkflowFieldDrafts()
const context = inject(WORKFLOW_FIELD_CONTEXT, null)
const ownedRoot = computed<DraftOwner | null>(() => context && props.fieldPath ? { nodeKey: context.nodeKey.value, fieldPath: props.fieldPath } : null)
const ownedInvalid = computed(() => ownedRoot.value !== null && owned.blockingReasons.value.some(item => draftWithin(ownedRoot.value!, item.owner)))
function partOwner(index: number, key: string): string | undefined { return ownedRoot.value ? JSON.stringify({ ...ownedRoot.value, fieldPath: [...ownedRoot.value.fieldPath, String(index), key] }) : undefined }
function defaultOwner(index: number): DraftOwner | null { return ownedRoot.value ? { ...ownedRoot.value, fieldPath: [...ownedRoot.value.fieldPath, String(index), 'default'] } : null }
function defaultDraft(index: number) { const owner = defaultOwner(index); return owner ? owned.read(owner) : null }
function discardDefault(index: number): void {
  if (props.readonly) return
  const owner = defaultOwner(index)
  if (owner) owned.clear(owner)
  delete errors.value[rowId(index)]; delete drafts.value[rowId(index)]
  notifyValidity()
}
const errors = ref<Record<number, string>>({})
const drafts = ref<Record<number, string>>({})
const childInvalid = ref<Record<number, boolean>>({})
let nextRowId = 0
const rowIds = ref<number[]>(props.modelValue.map(() => nextRowId++))
let previousFields = cloneV2Value(props.modelValue)
let pendingUpdate: { value: string; ids: number[] } | undefined

// Parent updates clone DTOs, so acknowledge our last emitted value by content.
// Only that echo may preserve identity across a key edit; external updates use
// unique field keys. Ambiguous duplicate keys get fresh IDs instead of drafts.
watch(() => cloneV2Value(props.modelValue), (fields) => {
  const echo = pendingUpdate?.value === JSON.stringify(fields)
  const previousIds = rowIds.value
  rowIds.value = echo ? pendingUpdate!.ids : fields.map((field) => {
    const matches = previousFields.flatMap((previous, index) => previous.key === field.key ? [index] : [])
    if (matches.length !== 1 || fields.filter((candidate) => candidate.key === field.key).length !== 1) return nextRowId++
    const index = matches[0]
    const key = previousIds[index]
    if (previousFields[index].type !== field.type || defaultText(previousFields[index].default) !== defaultText(field.default)) {
      delete drafts.value[key]
      delete errors.value[key]
    }
    return key
  })
  pendingUpdate = undefined
  const retained = new Set(rowIds.value)
  for (const key of previousIds) {
    if (!retained.has(key)) clearRow(key)
  }
  fields.forEach((field, index) => {
    if (field.type !== 'object') delete childInvalid.value[rowId(index)]
  })
  previousFields = fields
  notifyValidity()
})

function clearRow(key: number): void {
  delete errors.value[key]
  delete drafts.value[key]
  delete childInvalid.value[key]
}
function update(value: FieldDefDTO[], ids: number[] = rowIds.value): void {
  pendingUpdate = { value: JSON.stringify(value), ids: [...ids] }
  emit('update:modelValue', value)
}
const types: FieldTypeDTO[] = ['str', 'int', 'float', 'bool', 'json', 'list', 'object']

function id(field: FieldDefDTO): string { return `${props.path}${field.key}` }
function rowId(index: number): number { return rowIds.value[index] }
function defaultText(value: unknown): string { return JSON.stringify(value) ?? 'null' }
function notifyValidity(): void { emit('draft-validity', ownedInvalid.value || Object.keys(errors.value).length > 0 || Object.values(childInvalid.value).some(Boolean)) }
function setChildValidity(key: number, invalid: boolean): void {
  childInvalid.value[key] = invalid
  notifyValidity()
}
function replace(index: number, patch: Partial<FieldDefDTO>): void {
  if (props.readonly) return
  const next = cloneV2Value(props.modelValue)
  next[index] = { ...next[index], ...patch }
  update(next)
}
function changeDefault(index: number, event: Event): void {
  if (props.readonly) return
  const owner = defaultOwner(index)
  const raw = (event.target as HTMLTextAreaElement).value
  const key = rowId(index)
  drafts.value[key] = raw
  try {
    const parsed: unknown = parseFiniteJson(raw)
    if (owner) owned.clear(owner)
    delete errors.value[key]
    delete drafts.value[key]
    replace(index, { default: parsed })
  } catch {
    errors.value[key] = '默认值必须是有效 JSON'
    if (owner) owned.write(owner, { raw, mode: 'json', error: errors.value[key] })
  }
  notifyValidity()
}
function changeType(index: number, event: Event): void {
  if (props.readonly || ownedInvalid.value) return
  const type = (event.target as HTMLSelectElement).value as FieldTypeDTO
  const field = props.modelValue[index]
  if (type !== 'object') {
    delete childInvalid.value[rowId(index)]
    notifyValidity()
  }
  replace(index, { type, fields: type === 'object' ? (field.fields ?? []) : null })
}
function add(): void {
  if (props.readonly || props.depth > props.maxDepth) return
  update([...cloneV2Value(props.modelValue), { key: 'new_field', type: 'str', required: true, default: null, description: '' }], [...rowIds.value, nextRowId++])
}
function remove(index: number): void {
  if (props.readonly || ownedInvalid.value) return
  const key = rowId(index)
  clearRow(key)
  update(props.modelValue.filter((_, position) => position !== index), rowIds.value.filter((_, position) => position !== index))
  notifyValidity()
}
function addChild(index: number): void {
  if (props.readonly || props.depth >= props.maxDepth) return
  const field = props.modelValue[index]
  replace(index, { fields: [...(field.fields ?? []), { key: 'new_field', type: 'str', required: true, default: null, description: '' }] })
}
watch(owned.blockingReasons, notifyValidity, { immediate: true })
</script>

<template>
  <div class="field-def-editor">
    <div v-for="(field, index) in modelValue" :key="rowId(index)" class="field-def-editor__row">
      <label>字段 <input :data-workflow-field-owner="partOwner(index, 'key')" :data-testid="`field-${id(field)}-key`" :value="field.key" :disabled="readonly" @change="replace(index, { key: ($event.target as HTMLInputElement).value })" /></label>
      <label>类型 <select :data-workflow-field-owner="partOwner(index, 'type')" :data-testid="`field-${id(field)}-type`" :value="field.type" :disabled="readonly || lockTypes || ownedInvalid" @change="changeType(index, $event)">
        <option v-for="type in types" :key="type" :value="type">{{ type }}</option>
      </select></label>
      <label>必填 <input :data-workflow-field-owner="partOwner(index, 'required')" :data-testid="`field-${id(field)}-required`" type="checkbox" :checked="field.required" :disabled="readonly" @change="replace(index, { required: ($event.target as HTMLInputElement).checked })" /></label>
      <label>默认值 JSON <textarea :data-workflow-field-owner="defaultOwner(index) ? JSON.stringify(defaultOwner(index)) : undefined" :data-testid="`field-${id(field)}-default`" :value="defaultDraft(index)?.raw ?? drafts[rowId(index)] ?? defaultText(field.default)" :readonly="readonly" @input="changeDefault(index, $event)" /></label>
      <label>说明 <input :data-workflow-field-owner="partOwner(index, 'description')" :value="field.description" :disabled="readonly" @change="replace(index, { description: ($event.target as HTMLInputElement).value })" /></label>
      <span v-if="defaultDraft(index)?.error || errors[rowId(index)]" role="alert">{{ defaultDraft(index)?.error || errors[rowId(index)] }}</span>
      <button v-if="!readonly && (defaultDraft(index)?.error || errors[rowId(index)])" class="app-btn app-btn--secondary" type="button" @click="discardDefault(index)">放弃默认值草稿</button>
      <button v-if="!readonly" class="app-btn app-btn--danger" type="button" :disabled="ownedInvalid" @click="remove(index)">删除字段</button>
      <div v-if="field.type === 'object'" class="field-def-editor__children">
        <FieldDefEditor :model-value="field.fields ?? []" :depth="depth + 1" :max-depth="maxDepth" :field-path="fieldPath ? [...fieldPath, String(index), 'fields'] : undefined" :readonly="readonly" :lock-types="lockTypes" :path="`${id(field)}-`" @update:model-value="replace(index, { fields: $event })" @draft-validity="setChildValidity(rowId(index), $event)" />
        <p v-if="depth >= maxDepth">已到对象字段深度上限；list 不声明元素 schema。</p>
    <p v-if="ownedInvalid">默认值草稿未提交；修复或放弃后才能删除字段或切换类型。</p>
    <button v-if="!readonly && !lockTypes" :data-testid="`field-${id(field)}-add-child`" :disabled="depth >= maxDepth" class="app-btn app-btn--secondary" type="button" @click="addChild(index)">添加子字段</button>
      </div>
    </div>
    <button v-if="!readonly && !lockTypes" class="app-btn app-btn--secondary" type="button" :disabled="depth > maxDepth" @click="add">添加字段</button>
  </div>
</template>

<style scoped>
.field-def-editor__row { display: flex; flex-wrap: wrap; gap: 8px; padding: 8px 0; border-bottom: 1px solid var(--color-border-default); }
.field-def-editor__children { width: 100%; margin-left: 16px; border-left: 2px solid var(--color-border-default); padding-left: 12px; }
.field-def-editor label { display: flex; flex-direction: column; gap: 3px; font-size: 12px; }
.field-def-editor textarea { min-height: 32px; }
</style>

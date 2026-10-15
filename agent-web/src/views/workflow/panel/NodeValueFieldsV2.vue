<script setup lang="ts">
import { computed, inject, ref } from 'vue'
import type { FieldTypeDTO, VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { isStringField } from '@/workflow/v2ParamTypes'
import { useNodeDescriptorContext } from '@/composables/useNodeDescriptors'
import BoundValueField from './BoundValueField.vue'
import { WORKFLOW_FIELD_CONTEXT } from '@/workflow/fieldDrafts'
import { useWorkflowFieldDrafts } from '@/composables/useWorkflowFieldDrafts'
const props = withDefaults(defineProps<{
  title?: string; labels?: Record<string, string>; modelValue: Record<string, unknown>; keys: string[]; section: 'inputs' | 'config'; nodeType?: string;
  defaults?: Record<string, unknown>; readonly?: boolean; dynamic?: boolean;
  definition?: WorkflowDefinitionV2DTO; catalog?: VariableCatalogDTO | null;
}>(), { nodeType: '', readonly: false, dynamic: false, defaults: () => ({}), catalog: null })
const emit = defineEmits<{ 'update:modelValue': [value: Record<string, unknown>]; 'draft-validity': [invalid: boolean]; 'draft-change': [] }>()
const descriptors = useNodeDescriptorContext()
const descriptor = computed(() => descriptors.value?.node_types.find(item => item.type === props.nodeType))
const context = inject(WORKFLOW_FIELD_CONTEXT, null)
const owned = useWorkflowFieldDrafts()
const newKey = ref('')
const errors = ref(new Map<string, boolean>())
const keys = computed(() => [...new Set([...props.keys, ...Object.keys(props.modelValue), ...(props.dynamic ? owned.blockingReasons.value.filter(item => item.owner.nodeKey === context?.nodeKey.value && item.owner.fieldPath[0] === props.section).map(item => item.owner.fieldPath[1]).filter((key): key is string => key !== undefined) : [])])])
function schema(key: string): Record<string, unknown> {
  const properties = descriptor.value?.config_schema.properties as Record<string, Record<string, unknown>> | undefined
  return props.section === 'config' ? properties?.[key] ?? {} : {}
}
function fieldType(key: string): FieldTypeDTO | undefined {
  if (isStringField(props.nodeType, props.section, key)) return 'str'
  const type = schema(key).type
  return ({ string: 'str', integer: 'int', number: 'float', boolean: 'bool', array: 'list', object: 'object' } as Record<string, FieldTypeDTO>)[String(type)]
}
function enums(key: string): (string | number | boolean)[] | undefined { return schema(key).enum as (string | number | boolean)[] | undefined }
function validity(key: string, invalid: boolean): void { errors.value.set(key, invalid); emit('draft-validity', [...errors.value.values()].some(Boolean)) }
function update(key: string, value: unknown): void {
  if (props.readonly) return
  emit('draft-change')
  emit('update:modelValue', { ...props.modelValue, [key]: value })
}
function remove(key: string): void {
  if (props.readonly) return
  const value = { ...props.modelValue }; delete value[key]
  validity(key, false)
  emit('draft-change'); emit('update:modelValue', value)
}
function add(): void {
  if (props.readonly || !newKey.value || Object.hasOwn(props.modelValue, newKey.value)) return
  update(newKey.value, null); newKey.value = ''
}
</script>
<template>
  <fieldset :disabled="readonly" class="node-value-fields-v2">
    <legend>{{ title ?? section }}</legend>
    <BoundValueField v-for="key in keys" :key="key" :model-value="Object.hasOwn(modelValue, key) ? modelValue[key] : undefined" :title="labels?.[key] ?? key" :test-id="`${section}-${key}`"
      :field-path="[section, key]" :type="fieldType(key)" :enum-values="enums(key)"
      :accepted-types="section === 'inputs' ? descriptor?.input_slots[key]?.accepted_types : undefined"
      :supports-ref="section === 'inputs' && (descriptor?.input_slots[key]?.supports_ref ?? dynamic)"
      :supports-template="section === 'inputs' && (descriptor?.input_slots[key]?.supports_template ?? dynamic)"
      :readonly="readonly" :definition="definition" :catalog="catalog"
      @update:model-value="update(key, $event)" @clear="remove(key)" @draft-validity="validity(key, $event)" @draft-change="emit('draft-change')" />
    <div v-if="dynamic && !readonly">
      <input v-model="newKey" :data-testid="`${section}-new-key`" aria-label="输入参数名" />
      <button :data-testid="`${section}-add`" type="button" class="app-btn app-btn--secondary" @click="add">添加输入</button>
    </div>
  </fieldset>
</template>
<style scoped>
.node-value-fields-v2 { min-width: 0; border: 1px solid var(--color-border-default); margin: 8px 0; }
.node-value-fields-v2 label { display: flex; flex-direction: column; font-size: 12px; }
.node-value-fields-v2 textarea { min-height: 48px; font-family: monospace; }
.node-value-fields-v2 p { color: var(--color-danger-600); }
</style>

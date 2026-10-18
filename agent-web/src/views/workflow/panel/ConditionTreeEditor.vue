<script setup lang="ts">
import { computed, inject, ref } from 'vue'
import type { ConditionOpDTO, ConditionTreeDTO, VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import type { VariableConsumerDTO } from '@/workflow/variableCandidates'
import { WORKFLOW_FIELD_CONTEXT, type DraftOwner } from '@/workflow/fieldDrafts'
import { useWorkflowFieldDrafts } from '@/composables/useWorkflowFieldDrafts'
import BoundValueField from './BoundValueField.vue'
const props = withDefaults(defineProps<{
  modelValue: ConditionTreeDTO | null; readonly?: boolean; owner?: DraftOwner; fieldPath?: string[];
  consumer?: VariableConsumerDTO | null; definition?: WorkflowDefinitionV2DTO; catalog?: VariableCatalogDTO | null;
}>(), { readonly: false, catalog: null })
const emit = defineEmits<{ 'update:modelValue': [value: ConditionTreeDTO | null]; 'draft-validity': [invalid: boolean]; 'draft-change': [] }>()
const drafts = useWorkflowFieldDrafts()
const context = inject(WORKFLOW_FIELD_CONTEXT, null)
const owner = computed<DraftOwner>(() => props.owner ?? { nodeKey: context?.nodeKey.value ?? '$condition', fieldPath: props.fieldPath ?? ['condition'] })
const errors = ref<Record<string, boolean>>({})
const ops: ConditionOpDTO[] = ['eq', 'ne', 'contains', 'not_contains', 'gt', 'ge', 'lt', 'le', 'is_empty', 'not_empty', 'truthy', 'in', 'not_in']
const op = computed(() => props.modelValue?.op ?? '')
const unary = computed(() => ['is_empty', 'not_empty', 'truthy'].includes(op.value))
function ownerFor(side: string): DraftOwner { return { nodeKey: owner.value.nodeKey, fieldPath: [...owner.value.fieldPath, side] } }
function consumerFor(side: string): VariableConsumerDTO | null { return props.consumer ? { ...props.consumer, field_path: [...props.consumer.field_path, side] } : null }
function validity(side: string, invalid: boolean): void { errors.value[side] = invalid; emit('draft-validity', Object.values(errors.value).some(Boolean)) }
function changeOp(event: Event): void {
  if (props.readonly) return
  const next = (event.target as HTMLSelectElement).value as ConditionOpDTO | ''
  if (!next) { drafts.discardField(owner.value); errors.value = {} }
  else if (['is_empty', 'not_empty', 'truthy'].includes(next)) { drafts.discardField(ownerFor('right')); errors.value.right = false }
  emit('draft-validity', Object.values(errors.value).some(Boolean))
  emit('draft-change')
  emit('update:modelValue', next ? { op: next, left: props.modelValue?.left ?? null, right: ['is_empty', 'not_empty', 'truthy'].includes(next) ? null : props.modelValue?.right ?? null } : null)
}
function value(side: 'left' | 'right', updated: unknown): void {
  if (props.readonly || !props.modelValue) return
  emit('draft-change')
  emit('update:modelValue', { ...props.modelValue, [side]: updated })
}
</script>
<template>
  <fieldset :disabled="readonly">
    <label>条件运算 <select :value="op" data-testid="condition-op" :data-workflow-field-owner="JSON.stringify({ nodeKey: owner.nodeKey, fieldPath: [...owner.fieldPath, 'op'] })" @change="changeOp"><option value="">无条件</option><option v-for="item in ops" :key="item" :value="item">{{ item }}</option></select></label>
    <template v-if="op">
      <BoundValueField :model-value="modelValue?.left" title="left" test-id="condition-left" :owner="ownerFor('left')" :consumer="consumerFor('left')" :definition="definition" :catalog="catalog" :readonly="readonly" @update:model-value="value('left', $event)" @clear="value('left', null)" @draft-validity="validity('left', $event)" @draft-change="emit('draft-change')" />
      <BoundValueField v-if="!unary" :model-value="modelValue?.right" title="right" test-id="condition-right" :owner="ownerFor('right')" :consumer="consumerFor('right')" :definition="definition" :catalog="catalog" :readonly="readonly" @update:model-value="value('right', $event)" @clear="value('right', null)" @draft-validity="validity('right', $event)" @draft-change="emit('draft-change')" />
      <p v-else>一元条件 right = null</p>
    </template>
  </fieldset>
</template>
<style scoped>label { display: flex; flex-direction: column; } fieldset { min-width: 0; border: 1px solid var(--color-border-default); }</style>

<script setup lang="ts">
import { computed, inject, ref, watch } from 'vue'
import type { FieldDefDTO, FieldTypeDTO, VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import type { VariableConsumerDTO } from '@/workflow/variableCandidates'
import { WORKFLOW_FIELD_CONTEXT, draftWithin, parseFiniteJson, valueIdentity, type DraftOwner, type FieldDraft } from '@/workflow/fieldDrafts'
import { useWorkflowFieldDrafts } from '@/composables/useWorkflowFieldDrafts'
import { isRefValue } from '@/workflow/v2ParamTypes'
import PromptTextarea from './PromptTextarea.vue'
import VariablePickerV2 from './VariablePickerV2.vue'
import StructuredValueEditor from './StructuredValueEditor.vue'

const props = withDefaults(defineProps<{
  modelValue: unknown; title: string; type?: FieldTypeDTO; field?: FieldDefDTO; acceptedTypes?: FieldTypeDTO[];
  owner?: DraftOwner; fieldPath?: string[]; consumer?: VariableConsumerDTO | null;
  definition?: WorkflowDefinitionV2DTO; catalog?: VariableCatalogDTO | null; readonly?: boolean; testId?: string;
  enumValues?: (string | number | boolean)[]; supportsRef?: boolean; supportsTemplate?: boolean; secretKeys?: string[]; itemType?: FieldTypeDTO;
}>(), { readonly: false, testId: '', catalog: null, consumer: null, supportsRef: true, supportsTemplate: true })
const emit = defineEmits<{ 'update:modelValue': [value: unknown]; clear: []; 'draft-validity': [invalid: boolean]; 'draft-change': [] }>()
const drafts = useWorkflowFieldDrafts()
const context = inject(WORKFLOW_FIELD_CONTEXT, null)
const owner = computed<DraftOwner>(() => props.owner ?? { nodeKey: context?.nodeKey.value ?? '$standalone', fieldPath: props.fieldPath ?? [props.testId || props.title] })
const draft = computed(() => drafts.read(owner.value))
const definition = computed(() => props.definition ?? context?.definition.value)
function inferred(value: unknown): FieldTypeDTO {
  return typeof value === 'boolean' ? 'bool' : typeof value === 'number' ? Number.isInteger(value) ? 'int' : 'float'
    : typeof value === 'string' ? 'str' : Array.isArray(value) ? 'list' : value !== null && typeof value === 'object' ? 'object' : 'json'
}
const declaredType = computed(() => props.field?.type ?? props.type ?? (props.acceptedTypes?.length === 1 ? props.acceptedTypes[0]! : inferred(props.modelValue)))
const effectiveType = computed(() => fixedKind.value ?? (declaredType.value === 'json' && props.modelValue !== null ? inferred(props.modelValue) : declaredType.value))
const fits = computed(() => props.modelValue === undefined || declaredType.value === 'json' || inferred(props.modelValue) === declaredType.value
  || (declaredType.value === 'float' && inferred(props.modelValue) === 'int'))
type Mode = 'fixed' | 'ref' | 'template' | 'json'
const fixedOverride = ref<FieldTypeDTO | null>(null)
const fixedKind = computed(() => fixedOverride.value ?? draft.value?.kind ?? (draft.value?.mode === 'text' ? 'str' : null))
const modeOverride = ref<Mode | null>(null)
const mode = computed<Mode>(() => modeOverride.value ?? (draft.value?.mode === 'json' || draft.value?.mode === 'ref' || draft.value?.mode === 'template' ? draft.value.mode
  : isRefValue(props.modelValue) ? props.supportsRef ? 'ref' : 'json' : fits.value ? 'fixed' : 'json'))
const accepted = computed(() => props.acceptedTypes ?? (props.field || props.type ? [declaredType.value] : undefined))
const templateSupported = computed(() => props.supportsTemplate && (!accepted.value || accepted.value.includes('str') || (accepted.value.length === 1 && accepted.value[0] === 'json')))
const invalidChildren = computed(() => drafts.blockingReasons.value.filter(item => draftWithin(owner.value, item.owner)))
watch(invalidChildren, value => emit('draft-validity', value.length > 0), { immediate: true })
watch(() => props.modelValue, value => {
  const stored = draft.value
  if (stored && stored.error === null && stored.baseValue !== undefined && stored.baseValue !== valueIdentity(value)) drafts.clear(owner.value)
})
const consumer = computed<VariableConsumerDTO | null>(() => {
  if (props.consumer) return { ...props.consumer, binding_mode: mode.value === 'ref' ? 'ref' : 'template' }
  const index = definition.value?.nodes.findIndex(node => node.key === owner.value.nodeKey) ?? -1
  if (index < 0) return null
  return { node_key: owner.value.nodeKey, field_path: ['nodes', String(index), ...owner.value.fieldPath], phase: 'input', binding_mode: mode.value === 'ref' ? 'ref' : 'template' }
})
function commit(value: unknown, raw?: string, kind?: FieldDraft['mode']): void {
  if (props.readonly) return
  if (raw !== undefined && kind) drafts.write(owner.value, { raw, mode: kind, kind: kind === 'number' ? effectiveType.value : fixedKind.value ?? undefined, error: null, baseValue: valueIdentity(value) })
  else drafts.clear(owner.value)
  emit('draft-change')
  emit('update:modelValue', value)
}
function chooseKind(event: Event): void {
  if (props.readonly || invalidChildren.value.length) return
  const next = (event.target as HTMLSelectElement).value as FieldTypeDTO
  fixedOverride.value = next
  if (props.modelValue === undefined || inferred(props.modelValue) !== next) {
    drafts.write(owner.value, { raw: '', mode: 'fixed', kind: next, error: '请编辑新类型的值后提交；原值保留' })
  }
  emit('draft-change')
}
function setMode(event: Event): void {
  if (props.readonly || invalidChildren.value.length) return
  const next = (event.target as HTMLSelectElement).value as Mode
  modeOverride.value = next
  if ((next === 'template' && typeof props.modelValue !== 'string') || (next === 'ref' && !isRefValue(props.modelValue))) {
    drafts.write(owner.value, { raw: '', mode: next, error: next === 'ref' ? '请选择变量后提交；原值保留' : '请输入文本后提交；原值保留' })
  } else if (next === 'json') {
    drafts.write(owner.value, { raw: JSON.stringify(props.modelValue, null, 2) ?? '', mode: 'json', error: null, baseValue: valueIdentity(props.modelValue) })
  } else if (draft.value?.error === null) drafts.clear(owner.value)
  emit('draft-change')
}
const pendingContainer = computed(() => draft.value?.mode === 'fixed' && !!draft.value.error && (fixedKind.value === 'object' || fixedKind.value === 'list'))
const invalidDescendants = computed(() => invalidChildren.value.some(item => item.owner.fieldPath.length > owner.value.fieldPath.length))
function initializeContainer(): void {
  if (props.readonly || !pendingContainer.value || invalidDescendants.value) return
  commit(fixedKind.value === 'list' ? [] : {})
}
function numberInput(event: Event): void {
  if (props.readonly) return
  const raw = (event.target as HTMLInputElement).value
  const pattern = effectiveType.value === 'int' ? /^[+-]?\d+$/ : /^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i
  const value = Number(raw)
  if (pattern.test(raw.trim()) && Number.isFinite(value)) { commit(value, raw, 'number'); return }
  drafts.write(owner.value, { raw, mode: 'number', kind: effectiveType.value, error: '请输入有效数字；未提交原文已保留' })
  emit('draft-change')
}
function jsonInput(event: Event): void {
  if (props.readonly) return
  const raw = (event.target as HTMLTextAreaElement).value
  try { commit(parseFiniteJson(raw), raw, 'json') }
  catch { drafts.write(owner.value, { raw, mode: 'json', error: '请输入有效 JSON；草稿已保留' }); emit('draft-change') }
}
function discard(): void {
  if (props.readonly) return
  drafts.discardField(owner.value)
  modeOverride.value = null
  fixedOverride.value = null
  emit('draft-change')
}
function clear(): void {
  if (props.readonly) return
  drafts.discardField(owner.value)
  modeOverride.value = null
  fixedOverride.value = null
  emit('draft-change')
  emit('clear')
}
function secretInput(event: Event): void {
  const key = (event.target as HTMLSelectElement).value
  if (props.readonly || invalidChildren.value.length || !props.secretKeys?.includes(key)) return
  modeOverride.value = 'ref'
  commit({ ref: ['secrets', key] })
}
function enumInput(event: Event): void {
  const raw = (event.target as HTMLSelectElement).value
  const selected = props.enumValues?.find(item => String(item) === raw)
  if (selected !== undefined) commit(selected)
}
</script>
<template>
  <div class="bound-value-field" :data-workflow-field-owner="JSON.stringify(owner)">
    <label class="bound-value-field__title">{{ title }} <span v-if="modelValue === undefined">未设置</span>
      <select data-testid="binding-mode" :value="mode" :disabled="readonly || invalidChildren.length > 0" aria-label="绑定方式" @change="setMode">
        <option value="fixed">固定值</option><option v-if="supportsRef" value="ref">引用变量</option>
        <option v-if="templateSupported" value="template">文本插值</option><option value="json">高级 JSON</option>
      </select>
    </label>
    <label v-if="mode === 'fixed' && !type && !field && (!acceptedTypes || acceptedTypes.length !== 1)">固定值类型
      <select :value="fixedKind ?? effectiveType" data-testid="fixed-type" :disabled="readonly || invalidChildren.length > 0" @change="chooseKind"><option v-for="kind in (acceptedTypes?.filter(item => item !== 'json') ?? ['str', 'int', 'float', 'bool', 'object', 'list'])" :key="kind" :value="kind">{{ kind }}</option></select>
    </label>
    <label v-if="secretKeys?.length && declaredType === 'str'">凭据引用（仅保存声明键）
      <select :data-testid="`${testId}-secret`" :disabled="readonly || invalidChildren.length > 0" :value="isRefValue(modelValue) && modelValue.ref[0] === 'secrets' ? modelValue.ref[1] : ''" @change="secretInput"><option value="">选择已声明凭据</option><option v-for="key in secretKeys" :key="key" :value="key">{{ key }}</option></select>
    </label>
    <template v-if="mode === 'json'">
      <p>高级值保留原类型；编辑有效 JSON 后替换。</p>
      <textarea :data-testid="testId" :value="draft?.raw ?? JSON.stringify(modelValue, null, 2) ?? ''" :readonly="readonly" spellcheck="false" @input="jsonInput" />
    </template>
    <template v-else-if="mode === 'ref'">
      <code v-if="isRefValue(modelValue)">{{ modelValue.ref.join('.') }}</code>
      <VariablePickerV2 v-if="definition" :definition="definition" :catalog="catalog" :consumer="consumer" :accepted-types="accepted" :current-path="isRefValue(modelValue) ? modelValue.ref : null" :readonly="readonly" @select="commit" />
      <p v-else>变量目录尚未准备好；原值保留，可使用高级引用编辑。</p>
    </template>
    <select v-else-if="enumValues && mode !== 'template'" :data-testid="testId" :value="modelValue" :disabled="readonly" @change="enumInput">
      <option v-if="modelValue === undefined" value="" disabled>未设置</option>
      <option v-if="modelValue !== undefined && !enumValues.includes(modelValue as string | number | boolean)" :value="String(modelValue)" disabled>原值 {{ modelValue }}（当前不可选）</option>
      <option v-for="value in enumValues" :key="String(value)" :value="String(value)">{{ value }}</option>
    </select>
    <PromptTextarea v-else-if="mode === 'template' || effectiveType === 'str'" :model-value="(mode === 'template' || fixedKind === 'str') && typeof modelValue !== 'string' ? '' : modelValue" :title="title" :test-id="testId" :owner="owner" :definition="definition" :catalog="catalog" :consumer="consumer" :show-picker="mode === 'template' && supportsTemplate" :readonly="readonly" @update:model-value="commit" @draft-change="emit('draft-change')" />
    <input v-else-if="effectiveType === 'int' || effectiveType === 'float'" :data-testid="testId" type="text" inputmode="decimal" :value="draft?.mode === 'number' || draft?.mode === 'fixed' ? draft.raw : modelValue ?? ''" :readonly="readonly" @input="numberInput" />
    <input v-else-if="effectiveType === 'bool'" :data-testid="testId" type="checkbox" :checked="modelValue === true" :disabled="readonly" @change="commit(($event.target as HTMLInputElement).checked)" />
    <StructuredValueEditor v-else-if="effectiveType === 'object' || effectiveType === 'list'" :model-value="fixedKind && inferred(modelValue) !== fixedKind ? undefined : modelValue" :kind="effectiveType" :field="field" :owner="owner" :test-id="testId" :definition="definition" :catalog="catalog" :consumer="consumer" :supports-ref="supportsRef" :supports-template="supportsTemplate" :secret-keys="secretKeys" :item-type="itemType" :readonly="readonly" @update:model-value="commit" @draft-change="emit('draft-change')" />
    <code v-else>{{ modelValue === null ? 'null' : '未设置' }}</code>
    <button v-if="pendingContainer" :data-testid="`initialize-${testId || 'value'}`" class="app-btn app-btn--secondary" type="button" :disabled="readonly || invalidDescendants" @click="initializeContainer">{{ fixedKind === 'list' ? '使用空数组' : '使用空对象' }}（替换当前值）</button>
    <p v-if="draft?.error" role="alert">{{ draft.error }}</p>
    <button v-if="draft?.error" :data-testid="`discard-${testId || 'value'}`" class="app-btn app-btn--secondary" type="button" :disabled="readonly" @click="discard">放弃字段草稿</button>
    <button :data-testid="`clear-${testId || 'value'}`" class="app-btn app-btn--secondary" type="button" :disabled="readonly" @click="clear">清除覆盖</button>
  </div>
</template>
<style scoped>
.bound-value-field { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
.bound-value-field__title { display: flex; align-items: center; gap: 8px; font-size: 12px; }
.bound-value-field textarea { min-height: 56px; font-family: var(--app-font-mono, monospace); }
.bound-value-field p { font-size: 12px; color: var(--color-text-secondary); }
.bound-value-field p[role="alert"] { color: var(--color-danger-600); }
</style>

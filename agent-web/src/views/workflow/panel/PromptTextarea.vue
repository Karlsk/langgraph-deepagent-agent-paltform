<script setup lang="ts">
import { computed, inject, nextTick, ref, watch } from 'vue'
import { useWorkflowFieldDrafts } from '@/composables/useWorkflowFieldDrafts'
import { WORKFLOW_FIELD_CONTEXT, parseFiniteJson, valueIdentity, type DraftOwner } from '@/workflow/fieldDrafts'
import type { VariableConsumerDTO } from '@/workflow/variableCandidates'
import type { VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { isRefValue } from '@/workflow/v2ParamTypes'
import { refLabelOf } from '@/workflow/labels'
import VariablePickerV2 from './VariablePickerV2.vue'

const props = withDefaults(defineProps<{
  modelValue: unknown
  title: string
  testId?: string
  readonly?: boolean
  showPicker?: boolean
  definition?: WorkflowDefinitionV2DTO
  catalog?: VariableCatalogDTO | null
  owner?: DraftOwner
  fieldPath?: string[]
  consumer?: VariableConsumerDTO | null
}>(), { testId: '', readonly: false, showPicker: true, catalog: null })
const emit = defineEmits<{ 'update:modelValue': [value: unknown]; 'draft-change': []; 'draft-validity': [invalid: boolean] }>()

const drafts = useWorkflowFieldDrafts()
const context = inject(WORKFLOW_FIELD_CONTEXT, null)
const owner = computed<DraftOwner>(() => props.owner ?? { nodeKey: context?.nodeKey.value ?? '$standalone', fieldPath: props.fieldPath ?? [props.testId || props.title] })
const stored = computed(() => drafts.read(owner.value))
const jsonDraft = computed(() => stored.value?.mode === 'json' ? stored.value.raw : null)
const jsonInvalid = computed(() => stored.value?.mode === 'json' && stored.value.error !== null)
const pickerMode = ref<'ref' | 'template'>('template')
const currentConsumer = computed<VariableConsumerDTO | null>(() => {
  if (props.consumer) return props.consumer
  const definition = props.definition ?? context?.definition.value
  const index = definition?.nodes.findIndex(node => node.key === owner.value.nodeKey) ?? -1
  return index < 0 ? null : { node_key: owner.value.nodeKey, field_path: ['nodes', String(index), ...owner.value.fieldPath], phase: 'input', binding_mode: pickerMode.value }
})
const insertionError = ref('')
const composing = ref(false)
const textarea = ref<HTMLTextAreaElement | null>(null)
const selection = ref<{ start: number; end: number } | null>(null)
watch(() => props.modelValue, value => {
  if (composing.value || stored.value?.error) return
  if (stored.value?.baseValue !== valueIdentity(value)) drafts.clear(owner.value)
})
watch(jsonInvalid, value => emit('draft-validity', value), { immediate: true })
const mode = computed<'text' | 'ref' | 'json'>(() => {
  if (composing.value || stored.value?.mode === 'text') return 'text'
  const value = props.modelValue
  if (value === undefined || typeof value === 'string') return 'text'
  if (isRefValue(value)) return 'ref'
  return 'json'
})
const text = computed(() => stored.value?.mode === 'text' ? stored.value.raw : typeof props.modelValue === 'string' ? props.modelValue : '')
const refLabel = computed(() => (isRefValue(props.modelValue) ? `{{ ${refLabelOf(props.definition, props.modelValue.ref as string[])} }}` : ''))
function rememberSelection(event: Event): void {
  const input = event.target as HTMLTextAreaElement
  selection.value = { start: input.selectionStart, end: input.selectionEnd }
}
function commit(value: unknown): void {
  if (props.readonly) return
  drafts.clear(owner.value)
  emit('draft-change')
  emit('update:modelValue', value)
}
function onTextInput(event: Event): void {
  if (props.readonly) return
  const raw = (event.target as HTMLTextAreaElement).value
  drafts.write(owner.value, { raw, mode: 'text', kind: stored.value?.kind, error: composing.value ? '输入法组合输入尚未提交' : null, baseValue: valueIdentity(raw) })
  emit('draft-change')
  if (!composing.value && !(event as InputEvent).isComposing) emit('update:modelValue', raw)
}
function compositionStart(): void { if (!props.readonly) composing.value = true }
function compositionEnd(event: Event): void {
  if (props.readonly) return
  composing.value = false
  onTextInput(event)
}
function onJsonInput(event: Event): void {
  if (props.readonly) return
  const raw = (event.target as HTMLTextAreaElement).value
  emit('draft-change')
  try {
    const value = parseFiniteJson(raw)
    drafts.write(owner.value, { raw, mode: 'json', error: null, baseValue: valueIdentity(value) })
    emit('update:modelValue', value)
  } catch { drafts.write(owner.value, { raw, mode: 'json', error: '请输入有效 JSON；草稿已保留' }) }
}
async function onSelect(value: { ref: string[] } | string): Promise<void> {
  if (props.readonly || composing.value) return
  insertionError.value = ''
  if (typeof value === 'string') {
    const previous = text.value
    const start = Math.min(selection.value?.start ?? previous.length, previous.length)
    const end = Math.min(selection.value?.end ?? previous.length, previous.length)
    if (previous.slice(0, start).endsWith('$')) {
      insertionError.value = '插入位置前为 $，模板会变成转义文本。请调整光标位置，或用 ref 替换整个值。'
      return
    }
    commit(previous.slice(0, start) + value + previous.slice(end))
    await nextTick()
    const caret = start + value.length
    textarea.value?.focus()
    textarea.value?.setSelectionRange(caret, caret)
    selection.value = { start: caret, end: caret }
    return
  }
  commit(value)
}
</script>
<template>
  <div class="prompt-textarea" :data-workflow-field-owner="JSON.stringify(owner)" :data-testid="testId ? `${testId}-card` : undefined">
    <div class="prompt-textarea__head">
      <span class="prompt-textarea__title"><slot name="title">{{ title }}</slot></span>
      <span v-if="mode === 'text'" class="prompt-textarea__count" :data-testid="testId ? `${testId}-count` : undefined">{{ text.length }}</span>
    </div>
    <textarea
      v-if="mode === 'text'"
      ref="textarea"
      :data-testid="testId || undefined"
      :value="text"
      :readonly="readonly"
      spellcheck="false"
      @input="onTextInput"
      @select="rememberSelection" @keyup="rememberSelection" @mouseup="rememberSelection" @blur="rememberSelection"
      @compositionstart="compositionStart" @compositionend="compositionEnd"
    />
    <div v-else-if="mode === 'ref'" class="prompt-textarea__ref">
      <code :data-testid="testId ? `${testId}-ref-chip` : undefined">{{ refLabel }}</code>
      <button type="button" class="app-btn app-btn--secondary" :disabled="readonly" @click="commit('')">改为文本编辑</button>
    </div>
    <template v-else>
      <textarea
        :data-testid="testId || undefined"
        :value="jsonDraft ?? JSON.stringify(modelValue, null, 2)"
        :readonly="readonly"
        spellcheck="false"
        @input="onJsonInput"
      />
      <p v-if="jsonInvalid" role="alert">请输入有效 JSON；草稿已保留。</p>
    </template>
    <label v-if="showPicker && currentConsumer && !consumer">插入方式 <select v-model="pickerMode" :disabled="readonly || composing" aria-label="变量插入方式"><option value="template">文本插值</option><option value="ref">整值引用</option></select></label>
    <VariablePickerV2 v-if="showPicker && definition" :definition="definition" :catalog="catalog" :consumer="currentConsumer" :readonly="readonly || composing" @select="onSelect" />
    <p v-if="insertionError" data-testid="prompt-insert-error" role="alert">{{ insertionError }}</p>
  </div>
</template>
<style scoped>
.prompt-textarea { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
.prompt-textarea__head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.prompt-textarea__title { font-size: 12px; font-weight: 600; color: var(--color-text-secondary); }
.prompt-textarea__count { font-size: 12px; color: var(--color-text-tertiary); }
.prompt-textarea textarea { min-height: 72px; resize: vertical; padding: 8px; border: 1px solid var(--color-border-default); border-radius: var(--radius-md); background: var(--color-bg-surface); font-family: var(--app-font-mono, monospace); font-size: 12px; line-height: 1.6; }
.prompt-textarea__ref { display: flex; align-items: center; gap: 8px; padding: 6px 8px; border: 1px dashed var(--color-border-default); border-radius: var(--radius-md); }
.prompt-textarea__ref code { font-size: 12px; color: var(--color-primary-500); }
.prompt-textarea p[role="alert"] { color: var(--color-danger-600); font-size: 12px; }
</style>

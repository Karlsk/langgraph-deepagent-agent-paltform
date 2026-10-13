<script setup lang="ts">
import { computed, ref, watch } from 'vue'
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
}>(), { testId: '', readonly: false, showPicker: true, catalog: null })
const emit = defineEmits<{ 'update:modelValue': [value: unknown]; 'draft-change': []; 'draft-validity': [invalid: boolean] }>()

const jsonDraft = ref<string | null>(null)
const jsonInvalid = ref(false)
const insertionError = ref('')
const draft = ref<string | null>(null)
watch(() => props.modelValue, () => { draft.value = null })
watch(jsonInvalid, (value) => { emit('draft-validity', value) })

const mode = computed<'text' | 'ref' | 'json'>(() => {
  const value = props.modelValue
  if (value === undefined || typeof value === 'string') return 'text'
  if (isRefValue(value)) return 'ref'
  return 'json'
})
const text = computed(() => draft.value ?? (typeof props.modelValue === 'string' ? props.modelValue : ''))
const refLabel = computed(() => (isRefValue(props.modelValue) ? `{{ ${refLabelOf(props.definition, props.modelValue.ref as string[])} }}` : ''))
function commit(value: unknown): void {
  if (props.readonly) return
  draft.value = null
  jsonDraft.value = null
  jsonInvalid.value = false
  emit('draft-change')
  emit('update:modelValue', value)
}
function onTextInput(event: Event): void {
  if (props.readonly) return
  const raw = (event.target as HTMLTextAreaElement).value
  draft.value = raw
  emit('draft-change')
  emit('update:modelValue', raw)
}
function onJsonInput(event: Event): void {
  if (props.readonly) return
  const raw = (event.target as HTMLTextAreaElement).value
  jsonDraft.value = raw
  emit('draft-change')
  try {
    commit(JSON.parse(raw))
    jsonDraft.value = null
  } catch {
    jsonInvalid.value = true
  }
}
function onSelect(value: { ref: string[] } | string): void {
  insertionError.value = ''
  if (typeof value === 'string') {
    const previous = text.value
    // A trailing dollar turns the appended ${...} into the $${...} escape.
    if (previous.endsWith('$')) {
      insertionError.value = '当前值以 $ 结尾，追加模板会变成转义文本。请调整内容，或用 ref 替换整个值。'
      return
    }
    commit(previous + value)
    return
  }
  commit(value)
}
</script>
<template>
  <div class="prompt-textarea" :data-testid="testId ? `${testId}-card` : undefined">
    <div class="prompt-textarea__head">
      <span class="prompt-textarea__title"><slot name="title">{{ title }}</slot></span>
      <span v-if="mode === 'text'" class="prompt-textarea__count" :data-testid="testId ? `${testId}-count` : undefined">{{ text.length }}</span>
    </div>
    <textarea
      v-if="mode === 'text'"
      :data-testid="testId || undefined"
      :value="text"
      :readonly="readonly"
      spellcheck="false"
      @input="onTextInput"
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
    <VariablePickerV2 v-if="showPicker && definition" :definition="definition" :catalog="catalog" :readonly="readonly" @select="onSelect" />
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

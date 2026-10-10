<script setup lang="ts">
import { computed, ref } from 'vue'
import type { VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { isStringField } from '@/workflow/v2ParamTypes'
import PromptTextarea from './PromptTextarea.vue'
import VariablePickerV2 from './VariablePickerV2.vue'
const props = withDefaults(defineProps<{
  modelValue: Record<string, unknown>; keys: string[]; section: 'inputs' | 'config';
  nodeType?: string;
  defaults?: Record<string, unknown>; readonly?: boolean; dynamic?: boolean;
  definition?: WorkflowDefinitionV2DTO; catalog?: VariableCatalogDTO | null;
}>(), { nodeType: '', readonly: false, dynamic: false, defaults: () => ({}), catalog: null })
const emit = defineEmits<{ 'update:modelValue': [value: Record<string, unknown>]; 'draft-validity': [invalid: boolean]; 'draft-change': [] }>()
const drafts = ref<Record<string, string>>({})
const invalid = ref<Record<string, boolean>>({})
const childInvalid = ref<Record<string, boolean>>({})
const newKey = ref('')
const target = ref('')
const insertionError = ref('')
const keys = computed(() => [...new Set([...props.keys, ...Object.keys(props.modelValue)])])
function stringMode(key: string): boolean { return isStringField(props.nodeType, props.section, key) }
function text(key: string): string { return drafts.value[key] ?? JSON.stringify(props.modelValue[key] === undefined ? props.defaults[key] : props.modelValue[key], null, 2) ?? '' }
function notify(): void {
  emit('draft-validity', Object.values(invalid.value).some(Boolean) || Object.values(childInvalid.value).some(Boolean))
}
function childValidity(key: string, value: boolean): void {
  childInvalid.value[key] = value
  notify()
}
function update(key: string, value: unknown): void {
  if (props.readonly) return
  delete drafts.value[key]
  delete invalid.value[key]
  emit('draft-change')
  emit('update:modelValue', { ...props.modelValue, [key]: value })
  notify()
}
function input(key: string, event: Event): void {
  if (props.readonly) return
  const raw = (event.target as HTMLTextAreaElement).value
  emit('draft-change')
  drafts.value[key] = raw
  try { update(key, JSON.parse(raw)) } catch { invalid.value[key] = true; notify() }
}
function remove(key: string): void {
  if (props.readonly) return
  const value = { ...props.modelValue }
  delete value[key]
  delete drafts.value[key]
  delete invalid.value[key]
  emit('draft-change')
  emit('update:modelValue', value)
  notify()
}
function add(): void {
  if (!newKey.value || Object.hasOwn(props.modelValue, newKey.value)) return
  update(newKey.value, null)
  newKey.value = ''
}
function insert(value: { ref: string[] } | string): void {
  if (!target.value) return
  const previous = props.modelValue[target.value]
  insertionError.value = ''
  // V-01: a trailing dollar turns the appended ${...} into the $${...}
  // escape. No literal-dollar escape exists in the frozen template grammar.
  if (typeof value === 'string' && typeof previous === 'string' && previous.endsWith('$')) {
    insertionError.value = '当前值以 $ 结尾，追加模板会变成转义文本。请调整内容，或用 ref 替换整个值。'
    return
  }
  update(target.value, typeof value === 'string' && typeof previous === 'string' ? previous + value : value)
}
</script>
<template>
  <fieldset :disabled="readonly" class="node-value-fields-v2">
    <legend>{{ section }} · 字符串字段直接输入文本；其余为 JSON 值</legend>
    <div v-for="key in keys" :key="key">
      <PromptTextarea
        v-if="stringMode(key)"
        :model-value="modelValue[key] === undefined ? defaults[key] : modelValue[key]"
        :title="key"
        :test-id="`${section}-${key}`"
        :readonly="readonly"
        :show-picker="false"
        @update:model-value="update(key, $event)"
        @draft-change="emit('draft-change')"
        @draft-validity="childValidity(key, $event)"
      >
        <template #title>{{ key }} <span v-if="!Object.hasOwn(modelValue, key)">未设置</span></template>
      </PromptTextarea>
      <label v-else>{{ key }} <span v-if="!Object.hasOwn(modelValue, key)">未设置</span>
        <textarea :data-testid="`${section}-${key}`" :value="text(key)" :readonly="readonly" spellcheck="false" @focus="target = key" @input="input(key, $event)" />
      </label>
      <p v-if="invalid[key]" role="alert">请输入有效 JSON；草稿已保留。</p>
      <button v-if="!readonly" type="button" class="app-btn app-btn--secondary" @click="remove(key)">清除 {{ key }}</button>
    </div>
    <div v-if="dynamic && !readonly">
      <input v-model="newKey" :data-testid="`${section}-new-key`" aria-label="输入参数名" />
      <button :data-testid="`${section}-add`" type="button" class="app-btn app-btn--secondary" @click="add">添加输入</button>
    </div>
    <template v-if="section === 'inputs' && definition">
      <label>插入到 <select v-model="target" data-testid="variable-target"><option value="">选择输入字段</option><option v-for="key in keys" :key="key" :value="key">{{ key }}</option></select></label>
      <p v-if="insertionError" data-testid="template-insert-error" role="alert">{{ insertionError }}</p>
      <VariablePickerV2 :definition="definition" :catalog="catalog" :readonly="readonly || !target" @select="insert" />
    </template>
  </fieldset>
</template>
<style scoped>
.node-value-fields-v2 { min-width: 0; border: 1px solid var(--color-border-default); margin: 8px 0; }
.node-value-fields-v2 label { display: flex; flex-direction: column; font-size: 12px; }
.node-value-fields-v2 textarea { min-height: 48px; font-family: monospace; }
.node-value-fields-v2 p { color: var(--color-danger-600); }
</style>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { FieldDefDTO, FieldTypeDTO } from '@/workflow/v2Model'
import { cloneV2Value } from '@/workflow/v2Model'
import { parseFiniteJson } from '@/workflow/fieldDrafts'
import { useNodeDescriptorContext } from '@/composables/useNodeDescriptors'
import FieldDefEditor from './FieldDefEditor.vue'
const props = withDefaults(defineProps<{ outputs: FieldDefDTO[]; mockResponses?: unknown; readonly?: boolean }>(), { readonly: false })
const emit = defineEmits<{ 'update:outputs': [value: FieldDefDTO[]]; 'draft-validity': [invalid: boolean]; 'draft-change': [] }>()
const descriptors = useNodeDescriptorContext()
const defaults = computed(() => descriptors.value?.node_types.find(item => item.type === 'http')?.default_outputs ?? [])
const fields = computed(() => props.outputs.length ? props.outputs : defaults.value)
const response = computed(() => fields.value.find(field => field.key === 'response'))
const responseIndex = computed(() => fields.value.findIndex(field => field.key === 'response'))
const schemaInvalid = ref(false)
const suggestion = ref<FieldDefDTO[] | null>(null)
const inferenceError = ref('')
const samples = computed(() => props.mockResponses && typeof props.mockResponses === 'object' && !Array.isArray(props.mockResponses) ? Object.entries(props.mockResponses).filter((entry): entry is [string, string] => typeof entry[1] === 'string') : [])
const sampleKey = ref('')
watch(() => props.mockResponses, () => { suggestion.value = null; inferenceError.value = ''; sampleKey.value = '' })
const conflict = computed(() => fields.value.length !== 3 || fields.value.find(field => field.key === 'status_code')?.type !== 'int' || fields.value.find(field => field.key === 'url')?.type !== 'str' || !['json', 'object'].includes(response.value?.type ?? '') || new Set(fields.value.map(field => field.key)).size !== 3)
function update(patch: Partial<FieldDefDTO>): void {
  if (props.readonly || !response.value) return
  suggestion.value = null
  emit('draft-change')
  emit('update:outputs', cloneV2Value(fields.value).map(field => field.key === 'response' ? { ...field, ...patch } : field))
}
function mode(event: Event): void {
  if (schemaInvalid.value) return
  const type = (event.target as HTMLSelectElement).value as 'json' | 'object'
  update({ type, fields: type === 'object' ? response.value?.fields ?? [] : null })
}
function inferField(key: string, value: unknown, depth: number): FieldDefDTO {
  const object = value !== null && typeof value === 'object' && !Array.isArray(value)
  const type: FieldTypeDTO = object ? depth < 3 ? 'object' : 'json' : Array.isArray(value) ? 'list' : typeof value === 'boolean' ? 'bool' : typeof value === 'number' ? Number.isInteger(value) ? 'int' : 'float' : typeof value === 'string' ? 'str' : 'json'
  return { key, type, required: true, description: '', ...(type === 'object' ? { fields: Object.entries(value as Record<string, unknown>).map(([child, item]) => inferField(child, item, depth + 1)) } : {}) }
}
function infer(): void {
  if (props.readonly) return
  inferenceError.value = ''; suggestion.value = null
  try {
    const raw = samples.value.find(([key]) => key === sampleKey.value)?.[1] ?? samples.value[0]?.[1]
    const value = parseFiniteJson(raw ?? '')
    if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('object_sample_required')
    suggestion.value = Object.entries(value).map(([key, item]) => inferField(key, item, 2))
  } catch { inferenceError.value = '请选择可解析为对象的模拟响应；可手动声明 response 字段。' }
}
function accept(): void { if (!schemaInvalid.value && suggestion.value) update({ type: 'object', fields: suggestion.value }) }
function validity(invalid: boolean): void { schemaInvalid.value = invalid; emit('draft-validity', invalid) }
</script>
<template>
  <section class="http-response-fields">
    <h3>响应契约</h3><p>status_code · int、url · str 固定；只编辑 response。json 保留整个响应；object 严格检查字段，额外字段会失败，不裁剪原响应。</p>
    <p v-if="conflict" data-testid="http-output-conflict" role="alert">显式输出声明与 HTTP 三字段契约冲突，原声明已保留；请在高级节点 JSON 中修复固定字段，预检会给出路径。</p>
    <label>response 类型 <select data-testid="http-response-type" :value="response?.type" :disabled="readonly || schemaInvalid || !response" @change="mode"><option value="json">JSON 黑盒</option><option value="object">对象字段声明</option><option v-if="response && !['json', 'object'].includes(response.type)" :value="response.type" disabled>原类型 {{ response.type }}</option></select></label>
    <FieldDefEditor v-if="response?.type === 'object'" :model-value="response.fields ?? []" path="http-response-" :depth="2" :field-path="['outputs', String(responseIndex), 'fields']" :readonly="readonly" @update:model-value="update({ fields: $event })" @draft-validity="validity" />
    <details><summary>从模拟响应生成待确认建议</summary>
      <select v-model="sampleKey" :disabled="readonly" aria-label="模拟响应样本"><option value="">第一条模拟响应</option><option v-for="[key] in samples" :key="key" :value="key">{{ key }}</option></select>
      <button data-testid="http-infer-response" class="app-btn app-btn--secondary" type="button" :disabled="readonly || schemaInvalid" @click="infer">生成字段建议</button>
      <pre v-if="suggestion" data-testid="http-response-suggestion">{{ JSON.stringify(suggestion, null, 2) }}</pre>
      <button v-if="suggestion" data-testid="http-accept-response" class="app-btn app-btn--primary" type="button" :disabled="readonly || schemaInvalid" @click="accept">采用字段建议</button>
      <p v-if="inferenceError" role="alert">{{ inferenceError }}</p>
    </details>
  </section>
</template>
<style scoped>.http-response-fields { display: flex; flex-direction: column; gap: 6px; } p { font-size: 12px; color: var(--color-text-secondary); } h3 { font-size: 13px; } p[role="alert"] { color: var(--color-danger-600); }</style>

<script setup lang="ts">
import { computed, ref } from 'vue'
import type { FieldDefDTO, VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { useNodeDescriptorContext } from '@/composables/useNodeDescriptors'
import BoundValueField from './BoundValueField.vue'
import NodeValueFieldsV2 from './NodeValueFieldsV2.vue'
import HttpResponseFields from './HttpResponseFields.vue'
const props = withDefaults(defineProps<{ config: Record<string, unknown>; inputs?: Record<string, unknown>; outputs?: FieldDefDTO[]; readonly?: boolean; definition?: WorkflowDefinitionV2DTO; catalog?: VariableCatalogDTO | null }>(), { inputs: () => ({}), outputs: () => [], readonly: false, catalog: null })
const emit = defineEmits<{ 'update:config': [value: Record<string, unknown>]; 'update:inputs': [value: Record<string, unknown>]; 'update:outputs': [value: FieldDefDTO[]]; 'draft-validity': [invalid: boolean]; 'draft-change': [] }>()
const descriptors = useNodeDescriptorContext()
const descriptor = computed(() => descriptors.value?.node_types.find(item => item.type === 'http'))
const secretKeys = computed(() => Object.keys(props.definition?.secrets ?? {}))
const errors = ref<Record<string, boolean>>({})
const requestKeys = ['url', 'method', 'headers', 'params', 'query', 'body']
const unknownInputs = computed(() => Object.fromEntries(Object.entries(props.inputs).filter(([key]) => !requestKeys.includes(key))))
const transportLabels = { timeout: '超时（秒）', max_retries: '重试次数', retry_base_delay: '重试基础间隔（秒）', retry_on_status: '重试状态码', verify_ssl: '验证 TLS 证书', mock_enabled: '启用模拟响应', mock_responses: '模拟响应表' }
function validity(key: string, invalid: boolean): void { errors.value[key] = invalid; emit('draft-validity', Object.values(errors.value).some(Boolean)) }
function input(key: string, value: unknown): void { if (!props.readonly) { emit('draft-change'); emit('update:inputs', { ...props.inputs, [key]: value }) } }
function clear(key: string): void {
  if (props.readonly) return
  const inputs = { ...props.inputs }; delete inputs[key]
  emit('draft-change'); emit('update:inputs', inputs)
}
function unknown(value: Record<string, unknown>): void { emit('update:inputs', { ...Object.fromEntries(Object.entries(props.inputs).filter(([key]) => requestKeys.includes(key))), ...value }) }
</script>
<template>
  <div class="http-node-form">
    <h3>HTTP 请求</h3>
    <BoundValueField :model-value="inputs.method" type="str" title="请求方法" test-id="inputs-method" :field-path="['inputs', 'method']" :enum-values="['GET', 'POST', 'PUT', 'DELETE']" :definition="definition" :catalog="catalog" :readonly="readonly" @update:model-value="input('method', $event)" @clear="clear('method')" @draft-validity="validity('method', $event)" @draft-change="emit('draft-change')" />
    <BoundValueField :model-value="inputs.url" type="str" title="请求地址" test-id="inputs-url" :field-path="['inputs', 'url']" :definition="definition" :catalog="catalog" :readonly="readonly" @update:model-value="input('url', $event)" @clear="clear('url')" @draft-validity="validity('url', $event)" @draft-change="emit('draft-change')" />
    <BoundValueField :model-value="inputs.headers" :accepted-types="descriptor?.input_slots.headers?.accepted_types" type="object" item-type="str" title="请求 Header" test-id="inputs-headers" :field-path="['inputs', 'headers']" :secret-keys="secretKeys" :definition="definition" :catalog="catalog" :readonly="readonly" @update:model-value="input('headers', $event)" @clear="clear('headers')" @draft-validity="validity('headers', $event)" @draft-change="emit('draft-change')" />
    <p data-testid="http-query-priority">查询参数：运行时 params 非 null 时优先使用 params；否则使用 query。两者均保留，编辑不会合并或删除另一组。</p>
    <BoundValueField v-for="key in ['params', 'query']" :key="key" :model-value="inputs[key]" :accepted-types="descriptor?.input_slots[key]?.accepted_types" type="object" :title="key === 'params' ? '查询参数 params（优先）' : '查询参数 query（后备）'" :test-id="`inputs-${key}`" :field-path="['inputs', key]" :definition="definition" :catalog="catalog" :readonly="readonly" @update:model-value="input(key, $event)" @clear="clear(key)" @draft-validity="validity(key, $event)" @draft-change="emit('draft-change')" />
    <BoundValueField :model-value="inputs.body" title="JSON 请求正文" test-id="inputs-body" :accepted-types="descriptor?.input_slots.body?.accepted_types" :field-path="['inputs', 'body']" :definition="definition" :catalog="catalog" :readonly="readonly" @update:model-value="input('body', $event)" @clear="clear('body')" @draft-validity="validity('body', $event)" @draft-change="emit('draft-change')" />
    <p>对象和数组条目按真实值提交；非字符串 Header 的高级值保留原文，由预检和执行检查。沿用工作流的私网访问与 TLS 配置。</p>
    <details><summary>传输、重试与模拟响应</summary>
      <NodeValueFieldsV2 :model-value="config" :keys="Object.keys({ ...descriptor?.defaults, ...config })" title="HTTP 传输设置" :labels="transportLabels" section="config" node-type="http" :readonly="readonly" @update:model-value="emit('update:config', $event)" @draft-validity="validity('transport', $event)" @draft-change="emit('draft-change')" />
    </details>
    <details v-if="Object.keys(unknownInputs).length"><summary>其他请求字段（原值保留）</summary><NodeValueFieldsV2 :model-value="unknownInputs" :keys="Object.keys(unknownInputs)" title="其他请求字段" section="inputs" node-type="http" :readonly="readonly" @update:model-value="unknown" @draft-validity="validity('unknown', $event)" @draft-change="emit('draft-change')" /></details>
    <HttpResponseFields :outputs="outputs" :mock-responses="config.mock_responses" :readonly="readonly" @update:outputs="emit('update:outputs', $event)" @draft-validity="validity('response', $event)" @draft-change="emit('draft-change')" />
  </div>
</template>
<style scoped>.http-node-form { display: flex; flex-direction: column; gap: 8px; } p { font-size: 12px; color: var(--color-text-secondary); } h3 { font-size: 13px; }</style>

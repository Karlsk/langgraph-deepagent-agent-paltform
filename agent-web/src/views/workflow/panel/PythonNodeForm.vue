<script setup lang="ts">
import { computed, ref } from 'vue'
import type { FieldDefDTO, VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { useNodeDescriptorContext } from '@/composables/useNodeDescriptors'
import { pythonParameterHints } from '@/workflow/pythonParameterHints'
import BoundValueField from './BoundValueField.vue'
import NodeValueFieldsV2 from './NodeValueFieldsV2.vue'
import FieldDefEditor from './FieldDefEditor.vue'
const props = withDefaults(defineProps<{ config: Record<string, unknown>; inputs?: Record<string, unknown>; outputs?: FieldDefDTO[]; readonly?: boolean; definition?: WorkflowDefinitionV2DTO; catalog?: VariableCatalogDTO | null }>(), { inputs: () => ({}), outputs: () => [], readonly: false, catalog: null })
const emit = defineEmits<{ 'update:config': [value: Record<string, unknown>]; 'update:inputs': [value: Record<string, unknown>]; 'update:outputs': [value: FieldDefDTO[]]; 'draft-validity': [invalid: boolean]; 'draft-change': [] }>()
const descriptors = useNodeDescriptorContext()
const descriptor = computed(() => descriptors.value?.node_types.find(item => item.type === 'python'))
const hints = computed(() => typeof props.config.code === 'string' ? pythonParameterHints(props.config.code) : null)
const accepted = ref<string[]>([])
const parameterKeys = computed(() => [...new Set([...Object.keys(props.inputs), ...accepted.value])])
const settings = computed(() => Object.fromEntries(Object.entries(props.config).filter(([key]) => key !== 'code')))
const errors = ref<Record<string, boolean>>({})
function validity(key: string, invalid: boolean): void { errors.value[key] = invalid; emit('draft-validity', Object.values(errors.value).some(Boolean)) }
function code(value: unknown): void { if (!props.readonly) { emit('draft-change'); emit('update:config', { ...props.config, code: value }) } }
function clearCode(): void { if (!props.readonly) { const config = { ...props.config }; delete config.code; emit('draft-change'); emit('update:config', config) } }
function accept(): void { if (!props.readonly && hints.value !== null) accepted.value = [...hints.value] }
function settingsChanged(value: Record<string, unknown>): void { if (!props.readonly) emit('update:config', { ...(Object.hasOwn(props.config, 'code') ? { code: props.config.code } : {}), ...value }) }
</script>
<template>
  <div class="python-node-form">
    <h3>Python 代码</h3>
    <p>同步 def main(...) 的形参必须与输入参数一致，返回 dict；outputs 必须显式声明。代码仅在执行时运行，参数提示不执行代码；动态返回需手动声明输出字段。</p>
    <BoundValueField :model-value="config.code" type="str" title="代码 · def main(...)" test-id="config-code" :field-path="['config', 'code']" :supports-ref="false" :supports-template="false" :readonly="readonly" @update:model-value="code" @clear="clearCode" @draft-validity="validity('code', $event)" @draft-change="emit('draft-change')" />
    <section><h3>main 参数绑定</h3>
      <template v-if="hints !== null"><p data-testid="python-parameter-hints">参数建议：{{ hints.join(', ') || '无参数' }}。采用后只显示未设置的绑定行，不自动填值；已有输入仍保留。</p><button data-testid="python-accept-parameters" type="button" class="app-btn app-btn--secondary" :disabled="readonly" @click="accept">采用参数提示</button></template>
      <p v-else data-testid="python-parameter-manual">无法可靠识别简单签名，请手动添加参数。默认值、注解、可变参数及复杂定义由服务端 AST 最终校验。</p>
      <NodeValueFieldsV2 :model-value="inputs" :keys="parameterKeys" title="输入参数" section="inputs" node-type="python" dynamic :definition="definition" :catalog="catalog" :readonly="readonly" @update:model-value="emit('update:inputs', $event)" @draft-validity="validity('inputs', $event)" @draft-change="emit('draft-change')" />
    </section>
    <section><h3>输出字段声明</h3><p>返回 dict 的键与类型必须符合声明；不执行代码猜测返回值。对象最多三层，list 不提供元素 schema。</p>
      <FieldDefEditor :model-value="outputs" path="python-output-" :field-path="['outputs']" :readonly="readonly" @update:model-value="emit('update:outputs', $event)" @draft-validity="validity('outputs', $event)" />
    </section>
    <details><summary>沙箱和其他设置</summary>
      <p>沙箱可用 json / datetime / functools 等白名单 import，拒绝 os / socket、文件与网络访问；有超时与内存限制，服务端 422 为最终校验。沿用当前 sandboxed 设置及 API 准入策略。</p>
      <NodeValueFieldsV2 :model-value="settings" :keys="Object.keys({ ...descriptor?.defaults, ...settings }).filter(key => key !== 'code')" title="运行设置" :labels="{ sandboxed: '启用沙箱' }" section="config" node-type="python" :readonly="readonly" @update:model-value="settingsChanged" @draft-validity="validity('settings', $event)" @draft-change="emit('draft-change')" />
    </details>
  </div>
</template>
<style scoped>.python-node-form { display: flex; flex-direction: column; gap: 8px; } p { font-size: 12px; color: var(--color-text-secondary); } h3 { font-size: 13px; }</style>

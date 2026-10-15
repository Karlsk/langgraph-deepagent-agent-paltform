<script setup lang="ts">
import { computed, ref } from 'vue'
import { useNodeDescriptorContext } from '@/composables/useNodeDescriptors'
import type { FieldDefDTO, NodeV2DTO, VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { inferOutputBinding, mergeTaskOutputFields, outputBindingFields, removeOutputBinding, setOutputBinding } from '@/workflow/taskOutputs'
import NodeValueFieldsV2 from './NodeValueFieldsV2.vue'
import FieldDefEditor from './FieldDefEditor.vue'
const props = withDefaults(defineProps<{ node: NodeV2DTO; definition?: WorkflowDefinitionV2DTO; catalog?: VariableCatalogDTO | null; readonly?: boolean }>(), { catalog: null, readonly: false })
const emit = defineEmits<{ 'update:node': [patch: Partial<NodeV2DTO>]; 'update:flowOutputs': [fields: FieldDefDTO[]]; 'draft-validity': [invalid: boolean]; 'draft-change': [] }>()
const descriptors = useNodeDescriptorContext()
const invalid = ref<Record<string, boolean>>({})
function validity(section: string, value: boolean): void { invalid.value[section] = value; emit('draft-validity', Object.values(invalid.value).some(Boolean)) }
const bindings = computed(() => props.definition ? outputBindingFields(props.definition, props.node, descriptors.value) : props.node.outputs)
const flow = computed(() => props.definition ? mergeTaskOutputFields(props.definition, descriptors.value) : [])
function inputs(value: Record<string, unknown>): void {
  if (props.readonly) return
  let node = props.node
  for (const key of Object.keys(node.inputs)) if (!Object.hasOwn(value, key)) node = removeOutputBinding(node, key)
  for (const [key, binding] of Object.entries(value)) {
    const field = node.outputs.find(field => field.key === key) ?? (props.definition ? inferOutputBinding(props.definition, key, binding, descriptors.value) : null)
    node = field ? setOutputBinding(node, field, binding) : { ...node, inputs: { ...node.inputs, [key]: binding } }
  }
  emit('update:node', { inputs: node.inputs, outputs: node.outputs })
}
function metadata(key: string, patch: Partial<FieldDefDTO>): void {
  if (props.readonly) return
  emit('draft-change')
  emit('update:flowOutputs', flow.value.map(field => field.key === key ? { ...field, ...patch } : field))
}
</script>
<template>
  <section data-testid="output-node-form">
    <p>输入参数名就是返回的结果名；来源支持引用、模板、字面量及对象。所有绑定均必须成功解析。</p>
    <NodeValueFieldsV2 :model-value="node.inputs" :keys="Object.keys(node.inputs)" section="inputs" node-type="output" dynamic :definition="definition" :catalog="catalog" :readonly="readonly" @update:model-value="inputs" @draft-validity="validity('bindings', $event)" @draft-change="emit('draft-change')" />
    <h3>返回结果</h3>
    <div v-for="field in bindings" :key="field.key" class="output-node-form__field">
      <code>{{ field.key }} · {{ field.type }}</code>
      <label>每条成功路径必填 <input :data-testid="`result-${field.key}-required`" type="checkbox" :checked="flow.find(item => item.key === field.key)?.required ?? true" :disabled="readonly" @change="metadata(field.key, { required: ($event.target as HTMLInputElement).checked })" /></label>
      <label>结果说明 <input :data-testid="`result-${field.key}-description`" :value="flow.find(item => item.key === field.key)?.description ?? field.description" :disabled="readonly" @change="metadata(field.key, { description: ($event.target as HTMLInputElement).value })" /></label>
    </div>
    <p v-if="bindings.length < Object.keys(node.inputs).length" role="alert">部分来源类型尚不可确定，请在下方显式声明对应字段类型。预检会定位冲突或缺失。</p>
    <details><summary>显式绑定字段契约</summary>
      <FieldDefEditor :model-value="node.outputs" :field-path="['outputs']" :readonly="readonly" @update:model-value="emit('update:node', { outputs: $event })" @draft-validity="validity('declarations', $event)" />
    </details>
  </section>
</template>
<style scoped>
.output-node-form__field { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 8px 0; }
.output-node-form__field label { font-size: 12px; }
</style>

<script setup lang="ts">
import { useWorkflowEditorDrafts } from '@/composables/useWorkflowEditorDrafts'
import { useNodeDescriptorContext } from '@/composables/useNodeDescriptors'
import type { LocatedV2Issue } from '@/workflow/v2Issues'
import { computed, onMounted, provide, ref } from 'vue'
import type { FieldDefDTO, NodeV2DTO, VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { llmGenerationOutputs, sameFieldDeclarations, OUTPUT_MODE_LABELS } from '@/workflow/nodeDescriptors'
import { effectiveOutputs } from '@/workflow/v2Catalog'
import LlmNodeForm from './LlmNodeForm.vue'
import HttpNodeForm from './HttpNodeForm.vue'
import PythonNodeForm from './PythonNodeForm.vue'
import ReactNodeForm from './ReactNodeForm.vue'
import SubWorkflowNodeForm from './SubWorkflowNodeForm.vue'
import LoopNodeForm from './LoopNodeForm.vue'
import OutputNodeForm from './OutputNodeForm.vue'
import { WORKFLOW_FIELD_CONTEXT } from '@/workflow/fieldDrafts'
const descriptors = useNodeDescriptorContext()
const props = withDefaults(defineProps<{ node: NodeV2DTO | null; readonly?: boolean; definition?: WorkflowDefinitionV2DTO; catalog?: VariableCatalogDTO | null; issues?: LocatedV2Issue[]; previewNode?: NodeV2DTO; activeTab?: 'settings' | 'debug'; debugAvailable?: boolean; contractRefreshRevision?: number }>(), { readonly: false, catalog: null, issues: () => [], activeTab: 'settings', debugAvailable: true, contractRefreshRevision: 0 })
provide(WORKFLOW_FIELD_CONTEXT, { nodeKey: computed(() => props.node?.key ?? ''), definition: computed(() => props.definition) })
const emit = defineEmits<{ 'update:node': [patch: Partial<NodeV2DTO>]; 'update:flowOutputs': [fields: FieldDefDTO[]]; 'remove-node': [key: string]; 'draft-validity': [invalid: boolean, owner?: string, managed?: boolean]; 'draft-change': []; debug: []; 'update:activeTab': [tab: 'settings' | 'debug'] }>()
const forms = { llm: LlmNodeForm, http: HttpNodeForm, python: PythonNodeForm, react: ReactNodeForm, subworkflow: SubWorkflowNodeForm, loop: LoopNodeForm }
const form = computed(() => forms[props.node?.type as keyof typeof forms])
const errors = ref<Record<string, boolean>>({})
const registration = useWorkflowEditorDrafts(computed(() => ({ nodeKey: props.node?.key ?? '$panel', fieldPath: ['$panel'] })))
function publishValidity(): void { const invalid = Object.values(errors.value).some(Boolean); registration.setError(invalid ? '节点表单有未提交的无效草稿' : null); emit('draft-validity', invalid, props.node?.key, true) }
function validity(section: string, invalid: boolean): void { errors.value[section] = invalid; publishValidity() }
// Children mount first; publish their aggregate instead of erasing initial errors.
onMounted(publishValidity)
function patch(value: Partial<NodeV2DTO>): void { if (!props.readonly) { emit('draft-change'); emit('update:node', value) } }
function configPatch(config: Record<string, unknown>): void {
  const node = props.node
  if (node?.type !== 'llm') { patch({ config }); return }
  const previous = llmGenerationOutputs(node.config, descriptors.value)
  const next = llmGenerationOutputs(config, descriptors.value)
  const replaceable = node.outputs.length === 0 || (previous !== null && sameFieldDeclarations(node.outputs, previous))
  patch({ config, ...(next && replaceable ? { outputs: next } : {}) })
}
/** 只读输出契约：node.outputs 非空用它，否则回落类型默认（object 展平一层）。 */
const outputSource = computed(() => {
  const descriptor = descriptors.value?.node_types.find(item => item.type === props.node?.type)
  return descriptor ? OUTPUT_MODE_LABELS[descriptor.output_mode] : props.node?.outputs.length ? '字段声明' : '节点配置尚未加载'
})
const outputContract = computed(() => {
  const node = props.node
  if (!node) return []
  const entries: { path: string; type: string }[] = []
  function expand(fields: FieldDefDTO[], prefix = '', depth = 1): void {
    for (const field of fields) {
      const path = prefix + field.key
      entries.push({ path, type: field.type })
      if (field.type === 'object' && depth < 3) expand(field.fields ?? [], path + '.', depth + 1)
    }
  }
  expand(effectiveOutputs(node, descriptors.value))
  return entries
})
function selectTab(tab: 'settings' | 'debug'): void {
  emit('update:activeTab', tab)
  if (tab === 'debug') emit('debug')
}
</script>
<template>
  <div class="node-config-panel">
    <p v-if="!node" class="node-config-panel__empty">请选择一个节点进行配置</p>
    <template v-else>
      <nav class="node-config-panel__tabs" aria-label="节点面板视图">
        <button data-testid="node-panel-tab-settings" type="button" :class="['node-config-panel__tab', { 'is-active': activeTab === 'settings' }]" @click="selectTab('settings')">设置</button>
        <button data-testid="open-node-debug" type="button" :class="['node-config-panel__tab', { 'is-active': activeTab === 'debug' }]" :disabled="!debugAvailable" title="保存工作流后可临时调试" @click="selectTab('debug')">临时调试</button>
      </nav>
      <div v-show="activeTab === 'settings'" class="node-config-panel__settings">
        <div v-if="issues.length" data-testid="node-issues" role="alert"><p v-for="issue in issues" :key="issue.field">{{ issue.code }} · {{ issue.field }}: {{ issue.message }}</p></div>
        <p v-if="node.type === 'subworkflow' && previewNode" data-testid="subworkflow-pin-preview">预检自动钉选预览：{{ previewNode.config.workflow_id }} @ {{ previewNode.config.version }}；尚未保存，PUT 将重新校验。</p>
        <fieldset class="node-config-panel__basic">
          <legend>基础信息</legend>
          <details><summary>高级信息</summary><label>节点 key <input data-testid="node-key" :value="node.key" readonly aria-readonly="true" title="系统生成的稳定标识，不可修改；可选中复制" /></label></details>
          <label>显示名称 <input data-testid="node-name" :value="node.name" :disabled="readonly" @change="patch({ name: ($event.target as HTMLInputElement).value })" /></label>
          <label v-if="node.type === 'llm' || node.type === 'react'">Answer <input data-testid="node-is-answer" type="checkbox" :checked="node.is_answer" :disabled="readonly" @change="patch({ is_answer: ($event.target as HTMLInputElement).checked })" /></label>
        </fieldset>
        <OutputNodeForm v-if="node.type === 'output'" :node="node" :definition="definition" :catalog="catalog" :readonly="readonly" @update:node="patch" @update:flow-outputs="emit('update:flowOutputs', $event)" @draft-validity="validity('ports', $event)" @draft-change="emit('draft-change')" />
        <component :is="form" v-else-if="form" :key="node.key" :node-key="node.key" :config="node.config" :inputs="node.inputs" v-bind="{ ...(['http', 'python'].includes(node.type) ? { outputs: node.outputs } : {}), ...(node.type === 'subworkflow' ? { previewConfig: previewNode?.config, refreshRevision: contractRefreshRevision } : {}) }" :definition="definition" :catalog="catalog" :readonly="readonly" @update:outputs="patch({ outputs: $event })" @update:config="configPatch" @update:inputs="patch({ inputs: $event })" @draft-validity="validity('ports', $event)" @draft-change="emit('draft-change')" />
        <p v-else>此类型使用下方通用 JSON 编辑；是否可运行以服务端校验为准。</p>
        <section class="node-config-panel__outputs">
          <h3 data-testid="node-outputs-title">{{ node.type === 'subworkflow' ? '文档内输出声明' : '输出契约' }}（{{ outputSource }}{{ node.type === 'subworkflow' ? '，保存后同步' : '' }}，只读）</h3>
          <p v-if="node.type === 'subworkflow'" class="node-config-panel__outputs-hint">所选版本的精确输出见子流参数区；本节保留文档现有声明，保存时校验并同步。</p>
          <p v-else class="node-config-panel__outputs-hint">下游可以引用这些输出字段；字段来源由节点能力和当前声明决定。</p>
          <ul v-if="outputContract.length" data-testid="node-outputs-contract" class="node-config-panel__outputs-list">
            <li v-for="entry in outputContract" :key="entry.path" :data-testid="`node-output-${entry.path}`">{{ entry.path }} · {{ entry.type }}</li>
          </ul>
          <p v-else data-testid="node-outputs-empty">尚无输出字段。请按该节点的输出来源完成配置，或等待节点配置加载。</p>
        </section>
        <details v-if="!readonly"><summary>更多操作</summary><button class="app-btn app-btn--danger node-config-panel__delete-btn" type="button" @click="emit('remove-node', node.key)">删除节点</button></details>
      </div>
      <div v-show="activeTab === 'debug'" class="node-config-panel__debug">
        <slot name="debug" />
      </div>
    </template>
  </div>
</template>
<style scoped>
.node-config-panel { display: flex; flex-direction: column; gap: 8px; }
.node-config-panel label { display: flex; flex-direction: column; font-size: 12px; }
.node-config-panel h3 { font-size: 13px; }
.node-config-panel__tabs { display: flex; gap: 4px; border-bottom: 1px solid var(--color-border-default); }
.node-config-panel__tab { padding: 6px 12px; border: 0; background: none; font-size: 13px; color: var(--color-text-secondary); cursor: pointer; border-bottom: 2px solid transparent; }
.node-config-panel__tab.is-active { color: var(--color-primary-500); border-bottom-color: var(--color-primary-500); font-weight: 600; }
.node-config-panel__tab:disabled { opacity: .5; cursor: not-allowed; }
.node-config-panel__settings, .node-config-panel__debug { display: flex; flex-direction: column; gap: 8px; }
.node-config-panel__basic { border: 1px solid var(--color-border-default); border-radius: var(--radius-md); padding: 8px; }
.node-config-panel__basic legend { font-size: 12px; font-weight: 600; color: var(--color-text-secondary); padding: 0 4px; }
.node-config-panel__outputs { border: 1px solid var(--color-border-default); border-radius: var(--radius-md); padding: 8px; }
.node-config-panel__outputs-hint { margin: 0; font-size: 12px; color: var(--color-text-tertiary); }
.node-config-panel__outputs-list { margin: 4px 0 0; padding-left: 16px; font-family: var(--app-font-mono, monospace); font-size: 12px; color: var(--color-text-secondary); }
</style>

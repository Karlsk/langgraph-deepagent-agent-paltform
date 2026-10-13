<script setup lang="ts">
import type { LocatedV2Issue } from '@/workflow/v2Issues'
import { computed, ref } from 'vue'
import type { NodeV2DTO, VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { effectiveOutputs } from '@/workflow/v2Catalog'
import LlmNodeForm from './LlmNodeForm.vue'
import HttpNodeForm from './HttpNodeForm.vue'
import PythonNodeForm from './PythonNodeForm.vue'
import ReactNodeForm from './ReactNodeForm.vue'
import SubWorkflowNodeForm from './SubWorkflowNodeForm.vue'
import LoopNodeForm from './LoopNodeForm.vue'
const props = withDefaults(defineProps<{ node: NodeV2DTO | null; readonly?: boolean; definition?: WorkflowDefinitionV2DTO; catalog?: VariableCatalogDTO | null; keyDraft?: string | null; issues?: LocatedV2Issue[]; previewNode?: NodeV2DTO; activeTab?: 'settings' | 'lastrun'; lastrunAvailable?: boolean }>(), { readonly: false, catalog: null, keyDraft: null, issues: () => [], activeTab: 'settings', lastrunAvailable: true })
const emit = defineEmits<{ 'update:node': [patch: Partial<NodeV2DTO>]; 'remove-node': [key: string]; 'draft-validity': [invalid: boolean]; 'draft-change': []; debug: []; 'update:activeTab': [tab: 'settings' | 'lastrun'] }>()
const forms = { llm: LlmNodeForm, http: HttpNodeForm, python: PythonNodeForm, react: ReactNodeForm, subworkflow: SubWorkflowNodeForm, loop: LoopNodeForm }
const form = computed(() => forms[props.node?.type as keyof typeof forms])
const errors = ref<Record<string, boolean>>({})
function validity(section: string, invalid: boolean): void { errors.value[section] = invalid; emit('draft-validity', Object.values(errors.value).some(Boolean)) }
function patch(value: Partial<NodeV2DTO>): void { if (!props.readonly) { emit('draft-change'); emit('update:node', value) } }
/** 只读输出契约：node.outputs 非空用它，否则回落类型默认（object 展平一层）。 */
const outputContract = computed(() => {
  const node = props.node
  if (!node) return []
  const entries: { path: string; type: string }[] = []
  for (const field of effectiveOutputs(node)) {
    entries.push({ path: field.key, type: field.type })
    if (field.type === 'object') for (const child of field.fields ?? []) entries.push({ path: `${field.key}.${child.key}`, type: child.type })
  }
  return entries
})
function selectTab(tab: 'settings' | 'lastrun'): void {
  emit('update:activeTab', tab)
  if (tab === 'lastrun') emit('debug')
}
</script>
<template>
  <div class="node-config-panel">
    <p v-if="!node" class="node-config-panel__empty">请选择一个节点进行配置</p>
    <template v-else>
      <nav class="node-config-panel__tabs" aria-label="节点面板视图">
        <button data-testid="node-panel-tab-settings" type="button" :class="['node-config-panel__tab', { 'is-active': activeTab === 'settings' }]" @click="selectTab('settings')">设置</button>
        <button data-testid="open-node-debug" type="button" :class="['node-config-panel__tab', { 'is-active': activeTab === 'lastrun' }]" :disabled="!lastrunAvailable" title="保存工作流后可调试与查看运行" @click="selectTab('lastrun')">上次运行</button>
      </nav>
      <div v-show="activeTab === 'settings'" class="node-config-panel__settings">
        <div v-if="issues.length" data-testid="node-issues" role="alert"><p v-for="issue in issues" :key="issue.field">{{ issue.code }} · {{ issue.field }}: {{ issue.message }}</p></div>
        <p v-if="node.type === 'subworkflow' && previewNode" data-testid="subworkflow-pin-preview">预检自动钉选预览：{{ previewNode.config.workflow_id }} @ {{ previewNode.config.version }}；尚未保存，PUT 将重新校验。</p>
        <fieldset class="node-config-panel__basic">
          <legend>基础信息</legend>
          <label>节点 key <input data-testid="node-key" :value="keyDraft ?? node.key" :disabled="readonly || Object.values(errors).some(Boolean)" @change="patch({ key: ($event.target as HTMLInputElement).value })" /></label>
          <p v-if="keyDraft !== null" data-testid="node-key-error" role="alert">节点 key 无效、重复或引用无法原子改写；请修正 key，或恢复原 key。</p>
          <label>显示名称 <input data-testid="node-name" :value="node.name" :disabled="readonly || keyDraft !== null" @change="patch({ name: ($event.target as HTMLInputElement).value })" /></label>
          <label v-if="node.type === 'llm' || node.type === 'react'">Answer <input data-testid="node-is-answer" type="checkbox" :checked="node.is_answer" :disabled="readonly || keyDraft !== null" @change="patch({ is_answer: ($event.target as HTMLInputElement).checked })" /></label>
        </fieldset>
        <component :is="form" v-if="form" :key="node.key" :node-key="node.key" :config="node.config" :inputs="node.inputs" :definition="definition" :catalog="catalog" :readonly="readonly || keyDraft !== null" @update:config="patch({ config: $event })" @update:inputs="patch({ inputs: $event })" @draft-validity="validity('ports', $event)" @draft-change="emit('draft-change')" />
        <p v-else>此类型使用下方通用 JSON 编辑；是否可运行以服务端校验为准。</p>
        <section class="node-config-panel__outputs">
          <h3 data-testid="node-outputs-title">输出契约（{{ node.outputs.length ? '自定义' : '类型默认' }}，只读）</h3>
          <p class="node-config-panel__outputs-hint">契约由节点类型决定，下游用 <code>${'{'}nodes.{key}.outputs.{field}{'}'}</code> 引用；如需自定义可在下方节点 JSON 里改 outputs。</p>
          <ul v-if="outputContract.length" data-testid="node-outputs-contract" class="node-config-panel__outputs-list">
            <li v-for="entry in outputContract" :key="entry.path" :data-testid="`node-output-${entry.path}`">{{ entry.path }} · {{ entry.type }}</li>
          </ul>
          <p v-else data-testid="node-outputs-empty">该类型没有默认输出契约；下游引用将无法解析类型。</p>
        </section>
        <button v-if="!readonly && keyDraft === null" class="app-btn app-btn--danger node-config-panel__delete-btn" type="button" @click="emit('remove-node', node.key)">删除节点</button>
      </div>
      <div v-show="activeTab === 'lastrun'" class="node-config-panel__lastrun">
        <slot name="lastrun" />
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
.node-config-panel__settings, .node-config-panel__lastrun { display: flex; flex-direction: column; gap: 8px; }
.node-config-panel__basic { border: 1px solid var(--color-border-default); border-radius: var(--radius-md); padding: 8px; }
.node-config-panel__basic legend { font-size: 12px; font-weight: 600; color: var(--color-text-secondary); padding: 0 4px; }
.node-config-panel__outputs { border: 1px solid var(--color-border-default); border-radius: var(--radius-md); padding: 8px; }
.node-config-panel__outputs-hint { margin: 0; font-size: 12px; color: var(--color-text-tertiary); }
.node-config-panel__outputs-list { margin: 4px 0 0; padding-left: 16px; font-family: var(--app-font-mono, monospace); font-size: 12px; color: var(--color-text-secondary); }
</style>

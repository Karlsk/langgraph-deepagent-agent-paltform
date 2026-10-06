<script setup lang="ts">
import type { LocatedV2Issue } from '@/workflow/v2Issues'
import { computed, ref } from 'vue'
import type { NodeV2DTO, VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import LlmNodeForm from './LlmNodeForm.vue'
import HttpNodeForm from './HttpNodeForm.vue'
import PythonNodeForm from './PythonNodeForm.vue'
import ReactNodeForm from './ReactNodeForm.vue'
import SubWorkflowNodeForm from './SubWorkflowNodeForm.vue'
import LoopNodeForm from './LoopNodeForm.vue'
import FieldDefEditor from './FieldDefEditor.vue'
const props = withDefaults(defineProps<{ node: NodeV2DTO | null; readonly?: boolean; definition?: WorkflowDefinitionV2DTO; catalog?: VariableCatalogDTO | null; keyDraft?: string | null; issues?: LocatedV2Issue[]; previewNode?: NodeV2DTO }>(), { readonly: false, catalog: null, keyDraft: null, issues: () => [] })
const emit = defineEmits<{ 'update:node': [patch: Partial<NodeV2DTO>]; 'remove-node': [key: string]; 'draft-validity': [invalid: boolean]; 'draft-change': []; debug: [] }>()
const forms = { llm: LlmNodeForm, http: HttpNodeForm, python: PythonNodeForm, react: ReactNodeForm, subworkflow: SubWorkflowNodeForm, loop: LoopNodeForm }
const form = computed(() => forms[props.node?.type as keyof typeof forms])
const errors = ref<Record<string, boolean>>({})
function validity(section: string, invalid: boolean): void { errors.value[section] = invalid; emit('draft-validity', Object.values(errors.value).some(Boolean)) }
function patch(value: Partial<NodeV2DTO>): void { if (!props.readonly) { emit('draft-change'); emit('update:node', value) } }
</script>
<template>
  <div class="node-config-panel">
    <p v-if="!node" class="node-config-panel__empty">请选择一个节点进行配置</p>
    <template v-else>
      <button data-testid="open-node-debug" class="app-btn app-btn--secondary" :disabled="readonly" @click="emit('debug')">临时调试</button>
      <div v-if="issues.length" data-testid="node-issues" role="alert"><p v-for="issue in issues" :key="issue.field">{{ issue.code }} · {{ issue.field }}: {{ issue.message }}</p></div>
      <p v-if="node.type === 'subworkflow' && previewNode" data-testid="subworkflow-pin-preview">预检自动钉选预览：{{ previewNode.config.workflow_id }} @ {{ previewNode.config.version }}；尚未保存，PUT 将重新校验。</p>
      <label>节点 key <input data-testid="node-key" :value="keyDraft ?? node.key" :disabled="readonly || Object.values(errors).some(Boolean)" @change="patch({ key: ($event.target as HTMLInputElement).value })" /></label>
      <p v-if="keyDraft !== null" data-testid="node-key-error" role="alert">节点 key 无效、重复或引用无法原子改写；请修正 key，或恢复原 key。</p>
      <label>显示名称 <input data-testid="node-name" :value="node.name" :disabled="readonly || keyDraft !== null" @change="patch({ name: ($event.target as HTMLInputElement).value })" /></label>
      <label v-if="node.type === 'llm' || node.type === 'react'">Answer <input data-testid="node-is-answer" type="checkbox" :checked="node.is_answer" :disabled="readonly || keyDraft !== null" @change="patch({ is_answer: ($event.target as HTMLInputElement).checked })" /></label>
      <component :is="form" v-if="form" :key="node.key" :node-key="node.key" :config="node.config" :inputs="node.inputs" :definition="definition" :catalog="catalog" :readonly="readonly || keyDraft !== null" @update:config="patch({ config: $event })" @update:inputs="patch({ inputs: $event })" @draft-validity="validity('ports', $event)" @draft-change="emit('draft-change')" />
      <p v-else>此类型使用下方通用 JSON 编辑；是否可运行以服务端校验为准。</p>
      <h3>outputs · 类型化输出契约</h3>
      <FieldDefEditor :model-value="node.outputs" path="node-output-" :readonly="readonly || keyDraft !== null" @update:model-value="patch({ outputs: $event })" @draft-validity="validity('outputs', $event)" />
      <button v-if="!readonly && keyDraft === null" class="app-btn app-btn--danger node-config-panel__delete-btn" type="button" @click="emit('remove-node', node.key)">删除节点</button>
    </template>
  </div>
</template>
<style scoped>
.node-config-panel { display: flex; flex-direction: column; gap: 8px; }
.node-config-panel label { display: flex; flex-direction: column; font-size: 12px; }
.node-config-panel h3 { font-size: 13px; }
</style>

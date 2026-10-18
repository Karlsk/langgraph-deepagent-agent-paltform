<script setup lang="ts">
import { computed, provide, ref } from 'vue'
import { useWorkflowFieldDrafts } from '@/composables/useWorkflowFieldDrafts'
import { WORKFLOW_FIELD_CONTEXT } from '@/workflow/fieldDrafts'
import type { IoSlot } from '@/workflow/v2IoNodes'
import type { FieldDefDTO, VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import FieldDefEditor from './FieldDefEditor.vue'
import ChatAnswerOutlet from './ChatAnswerOutlet.vue'
const props = withDefaults(defineProps<{ definition: WorkflowDefinitionV2DTO; slot: IoSlot; catalog?: VariableCatalogDTO | null; readonly?: boolean }>(), { catalog: null, readonly: false })
const emit = defineEmits<{ patch: [value: Partial<Pick<WorkflowDefinitionV2DTO, 'inputs' | 'outputs'>>]; 'draft-validity': [invalid: boolean]; 'semantic-validity': [invalid: boolean] }>()
const drafts = useWorkflowFieldDrafts()
provide(WORKFLOW_FIELD_CONTEXT, { nodeKey: computed(() => '$workflow'), definition: computed(() => props.definition) })
const errors = ref({ input: false, output: false })
const generations = ref({ input: 0, output: 0 })
const isChat = computed(() => props.definition.kind === 'chat')
const title = computed(() => props.slot === 'input' ? '输入 Schema（input_schema）' : isChat.value ? '输出（chat 固定流式出口）' : '返回结果契约')
function validity(slot: IoSlot, value: boolean): void { errors.value[slot] = value; emit('draft-validity', errors.value.input || errors.value.output) }
function patch(key: 'inputs' | 'outputs', fields: FieldDefDTO[]): void { if (!props.readonly) emit('patch', { [key]: fields }) }
function discardDraft(): void {
  const slot = props.slot
  drafts.discardField({ nodeKey: '$workflow', fieldPath: [slot === 'input' ? 'inputs' : 'outputs'] })
  validity(slot, false); generations.value[slot]++
}
defineExpose({ discardDraft })
</script>
<template>
  <section class="workflow-io-panel" data-workflow-draft data-testid="io-schema-panel">
    <h3 data-testid="io-schema-title">{{ title }}</h3>
    <div v-show="slot === 'input'" :inert="slot !== 'input' || undefined">
      <p>配置工作流输入。</p><p v-if="isChat" role="alert">chat 输入由会话提供，inputs 必须为空（KIND_INPUTS_FORBIDDEN）。</p>
      <FieldDefEditor :key="`input:${generations.input}`" :model-value="definition.inputs" :field-path="['inputs']" :readonly="readonly || isChat" @update:model-value="patch('inputs', $event)" @draft-validity="validity('input', $event)" />
    </div>
    <div v-show="slot === 'output'" :inert="slot !== 'output' || undefined">
      <ChatAnswerOutlet v-if="isChat" :definition="definition" :readonly="readonly" @patch="!readonly && emit('patch', $event)" />
      <template v-else>
        <p>结果类型来自正式结果节点的绑定。必填表示每条成功路径均须提供；删除或修改绑定不会自动删除这里的声明。</p>
        <p v-if="!definition.outputs.length" role="alert">请添加结果节点并配置返回字段。</p>
        <FieldDefEditor :key="`output:${generations.output}`" :model-value="definition.outputs" :field-path="['outputs']" :readonly="readonly" lock-types @update:model-value="patch('outputs', $event)" @draft-validity="validity('output', $event)" />
      </template>
    </div>
  </section>
</template>
<style scoped>
.workflow-io-panel { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
h3 { margin: 0; font-size: 14px; } p { font-size: 13px; overflow-wrap: anywhere; }
</style>

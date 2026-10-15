<script setup lang="ts">
import { provide, ref, watch } from 'vue'
import { createWorkflowFieldDrafts } from '@/composables/useWorkflowFieldDrafts'
import { WORKFLOW_FIELD_DRAFTS } from '@/workflow/fieldDrafts'
import type { VariableConsumerDTO } from '@/workflow/variableCandidates'
import type { VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { cloneV2Value, type EdgeV2DTO } from '@/workflow/v2Model'
import ConditionTreeEditor from '../panel/ConditionTreeEditor.vue'
const props = withDefaults(defineProps<{ modelValue: boolean; edge: EdgeV2DTO; nodeNames: { key: string; name: string }[]; readonly?: boolean; definition?: WorkflowDefinitionV2DTO; catalog?: VariableCatalogDTO | null; consumer?: VariableConsumerDTO | null }>(), { readonly: false })
const emit = defineEmits<{ 'update:modelValue': [value: boolean]; confirm: [payload: Pick<EdgeV2DTO, 'target' | 'condition' | 'label'>] }>()
const drafts = createWorkflowFieldDrafts()
provide(WORKFLOW_FIELD_DRAFTS, drafts)
const draft = ref(cloneV2Value(props.edge))
const invalid = ref(false)
watch(() => props.modelValue, visible => { if (visible) { drafts.reset(); draft.value = cloneV2Value(props.edge); invalid.value = false } })
function confirm(): void {
  if (props.readonly || invalid.value || !draft.value.target) return
  emit('confirm', { target: draft.value.target, condition: cloneV2Value(draft.value.condition), label: draft.value.label })
  emit('update:modelValue', false)
}
</script>
<template>
  <el-dialog :model-value="modelValue" title="编辑条件边" :close-on-click-modal="false" @update:model-value="emit('update:modelValue', $event)">
    <p>条件按边顺序首个命中；全部不命中将报错。多个无条件出边表示并行，不能混用条件和无条件出边。</p>
    <fieldset :disabled="readonly">
      <label>目标节点 <select v-model="draft.target" data-testid="edge-target"><option v-for="node in nodeNames" :key="node.key" :value="node.key">{{ node.name }}</option><option value="END">END</option></select></label>
      <label>label <input data-testid="edge-label" :value="draft.label ?? ''" @input="draft.label = ($event.target as HTMLInputElement).value" /></label>
      <button type="button" class="app-btn app-btn--secondary" @click="draft.label = null">清除 label</button>
      <ConditionTreeEditor v-if="modelValue" :model-value="draft.condition" :consumer="consumer" :definition="definition" :catalog="catalog" :readonly="readonly" @update:model-value="draft.condition = $event" @draft-validity="invalid = $event" />
    </fieldset>
    <template #footer><button class="app-btn app-btn--secondary" @click="emit('update:modelValue', false)">取消</button><button v-if="!readonly" data-testid="edge-confirm" class="app-btn app-btn--primary" :disabled="invalid || !draft.target" @click="confirm">确定</button></template>
  </el-dialog>
</template>

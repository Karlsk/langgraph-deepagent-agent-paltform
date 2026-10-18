<script setup lang="ts">
import { computed, provide, ref, watch } from 'vue'
import { createWorkflowFieldDrafts } from '@/composables/useWorkflowFieldDrafts'
import { WORKFLOW_FIELD_DRAFTS } from '@/workflow/fieldDrafts'
import type { VariableConsumerDTO } from '@/workflow/variableCandidates'
import type { VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { cloneV2Value, type EdgeV2DTO } from '@/workflow/v2Model'
import ConditionTreeEditor from '../panel/ConditionTreeEditor.vue'
const props = withDefaults(defineProps<{ revision: number; edge: EdgeV2DTO; nodeNames: { key: string; name: string }[]; readonly?: boolean; definition?: WorkflowDefinitionV2DTO; catalog?: VariableCatalogDTO | null; consumer?: VariableConsumerDTO | null }>(), { readonly: false })
const emit = defineEmits<{ apply: [] }>()
const drafts = createWorkflowFieldDrafts()
provide(WORKFLOW_FIELD_DRAFTS, drafts)
const draft = ref(cloneV2Value(props.edge))
const invalid = ref(false)
const openingRevision = ref(props.revision)
const initial = ref(JSON.stringify(props.edge))
const editorGeneration = ref(0)
const pending = computed(() => invalid.value || JSON.stringify(draft.value) !== initial.value)
function captureDraft(): { patch: Pick<EdgeV2DTO, 'target' | 'condition' | 'label'>; revision: number } | null {
  if (props.readonly || invalid.value || !draft.value.target) return null
  return { patch: { target: draft.value.target, condition: cloneV2Value(draft.value.condition), label: draft.value.label }, revision: openingRevision.value }
}
function discardDraft(): void {
  drafts.reset(); invalid.value = false; draft.value = cloneV2Value(props.edge)
  openingRevision.value = props.revision; initial.value = JSON.stringify(props.edge); editorGeneration.value++
}
watch(() => [props.revision, props.edge] as const, () => {
  if (!pending.value) discardDraft()
})
defineExpose({ pending, invalid, captureDraft, discardDraft })
</script>
<template>
  <section class="condition-edge-panel" data-testid="condition-edge-panel" data-workflow-draft>
    <p>条件按边顺序首个命中；全部不命中将报错。多个无条件出边表示并行，不能混用条件和无条件出边。</p>
    <fieldset :disabled="readonly">
      <label>目标节点 <select v-model="draft.target" data-testid="edge-target"><option v-for="node in nodeNames" :key="node.key" :value="node.key">{{ node.name }}</option><option value="END">END</option></select></label>
      <label>label <input data-testid="edge-label" :value="draft.label ?? ''" @input="draft.label = ($event.target as HTMLInputElement).value" /></label>
      <button type="button" class="app-btn app-btn--secondary" @click="draft.label = null">清除 label</button>
      <ConditionTreeEditor :key="editorGeneration" :model-value="draft.condition" :consumer="consumer" :definition="definition" :catalog="catalog" :readonly="readonly" @update:model-value="draft.condition = $event" @draft-validity="invalid = $event" />
    </fieldset>
    <button v-if="!readonly" data-testid="edge-confirm" class="app-btn app-btn--primary" :disabled="invalid || !draft.target" @click="emit('apply')">应用条件边</button>

  </section>
</template>

<style scoped>
.condition-edge-panel { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
fieldset { min-width: 0; margin: 0; border: 0; padding: 0; }
label { display: flex; flex-direction: column; gap: 4px; margin-bottom: 12px; }
</style>

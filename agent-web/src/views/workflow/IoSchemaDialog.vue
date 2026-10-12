<script setup lang="ts">
import { computed, ref } from 'vue'
import FieldDefEditor from '@/views/workflow/panel/FieldDefEditor.vue'
import type { FieldDefDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import type { IoSlot } from '@/workflow/v2IoNodes'

interface Props {
  definition: WorkflowDefinitionV2DTO
  readonly?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  readonly: false,
})

const emit = defineEmits<{
  patch: [value: Partial<Pick<WorkflowDefinitionV2DTO, 'inputs' | 'outputs'>>]
  'draft-validity': [invalid: boolean]
}>()

const visible = ref(false)
const slot = ref<IoSlot>('input')
const draftInvalid = ref(false)

const isInput = computed(() => slot.value === 'input')
const title = computed(() => (isInput.value ? '用户输入 Schema' : '输出 Schema'))
const fields = computed(() => (isInput.value ? props.definition.inputs : props.definition.outputs))
const inputLocked = computed(() => props.definition.kind === 'chat')
const needsOutput = computed(() => props.definition.kind === 'task' && slot.value === 'output' && props.definition.outputs.length === 0)

function open(next: IoSlot): void {
  slot.value = next
  draftInvalid.value = false
  visible.value = true
}
function close(): void {
  visible.value = false
  if (draftInvalid.value) {
    draftInvalid.value = false
    emit('draft-validity', false)
  }
}
function onFields(value: FieldDefDTO[]): void {
  if (props.readonly) return
  emit('patch', isInput.value ? { inputs: value } : { outputs: value })
}
function onValidity(invalid: boolean): void {
  draftInvalid.value = invalid
  emit('draft-validity', invalid)
}
function addAnswer(): void {
  if (props.readonly || props.definition.outputs.some((field) => field.key === 'answer')) return
  emit('patch', { outputs: [...props.definition.outputs, { key: 'answer', type: 'str', required: true, default: null, description: '' }] })
}
function onDialogInput(value: unknown): void {
  if (value !== true) close()
}
defineExpose({ open, close })
</script>

<template>
  <el-dialog
    :model-value="visible"
    :title="title"
    width="640px"
    :close-on-click-modal="false"
    data-testid="io-schema-dialog"
    @update:model-value="onDialogInput"
  >
    <div class="io-schema" data-workflow-draft>
      <p class="io-schema__hint">
        <template v-if="isInput">配置工作流级 inputs；伪节点与 schema 不进入 definition.nodes。</template>
        <template v-else>配置工作流级 outputs；输出键必须在唯一终端节点的输出契约中出现。</template>
      </p>
      <p v-if="inputLocked && isInput" class="io-schema__locked" role="alert">chat 输入由会话提供，inputs 必须为空（KIND_INPUTS_FORBIDDEN）。</p>
      <p v-if="needsOutput" class="io-schema__warning" role="alert">task 工作流需要至少一个输出字段（KIND_OUTPUTS_REQUIRED）。</p>
      <h3 class="io-schema__title" data-testid="io-schema-title">{{ isInput ? '输入字段' : '输出字段' }}</h3>
      <button
        v-if="!isInput && definition.kind === 'chat' && !readonly && !definition.outputs.some((field) => field.key === 'answer')"
        type="button"
        class="app-btn app-btn--secondary"
        data-testid="io-add-answer"
        @click="addAnswer"
      >添加 answer 输出</button>
      <FieldDefEditor
        :model-value="fields"
        :readonly="readonly || (inputLocked && isInput)"
        @update:model-value="onFields"
        @draft-validity="onValidity"
      />
    </div>
    <template #footer>
      <button type="button" class="app-btn app-btn--primary" data-testid="io-schema-close" @click="close">关闭</button>
    </template>
  </el-dialog>
</template>

<style scoped>
.io-schema { display: flex; flex-direction: column; gap: 8px; }
.io-schema__hint { margin: 0; font-size: 12px; color: var(--color-text-secondary); }
.io-schema__locked { margin: 0; font-size: 12px; color: var(--color-danger-600); }
.io-schema__warning { margin: 0; font-size: 12px; color: var(--color-warning-600); }
.io-schema__title { margin: 0; font-size: 13px; }
</style>

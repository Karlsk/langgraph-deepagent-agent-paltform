<script setup lang="ts">
import { computed, ref } from 'vue'
import { useConfirm } from '@/composables/useConfirm'
import FieldDefEditor from './panel/FieldDefEditor.vue'
import ChatAnswerOutlet from './panel/ChatAnswerOutlet.vue'
import type { IoSlot } from '@/workflow/v2IoNodes'
import type { FieldDefDTO, VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
const props = withDefaults(defineProps<{ definition: WorkflowDefinitionV2DTO; catalog?: VariableCatalogDTO | null; readonly?: boolean }>(), { catalog: null, readonly: false })
const emit = defineEmits<{ patch: [value: Partial<Pick<WorkflowDefinitionV2DTO, 'inputs' | 'outputs'>>]; 'draft-validity': [invalid: boolean]; 'semantic-validity': [invalid: boolean] }>()
const visible = ref(false)
const slot = ref<IoSlot>('input')
const draftInvalid = ref(false)
const editorGeneration = ref(0)
const isInput = computed(() => slot.value === 'input')
const isChat = computed(() => props.definition.kind === 'chat')
const title = computed(() => isInput.value ? '输入 Schema（input_schema）' : isChat.value ? '输出（chat 固定流式出口）' : '返回结果契约')
function open(next: IoSlot, _canvasId: string | null = null): void { if (!draftInvalid.value) { slot.value = next; visible.value = true } }
function close(): void { if (!draftInvalid.value) visible.value = false }
function validity(value: boolean): void { draftInvalid.value = value; emit('draft-validity', value) }
function patch(key: 'inputs' | 'outputs', fields: FieldDefDTO[]): void { if (!props.readonly) emit('patch', { [key]: fields }) }
async function discardDraft(): Promise<void> {
  const fingerprint = JSON.stringify(props.definition)
  await useConfirm('放弃尚未提交的无效文本？已提交的字段草稿仍保留。', async () => {
    if (fingerprint !== JSON.stringify(props.definition)) throw new Error('stale_draft')
    validity(false); editorGeneration.value++; visible.value = false
  }, { successMessage: '无效草稿已放弃' })()
}
defineExpose({ open, close })
</script>
<template>
  <el-dialog :model-value="visible" :title="title" width="720px" :close-on-click-modal="false" :show-close="!draftInvalid" data-testid="io-schema-dialog" @update:model-value="$event !== true && close()">
    <div class="io-schema" data-workflow-draft>
      <h3 data-testid="io-schema-title">{{ title }}</h3>
      <template v-if="isInput">
        <p>配置工作流输入。</p>
        <p v-if="isChat" role="alert">chat 输入由会话提供，inputs 必须为空（KIND_INPUTS_FORBIDDEN）。</p>
        <FieldDefEditor :key="editorGeneration" :model-value="definition.inputs" :readonly="readonly || isChat" @update:model-value="patch('inputs', $event)" @draft-validity="validity" />
      </template>
      <ChatAnswerOutlet v-else-if="isChat" :definition="definition" :readonly="readonly" @patch="!readonly && emit('patch', $event)" />
      <template v-else>
        <p>结果类型来自正式结果节点的绑定。必填表示每条成功路径均须提供；删除或修改绑定不会自动删除这里的声明。</p>
        <p v-if="!definition.outputs.length" role="alert">请添加结果节点并配置返回字段。</p>
        <FieldDefEditor :key="editorGeneration" :model-value="definition.outputs" :readonly="readonly" lock-types @update:model-value="patch('outputs', $event)" @draft-validity="validity" />
      </template>
    </div>
    <template #footer>
      <button v-if="draftInvalid && !readonly" type="button" class="app-btn app-btn--danger" data-testid="io-schema-discard-draft" @click="discardDraft">放弃无效草稿</button>
      <button type="button" class="app-btn app-btn--primary" data-testid="io-schema-close" :disabled="draftInvalid" @click="close">关闭</button>
    </template>
  </el-dialog>
</template>

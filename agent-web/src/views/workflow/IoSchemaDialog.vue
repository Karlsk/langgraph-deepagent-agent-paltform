<script setup lang="ts">
import { useNodeDescriptorContext } from '@/composables/useNodeDescriptors'
import { useConfirm } from '@/composables/useConfirm'
import { computed, ref, watch } from 'vue'
import FieldDefEditor from '@/views/workflow/panel/FieldDefEditor.vue'
import OutputFieldsEditor from '@/views/workflow/panel/OutputFieldsEditor.vue'
import ChatAnswerOutlet from '@/views/workflow/panel/ChatAnswerOutlet.vue'
import {
  buildOutputNodes, nextOutputNodeId, outputNodeId, type CanvasOutputNode, type IoSlot,
} from '@/workflow/v2IoNodes'
import { conflictingKeys, unclaimedOutputs, unionOutputs, type UnclaimedOutput } from '@/workflow/v2Outputs'
import type {
  FieldDefDTO, OutputFieldDraftDTO, OutputNodeDTO, VariableCatalogDTO, WorkflowDefinitionV2DTO,
} from '@/workflow/v2Model'

interface Props {
  definition: WorkflowDefinitionV2DTO
  catalog?: VariableCatalogDTO | null
  readonly?: boolean
}

const descriptors = useNodeDescriptorContext()
const props = withDefaults(defineProps<Props>(), {
  catalog: null,
  readonly: false,
})

const emit = defineEmits<{
  patch: [value: Partial<Pick<WorkflowDefinitionV2DTO, 'inputs' | 'outputs' | 'ui_layout'>>]
  'draft-validity': [invalid: boolean]
  'semantic-validity': [invalid: boolean]
  remove: [canvasId: string]
}>()

const visible = ref(false)
const slot = ref<IoSlot>('input')
const draftInvalid = ref(false)
const activeCanvasId = ref<string | null>(null)
/** 本地回声：patch 回流到 props 之前，弹窗里的输出节点不会因为 id 物化而短暂消失。 */
const layoutEcho = ref<WorkflowDefinitionV2DTO['ui_layout'] | null>(null)
watch(() => props.definition, () => { layoutEcho.value = null })

const effective = computed(() => (layoutEcho.value ? { ...props.definition, ui_layout: layoutEcho.value } : props.definition))
const outputNodes = computed(() => buildOutputNodes(effective.value))
const activeNode = computed(() => outputNodes.value.find(node => node.canvasId === activeCanvasId.value) ?? null)
const conflicts = computed(() => conflictingKeys(outputNodes.value, effective.value, props.catalog, descriptors.value))
watch(conflicts, value => { emit('semantic-validity', value.size > 0) }, { immediate: true })
const unclaimed = computed(() => unclaimedOutputs(effective.value, outputNodes.value, descriptors.value))

const isInput = computed(() => slot.value === 'input')
const isChat = computed(() => props.definition.kind === 'chat')
const title = computed(() => {
  if (isInput.value) return '输入 Schema（input_schema）'
  return isChat.value ? '输出（chat 固定流式出口）' : '输出 Schema（outputs）'
})
const inputLocked = computed(() => isChat.value)
const needsOutput = computed(() => !isChat.value && !isInput.value && props.definition.outputs.length === 0)

function nodeLabel(node: CanvasOutputNode): string {
  if (!node.source) return '未连线'
  const source = props.definition.nodes.find(candidate => candidate.key === node.source)
  return `终端 ${source?.name || node.source}`
}
function v23Verdict(item: UnclaimedOutput): string {
  const providerNames = item.providers.map(key => props.definition.nodes.find(node => node.key === key)?.name || key)
  if (providerNames.length === 1) return `V-23 命中：由 ${providerNames[0]} 提供`
  if (providerNames.length === 0) return 'OUTPUT_KEY_UNPROJECTED：没有终端节点的契约提供该键'
  return `OUTPUT_KEY_UNPROJECTED：${providerNames.join('、')} 都提供该键（需唯一命中）`
}

function open(next: IoSlot, canvasId: string | null = null): void {
  if (draftInvalid.value) return
  slot.value = next
  layoutEcho.value = null
  const nodes = next === 'output' ? buildOutputNodes(props.definition) : []
  activeCanvasId.value = nodes.some(node => node.canvasId === canvasId) ? canvasId : nodes[0]?.canvasId ?? null
  visible.value = true
}
function close(): void {
  if (draftInvalid.value) return
  visible.value = false
}
const editorGeneration = ref(0)
async function discardDraft(): Promise<void> {
  const fingerprint = JSON.stringify(props.definition)
  await useConfirm('放弃尚未提交的无效文本？已提交的字段草稿仍保留。', async () => {
    if (fingerprint !== JSON.stringify(props.definition)) throw new Error('stale_draft')
    draftInvalid.value = false
    editorGeneration.value++
    emit('draft-validity', false)
    visible.value = false
  }, { successMessage: '无效草稿已放弃' })()
}
function onDialogInput(value: unknown): void {
  if (value !== true) close()
}
function onValidity(invalid: boolean): void {
  draftInvalid.value = invalid
  emit('draft-validity', invalid)
}
function onInputs(value: FieldDefDTO[]): void {
  if (props.readonly) return
  emit('patch', { inputs: value })
}
function onFields(value: OutputFieldDraftDTO[]): void {
  const target = activeCanvasId.value
  if (!target) return
  commit(nodes => nodes.map(node => node.canvasId === target ? { ...node, fields: value } : node))
}
function onSelectNode(event: Event): void {
  activeCanvasId.value = (event.target as HTMLSelectElement).value || null
}
/** 删除当前输出节点（视图统一入口处理 END 边与条目）；选中项切到剩余第一个。 */
function onRemoveActive(): void {
  const target = activeCanvasId.value
  if (props.readonly || !target) return
  const remaining = outputNodes.value.filter(node => node.canvasId !== target)
  activeCanvasId.value = remaining[0]?.canvasId ?? null
  emit('remove', target)
}
function assignUnclaimed(key: string): void {
  const target = activeCanvasId.value
  const item = unclaimed.value.find(candidate => candidate.field.key === key)
  if (!target || !item) return
  const path = item.providers.length === 1 ? ['nodes', item.providers[0], 'outputs', key] : null
  commit(nodes => nodes.map(node => node.canvasId === target
    ? { ...node, fields: [...node.fields, { key, ref: path, description: item.field.description }] }
    : node))
}
function removeUnclaimed(key: string): void {
  if (props.readonly) return
  emit('patch', { outputs: props.definition.outputs.filter(field => field.key !== key) })
}
function onChatPatch(value: { outputs: FieldDefDTO[] }): void {
  if (props.readonly) return
  emit('patch', value)
}

function sameFields(left: OutputFieldDraftDTO[], right: OutputFieldDraftDTO[]): boolean {
  return JSON.stringify(left) === JSON.stringify(right)
}
/**
 * 输出节点字段的唯一写回路径：物化被改动的兜底派生节点，重算 definition.outputs 并集。
 * required/default 由 unionOutputs 从旧条目保留，未归属的旧键原样留下。
 */
function commit(mutate: (nodes: CanvasOutputNode[]) => CanvasOutputNode[]): void {
  if (props.readonly) return
  const before = outputNodes.value
  const stored: OutputNodeDTO[] = []
  const materialized = new Map<string, string>()
  for (const node of mutate(before)) {
    if (node.id !== null) {
      stored.push({ id: node.id, source: node.source, x: node.position.x, y: node.position.y, fields: node.fields })
      continue
    }
    const original = before.find(candidate => candidate.canvasId === node.canvasId)
    if (original && original.source === node.source && sameFields(original.fields, node.fields)) continue
    const id = nextOutputNodeId()
    stored.push({ id, source: node.source, x: node.position.x, y: node.position.y, fields: node.fields })
    materialized.set(node.canvasId, outputNodeId(id))
  }
  const uiLayout = { ...props.definition.ui_layout, outputs: stored }
  const nextDefinition = { ...props.definition, ui_layout: uiLayout }
  layoutEcho.value = uiLayout
  activeCanvasId.value = materialized.get(activeCanvasId.value ?? '') ?? activeCanvasId.value
  emit('patch', { ui_layout: uiLayout, outputs: unionOutputs(nextDefinition, buildOutputNodes(nextDefinition), props.catalog, descriptors.value) })
}
defineExpose({ open, close })
</script>

<template>
  <el-dialog
    :model-value="visible"
    :title="title"
    width="720px"
    :close-on-click-modal="false"
    :show-close="!draftInvalid"
    data-testid="io-schema-dialog"
    @update:model-value="onDialogInput"
  >
    <div class="io-schema" data-workflow-draft>
      <h3 class="io-schema__title" data-testid="io-schema-title">{{ title }}</h3>
      <template v-if="isInput">
        <p class="io-schema__hint">配置工作流级 inputs；伪节点与 schema 不进入 definition.nodes。</p>
        <p v-if="inputLocked" class="io-schema__locked" role="alert">chat 输入由会话提供，inputs 必须为空（KIND_INPUTS_FORBIDDEN）。</p>
        <FieldDefEditor
          :key="editorGeneration"
          :model-value="definition.inputs"
          :readonly="readonly || inputLocked"
          @update:model-value="onInputs"
          @draft-validity="onValidity"
        />
      </template>
      <ChatAnswerOutlet v-else-if="isChat" :definition="definition" :readonly="readonly" @patch="onChatPatch" />
      <template v-else>
        <p class="io-schema__hint">
          每个输出节点声明自己的字段；工作流级 outputs 是所有输出节点字段的并集。类型由引用推导，只读。
        </p>
        <p v-if="needsOutput" class="io-schema__warning" role="alert">task 工作流需要至少一个输出字段（KIND_OUTPUTS_REQUIRED）。</p>
        <label class="io-schema__switch">输出节点
          <select data-testid="output-node-select" :value="activeCanvasId ?? ''" @change="onSelectNode">
            <option v-for="node in outputNodes" :key="node.canvasId" :value="node.canvasId">{{ nodeLabel(node) }}</option>
          </select>
        </label>
        <button
          v-if="activeNode"
          type="button"
          class="app-btn app-btn--danger io-schema__remove"
          data-testid="io-remove-output"
          :disabled="readonly"
          @click="onRemoveActive"
        >删除输出节点</button>
        <p v-if="!activeNode" class="io-schema__hint" data-testid="output-node-empty">
          还没有输出节点：右键画布 →「添加节点」→「输入输出」→「输出」。
        </p>
        <OutputFieldsEditor
          v-if="activeNode"
          :definition="effective"
          :catalog="catalog"
          :fields="activeNode.fields"
          :conflicts="conflicts"
          :readonly="readonly"
          @update:fields="onFields"
          @semantic-validity="emit('semantic-validity', $event || conflicts.size > 0)"
          @draft-validity="onValidity"
        />
        <section v-if="unclaimed.length" class="io-schema__unclaimed" data-testid="unclaimed-outputs">
          <h4>未归属字段</h4>
          <p class="io-schema__hint">definition.outputs 里没有任何输出节点认领的键；重算不会丢弃它们，请分配或删除。</p>
          <div v-for="item in unclaimed" :key="item.field.key" class="io-schema__unclaimed-row">
            <code :data-testid="`unclaimed-${item.field.key}`">{{ item.field.key }}</code>
            <span>{{ item.field.type }}<template v-if="item.field.required"> · 必填</template></span>
            <span class="io-schema__verdict" :data-testid="`unclaimed-${item.field.key}-verdict`">{{ v23Verdict(item) }}</span>
            <button
              type="button"
              class="app-btn app-btn--secondary"
              :disabled="readonly || !activeNode"
              :data-testid="`unclaimed-${item.field.key}-assign`"
              @click="assignUnclaimed(item.field.key)"
            >分配到当前输出节点</button>
            <button
              type="button"
              class="app-btn app-btn--danger"
              :disabled="readonly"
              :data-testid="`unclaimed-${item.field.key}-remove`"
              @click="removeUnclaimed(item.field.key)"
            >删除</button>
          </div>
        </section>
      </template>
    </div>
    <template #footer>
      <p v-if="draftInvalid" role="alert">请修正无效 JSON，或明确放弃尚未提交的文本。</p>
      <button v-if="draftInvalid" type="button" class="app-btn app-btn--secondary" data-testid="io-discard-draft" @click="discardDraft">放弃无效草稿</button>
      <button type="button" class="app-btn app-btn--primary" data-testid="io-schema-close" :disabled="draftInvalid" @click="close">关闭</button>
    </template>
  </el-dialog>
</template>

<style scoped>
.io-schema { display: flex; flex-direction: column; gap: 8px; }
.io-schema__hint { margin: 0; font-size: 12px; color: var(--color-text-secondary); }
.io-schema__locked { margin: 0; font-size: 12px; color: var(--color-danger-600); }
.io-schema__warning { margin: 0; font-size: 12px; color: var(--color-warning-600); }
.io-schema__title { margin: 0; font-size: 13px; }
.io-schema__switch { display: flex; flex-direction: column; gap: 3px; font-size: 12px; }
.io-schema__remove { align-self: flex-start; }
.io-schema__unclaimed { display: flex; flex-direction: column; gap: 6px; padding-top: 8px; border-top: 1px solid var(--color-border-default); }
.io-schema__unclaimed h4 { margin: 0; font-size: 13px; }
.io-schema__unclaimed-row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 12px; }
.io-schema__verdict { color: var(--color-text-tertiary); }
</style>

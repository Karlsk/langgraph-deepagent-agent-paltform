<script setup lang="ts">
import { computed, inject, ref, watch } from 'vue'
import type { VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { WORKFLOW_FIELD_CONTEXT, draftWithin, parseFiniteJson, valueIdentity, type DraftOwner } from '@/workflow/fieldDrafts'
import type { VariableConsumerDTO } from '@/workflow/variableCandidates'
import { useWorkflowFieldDrafts } from '@/composables/useWorkflowFieldDrafts'
import { isRefValue } from '@/workflow/v2ParamTypes'
import BoundValueField from './BoundValueField.vue'
import VariablePickerV2 from './VariablePickerV2.vue'
const props = withDefaults(defineProps<{ modelValue: unknown; owner?: DraftOwner; definition?: WorkflowDefinitionV2DTO; catalog?: VariableCatalogDTO | null; readonly?: boolean }>(), { readonly: false, catalog: null })
const emit = defineEmits<{ 'update:modelValue': [value: unknown]; clear: []; 'draft-validity': [invalid: boolean]; 'draft-change': [] }>()
const drafts = useWorkflowFieldDrafts()
const context = inject(WORKFLOW_FIELD_CONTEXT, null)
const definition = computed(() => props.definition ?? context?.definition.value)
const owner = computed<DraftOwner>(() => props.owner ?? { nodeKey: context?.nodeKey.value ?? '$messages', fieldPath: ['inputs', 'messages'] })
const draft = computed(() => drafts.read(owner.value))
const blockers = computed(() => drafts.blockingReasons.value.filter(item => draftWithin(owner.value, item.owner)))
const blocked = computed(() => blockers.value.length > 0)
const rows = computed<Record<string, unknown>[]>(() => Array.isArray(props.modelValue) ? props.modelValue : [])
const representable = computed(() => props.modelValue === undefined || Array.isArray(props.modelValue) && props.modelValue.every(row => row && typeof row === 'object' && !Array.isArray(row) && typeof row.role === 'string' && Object.hasOwn(row, 'content')))
type Mode = 'rows' | 'ref' | 'json'
const override = ref<Mode | null>(null)
const mode = computed<Mode>(() => override.value ?? (draft.value?.mode === 'json' || draft.value?.mode === 'ref' ? draft.value.mode : isRefValue(props.modelValue) ? 'ref' : representable.value ? 'rows' : 'json'))
const consumer = computed<VariableConsumerDTO | null>(() => {
  const index = definition.value?.nodes.findIndex(node => node.key === owner.value.nodeKey) ?? -1
  return index < 0 ? null : { node_key: owner.value.nodeKey, field_path: ['nodes', String(index), ...owner.value.fieldPath], phase: 'input', binding_mode: 'ref' }
})
watch(blocked, invalid => emit('draft-validity', invalid), { immediate: true })
watch(() => props.modelValue, value => {
  if (draft.value?.error === null && draft.value.baseValue !== undefined && draft.value.baseValue !== valueIdentity(value)) drafts.clear(owner.value)
})
function rowOwner(index: number): DraftOwner { return { ...owner.value, fieldPath: [...owner.value.fieldPath, String(index), 'content'] } }
function commit(value: unknown): void {
  if (props.readonly) return
  drafts.discardField(owner.value)
  emit('draft-change'); emit('update:modelValue', value)
}
function changeMode(event: Event): void {
  if (props.readonly || blocked.value) return
  const next = (event.target as HTMLSelectElement).value as Mode
  override.value = next
  if (next === 'ref' && !isRefValue(props.modelValue)) drafts.write(owner.value, { raw: '', mode: 'ref', error: '请选择整个消息列表的变量；原值保留' })
  if (next === 'json') drafts.write(owner.value, { raw: JSON.stringify(props.modelValue, null, 2) ?? '', mode: 'json', error: null, baseValue: valueIdentity(props.modelValue) })
  emit('draft-change')
}
function jsonInput(event: Event): void {
  if (props.readonly) return
  const raw = (event.target as HTMLTextAreaElement).value
  try {
    const value = parseFiniteJson(raw)
    drafts.write(owner.value, { raw, mode: 'json', error: null, baseValue: valueIdentity(value) })
    emit('draft-change'); emit('update:modelValue', value)
  } catch { drafts.write(owner.value, { raw, mode: 'json', error: '消息 JSON 无效；草稿已保留' }); emit('draft-change') }
}
function change(index: number, patch: Record<string, unknown>): void {
  if (props.readonly) return
  // A repaired content field clears only itself; another row's invalid raw text remains owned.
  emit('draft-change')
  emit('update:modelValue', rows.value.map((row, i) => i === index ? { ...row, ...patch } : row))
}
function add(): void { if (!props.readonly && !blocked.value && representable.value) commit([...rows.value, { role: 'user', content: '' }]) }
function remove(index: number): void { if (!props.readonly && !blocked.value) commit(rows.value.filter((_, i) => i !== index)) }
function move(index: number, offset: number): void {
  if (props.readonly || blocked.value) return
  const next = [...rows.value], target = index + offset
  if (target < 0 || target >= next.length) return
  ;[next[index], next[target]] = [next[target]!, next[index]!]
  commit(next)
}
function clear(): void { if (!props.readonly) { drafts.discardField(owner.value); override.value = null; emit('draft-change'); emit('clear') } }
function discard(): void { if (!props.readonly) { drafts.discardField(owner.value); override.value = null; emit('draft-change') } }
function history(): void { if (!props.readonly && !blocked.value) { override.value = 'ref'; commit({ ref: ['sys', 'history'] }) } }
</script>
<template>
  <section class="message-rows-editor" :data-workflow-field-owner="JSON.stringify(owner)">
    <h3>显式消息与上下文</h3>
    <p v-if="modelValue !== undefined && modelValue !== null" data-testid="messages-priority">显式 messages 优先；已填写的 SYSTEM / USER 保留，但不会发送。不自动追加当前问题、提示词或历史。</p>
    <p v-else>未启用显式消息时使用 SYSTEM / USER。添加第一行将启用显式消息；清除消息绑定可恢复提示词。</p>
    <label>消息编辑方式 <select data-testid="messages-mode" :value="mode" :disabled="readonly || blocked" @change="changeMode"><option value="rows">有序消息行</option><option value="ref">整值列表引用</option><option value="json">高级 JSON</option></select></label>
    <template v-if="mode === 'rows'">
      <p v-if="!representable" role="status">当前高级值无法表示为消息行，原值保留；可显式替换为列表或继续高级编辑。</p>
      <template v-else>
        <p v-if="!rows.length">{{ modelValue === undefined ? '尚未设置消息列表' : '空消息列表 []，不会自动补入提示词' }}</p>
        <div v-for="(row, index) in rows" :key="index" class="message-rows-editor__row">
          <label>角色 <select :data-testid="`message-role-${index}`" :value="row.role" :disabled="readonly" @change="change(index, { role: ($event.target as HTMLSelectElement).value })"><option v-if="!['system', 'user', 'ai', 'assistant'].includes(String(row.role))" :value="String(row.role)" disabled>原角色 {{ row.role }}（需修复）</option><option v-for="role in ['system', 'user', 'ai', 'assistant']" :key="role" :value="role">{{ role }}</option></select></label>
          <BoundValueField :model-value="row.content" title="消息内容" :test-id="`message-content-${index}`" :owner="rowOwner(index)" :definition="definition" :catalog="catalog" :readonly="readonly" @update:model-value="change(index, { content: $event })" @clear="change(index, { content: '' })" @draft-change="emit('draft-change')" />
          <button :data-testid="`message-up-${index}`" class="app-btn app-btn--secondary" type="button" :disabled="readonly || blocked || index === 0" @click="move(index, -1)">上移</button>
          <button :data-testid="`message-down-${index}`" class="app-btn app-btn--secondary" type="button" :disabled="readonly || blocked || index === rows.length - 1" @click="move(index, 1)">下移</button>
          <button :data-testid="`message-remove-${index}`" class="app-btn app-btn--danger" type="button" :disabled="readonly || blocked" @click="remove(index)">删除消息</button>
        </div>
      </template>
      <button data-testid="message-add" class="app-btn app-btn--secondary" type="button" :disabled="readonly || blocked || !representable" @click="add">添加消息</button>
      <button v-if="!representable" class="app-btn app-btn--secondary" type="button" :disabled="readonly || blocked" @click="commit([])">替换为消息行列表</button>
    </template>
    <template v-else-if="mode === 'ref'">
      <code v-if="isRefValue(modelValue)">{{ modelValue.ref.join('.') }}</code>
      <VariablePickerV2 v-if="definition" :definition="definition" :catalog="catalog" :consumer="consumer" :accepted-types="['list']" :current-path="isRefValue(modelValue) ? modelValue.ref : null" :readonly="readonly" @select="commit" />
      <p v-else>尚无变量目录，原值保留。</p>
    </template>
    <textarea v-else data-testid="inputs-messages" :value="draft?.raw ?? JSON.stringify(modelValue, null, 2) ?? ''" :readonly="readonly" spellcheck="false" @input="jsonInput" />
    <p v-if="blocked" role="alert">存在未提交消息草稿；修复或放弃后才能调整顺序、删除或切换模式。</p>
    <p v-if="draft?.error" role="alert">{{ draft.error }}</p>
    <button v-if="draft?.error" class="app-btn app-btn--secondary" type="button" :disabled="readonly" @click="discard">放弃消息值草稿</button>
    <button v-if="definition?.kind === 'chat'" data-testid="messages-use-history" class="app-btn app-btn--secondary" type="button" :disabled="readonly || blocked" @click="history">显式绑定 sys.history 整个列表</button>
    <p v-if="definition?.kind === 'chat'">sys.history 仅发送历史列表，不自动追加当前 query；需要当前问题时，在消息行或 USER 中显式使用 sys.history_text 与 input.query。memory 开关和窗口不会自动修改节点绑定。</p>
    <button data-testid="messages-clear" class="app-btn app-btn--secondary" type="button" :disabled="readonly" @click="clear">清除消息绑定，恢复 SYSTEM / USER</button>
  </section>
</template>
<style scoped>.message-rows-editor { display: flex; flex-direction: column; gap: 6px; } .message-rows-editor__row { padding: 8px; border: 1px solid var(--color-border-default); border-radius: var(--radius-md); } h3 { font-size: 13px; } p { font-size: 12px; color: var(--color-text-secondary); } p[role="alert"] { color: var(--color-danger-600); } textarea { min-height: 72px; font-family: var(--app-font-mono, monospace); }</style>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { useWorkflowFieldDrafts } from '@/composables/useWorkflowFieldDrafts'
import type { FeaturesConfigDTO, StateVarDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'

type EditableKey = 'kind' | 'name' | 'description' | 'features' | 'config' | 'secrets' | 'state' | 'max_cycles'
const props = withDefaults(defineProps<{ definition: WorkflowDefinitionV2DTO; issues?: { field: string; message: string }[]; readonly?: boolean; kindLocked?: boolean }>(), { issues: () => [], readonly: false, kindLocked: false })
const emit = defineEmits<{ patch: [value: Partial<Pick<WorkflowDefinitionV2DTO, EditableKey>>]; 'draft-validity': [invalid: boolean] }>()
const drafts = useWorkflowFieldDrafts()
const errors = ref<Record<string, string>>({})
const configText = ref(JSON.stringify(props.definition.config, null, 2))
const stateText = ref(JSON.stringify(props.definition.state, null, 2))
const cyclesText = ref(String(props.definition.max_cycles))
watch(() => props.definition.config, (value) => { if (!errors.value.config) configText.value = JSON.stringify(value, null, 2) })
watch(() => props.definition.state, (value) => { if (!errors.value.state) stateText.value = JSON.stringify(value, null, 2) })
watch(() => props.definition.max_cycles, (value) => { if (!errors.value.max_cycles) cyclesText.value = String(value) })
function notifyValidity(): void {
  for (const key of ['config', 'state', 'max_cycles'] as const) {
    const owner = { nodeKey: '$workflow', fieldPath: [key] }
    if (errors.value[key]) drafts.write(owner, { raw: key === 'config' ? configText.value : key === 'state' ? stateText.value : cyclesText.value, mode: 'json', error: errors.value[key] })
    else drafts.clear(owner)
  }
  emit('draft-validity', Object.keys(errors.value).length > 0)
}
function discardDraft(): void {
  errors.value = {}; configText.value = JSON.stringify(props.definition.config, null, 2)
  stateText.value = JSON.stringify(props.definition.state, null, 2); cyclesText.value = String(props.definition.max_cycles)
  notifyValidity()
}
defineExpose({ discardDraft })

function patch<K extends EditableKey>(key: K, value: WorkflowDefinitionV2DTO[K]): void {
  if (props.readonly) return
  emit('patch', { [key]: value })
}
function parseObject(key: 'config' | 'state', event: Event): void {
  if (props.readonly) return
  const raw = (event.target as HTMLTextAreaElement).value
  if (key === 'config') configText.value = raw
  else stateText.value = raw
  try {
    const parsed: unknown = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) throw new Error('object_required')
    if (key === 'state' && Object.values(parsed).some(value => !value || typeof value !== 'object' || Array.isArray(value))) throw new Error('state_object_required')
    delete errors.value[key]
    if (key === 'config') patch('config', parsed as Record<string, unknown>)
    else patch('state', parsed as Record<string, StateVarDTO>)
  } catch { errors.value[key] = key === 'state' ? '每个 State 声明必须是 JSON 对象；请修正原文。' : '必须是有效的 JSON 对象' }
  notifyValidity()
}
function changeFeature<K extends keyof FeaturesConfigDTO>(key: K, value: FeaturesConfigDTO[K]): void {
  patch('features', { ...props.definition.features, [key]: value })
}
function changeMemory<K extends 'enabled' | 'strategy' | 'window'>(key: K, value: NonNullable<FeaturesConfigDTO['memory']>[K]): void {
  changeFeature('memory', { enabled: false, strategy: 'full', window: null, ...props.definition.features.memory, [key]: value })
}
function changeCycles(event: Event): void {
  if (props.readonly) return
  const raw = (event.target as HTMLInputElement).value
  cyclesText.value = raw
  const value = Number(raw)
  if (/^[1-9]\d*$/.test(raw) && Number.isSafeInteger(value)) {
    delete errors.value.max_cycles
    patch('max_cycles', value)
  } else errors.value.max_cycles = '最大循环次数必须是正整数'
  notifyValidity()
}
</script>

<template>
  <section class="workflow-meta" data-testid="workflow-meta-v2">
    <h2>工作流设置</h2>
    <div class="workflow-meta__row"><span>状态：{{ definition.status }}</span><span data-testid="meta-version">版本：{{ definition.version }}</span></div>
    <label>类型 <select data-testid="meta-kind" data-workflow-field-owner='{"nodeKey":"$workflow","fieldPath":["kind"]}' :value="definition.kind" :disabled="readonly || kindLocked" @change="patch('kind', ($event.target as HTMLSelectElement).value as WorkflowDefinitionV2DTO['kind'])"><option value="task">task</option><option value="chat">chat</option></select><span v-if="kindLocked" class="workflow-meta__hint">首次保存后类型不可修改</span></label>
    <label>名称 <input data-workflow-field-owner='{"nodeKey":"$workflow","fieldPath":["name"]}' :value="definition.name" :disabled="readonly" @change="patch('name', ($event.target as HTMLInputElement).value)" /></label>
    <label>说明 <textarea data-workflow-field-owner='{"nodeKey":"$workflow","fieldPath":["description"]}' :value="definition.description" :readonly="readonly" @change="patch('description', ($event.target as HTMLTextAreaElement).value)" /></label>
    <p class="workflow-meta__hint" data-testid="meta-io-hint">输入 / 输出 schema 在画布的输入、输出节点上编辑（点击节点打开）。</p>
    <h3>功能</h3>
    <label>Memory <input data-testid="meta-memory-enabled" data-workflow-field-owner='{"nodeKey":"$workflow","fieldPath":["features", "memory", "enabled"]}' type="checkbox" :checked="definition.features.memory?.enabled ?? false" :disabled="readonly" @change="changeMemory('enabled', ($event.target as HTMLInputElement).checked)" /></label>
    <label>Memory strategy <select data-workflow-field-owner='{"nodeKey":"$workflow","fieldPath":["features", "memory", "strategy"]}' :value="definition.features.memory?.strategy ?? 'full'" :disabled="readonly" @change="changeMemory('strategy', ($event.target as HTMLSelectElement).value as 'full' | 'window')"><option value="full">full</option><option value="window">window</option></select></label>
    <label>Memory window <input type="number" min="1" data-testid="meta-memory-window" data-workflow-field-owner='{"nodeKey":"$workflow","fieldPath":["features", "memory", "window"]}' :value="definition.features.memory?.window ?? ''" :disabled="readonly" @change="changeMemory('window', Number(($event.target as HTMLInputElement).value))" /></label>
    <label>Streaming <input type="checkbox" data-workflow-field-owner='{"nodeKey":"$workflow","fieldPath":["features", "streaming"]}' :checked="definition.features.streaming" :disabled="readonly" @change="changeFeature('streaming', ($event.target as HTMLInputElement).checked)" /></label>
    <label>Timeout (seconds) <input type="number" min="1" data-workflow-field-owner='{"nodeKey":"$workflow","fieldPath":["features", "timeout"]}' :value="definition.features.timeout" :disabled="readonly" @change="changeFeature('timeout', Number(($event.target as HTMLInputElement).value))" /></label>
    <label>允许私有网络 <input type="checkbox" data-workflow-field-owner='{"nodeKey":"$workflow","fieldPath":["features", "allow_private_networks"]}' :checked="definition.features.allow_private_networks" :disabled="readonly" @change="changeFeature('allow_private_networks', ($event.target as HTMLInputElement).checked)" /></label>
    <details><summary>高级参数</summary><h3>Config JSON</h3><textarea data-testid="meta-config" data-workflow-field-owner='{"nodeKey":"$workflow","fieldPath":["config"]}' :value="configText" :readonly="readonly" @input="parseObject('config', $event)" /><span v-if="errors.config" role="alert">{{ errors.config }}</span>
    <h3>State JSON</h3><p>State 变量声明；assign/dispatch 节点将在 P8 提供。</p><textarea data-testid="meta-state" data-workflow-field-owner='{"nodeKey":"$workflow","fieldPath":["state"]}' :value="stateText" :readonly="readonly" @input="parseObject('state', $event)" /><span v-if="errors.state" role="alert">{{ errors.state }}</span>
    <label>最大循环次数 <input data-testid="meta-max-cycles" data-workflow-field-owner='{"nodeKey":"$workflow","fieldPath":["max_cycles"]}' type="text" inputmode="numeric" :value="cyclesText" :disabled="readonly" @input="changeCycles" /></label><span v-if="errors.max_cycles" role="alert">{{ errors.max_cycles }}</span>
    </details>
    <div v-for="(issue, index) in issues" :key="index" class="workflow-meta__issue" role="alert">{{ issue.field }}: {{ issue.message }}</div>
  </section>
</template>

<style scoped>
.workflow-meta { display: flex; flex-direction: column; gap: 8px; overflow: auto; }
.workflow-meta h2, .workflow-meta h3 { margin: 8px 0 0; }
.workflow-meta label { display: flex; flex-direction: column; gap: 3px; font-size: 12px; }
.workflow-meta__row { display: flex; align-items: center; gap: 8px; }
.workflow-meta__issue { color: var(--color-danger-600); }
.workflow-meta textarea { min-height: 60px; font-family: monospace; }
.workflow-meta__hint { font-size: 11px; color: var(--color-text-tertiary); }
</style>

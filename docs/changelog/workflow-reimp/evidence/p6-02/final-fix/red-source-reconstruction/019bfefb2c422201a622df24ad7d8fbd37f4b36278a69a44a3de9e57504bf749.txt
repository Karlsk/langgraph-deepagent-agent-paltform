<script setup lang="ts">
import { ref, watch } from 'vue'
import FieldDefEditor from './FieldDefEditor.vue'
import type { FeaturesConfigDTO, SecretRefDTO, StateVarDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'

type EditableKey = 'kind' | 'name' | 'description' | 'inputs' | 'outputs' | 'features' | 'config' | 'secrets' | 'state' | 'max_cycles'
const props = withDefaults(defineProps<{ definition: WorkflowDefinitionV2DTO; issues?: { field: string; message: string }[]; readonly?: boolean }>(), { issues: () => [], readonly: false })
const emit = defineEmits<{ patch: [value: Partial<Pick<WorkflowDefinitionV2DTO, EditableKey>>]; 'draft-validity': [invalid: boolean] }>()
const errors = ref<Record<string, string>>({})
const inputInvalid = ref(false)
const outputInvalid = ref(false)
const configText = ref(JSON.stringify(props.definition.config, null, 2))
const stateText = ref(JSON.stringify(props.definition.state, null, 2))
const cyclesText = ref(String(props.definition.max_cycles))
const secretName = ref('')
const secretSource = ref<'env' | 'provider'>('env')
const secretRef = ref('')
watch(() => props.definition.config, (value) => { if (!errors.value.config) configText.value = JSON.stringify(value, null, 2) })
watch(() => props.definition.state, (value) => { if (!errors.value.state) stateText.value = JSON.stringify(value, null, 2) })
watch(() => props.definition.max_cycles, (value) => { if (!errors.value.max_cycles) cyclesText.value = String(value) })
function notifyValidity(): void { emit('draft-validity', Object.keys(errors.value).length > 0 || inputInvalid.value || outputInvalid.value) }
function setFieldValidity(which: 'inputs' | 'outputs', invalid: boolean): void {
  if (which === 'inputs') inputInvalid.value = invalid
  else outputInvalid.value = invalid
  notifyValidity()
}

function patch<K extends EditableKey>(key: K, value: WorkflowDefinitionV2DTO[K]): void {
  if (props.readonly) return
  emit('patch', { [key]: value })
}
function parseObject(key: 'config' | 'state', event: Event): void {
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
function safeSecrets(source: Record<string, SecretRefDTO> = props.definition.secrets): Record<string, SecretRefDTO> | null {
  const cleaned: Record<string, SecretRefDTO> = {}
  for (const [name, ref] of Object.entries(source)) {
    if (!ref || typeof ref !== 'object' || Object.keys(ref).some((key) => key !== 'env' && key !== 'provider')) return null
    if (typeof ref.env === 'string' && ref.env && !ref.provider) cleaned[name] = { env: ref.env }
    else if (typeof ref.provider === 'string' && ref.provider && !ref.env) cleaned[name] = { provider: ref.provider }
    else return null
  }
  return cleaned
}
function addSecret(): void {
  const name = secretName.value.trim()
  const reference = secretRef.value.trim()
  if (!name || !reference || props.readonly) return
  const existing = safeSecrets()
  if (!existing) return
  patch('secrets', { ...existing, [name]: { [secretSource.value]: reference } })
  secretName.value = ''
  secretRef.value = ''
}
function removeSecret(name: string): void {
  const source = { ...props.definition.secrets }
  delete source[name]
  const next = safeSecrets(source)
  if (!next) return
  patch('secrets', next)
}
function changeCycles(event: Event): void {
  const raw = (event.target as HTMLInputElement).value
  cyclesText.value = raw
  const value = Number(raw)
  if (/^[1-9]\d*$/.test(raw) && Number.isSafeInteger(value)) {
    delete errors.value.max_cycles
    patch('max_cycles', value)
  } else errors.value.max_cycles = '最大循环次数必须是正整数'
  notifyValidity()
}
function addAnswer(): void {
  if (props.definition.outputs.some((field) => field.key === 'answer')) return
  patch('outputs', [...props.definition.outputs, { key: 'answer', type: 'str', required: true, default: null, description: '' }])
}
</script>

<template>
  <section class="workflow-meta" data-testid="workflow-meta-v2">
    <h2>工作流设置</h2>
    <div class="workflow-meta__row"><span>状态：{{ definition.status }}</span><span data-testid="meta-version">版本：{{ definition.version }}</span></div>
    <label>类型 <select data-testid="meta-kind" :value="definition.kind" :disabled="readonly" @change="patch('kind', ($event.target as HTMLSelectElement).value as WorkflowDefinitionV2DTO['kind'])"><option value="task">task</option><option value="chat">chat</option></select></label>
    <label>名称 <input :value="definition.name" :disabled="readonly" @change="patch('name', ($event.target as HTMLInputElement).value)" /></label>
    <label>说明 <textarea :value="definition.description" :readonly="readonly" @change="patch('description', ($event.target as HTMLTextAreaElement).value)" /></label>
    <h3>输入字段</h3><p v-if="definition.kind === 'chat'">chat 输入由会话提供；切换类型不会删除已有字段。</p>
    <FieldDefEditor :model-value="definition.inputs" :readonly="readonly" @update:model-value="patch('inputs', $event)" @draft-validity="setFieldValidity('inputs', $event)" />
    <h3>输出字段</h3><p v-if="definition.kind === 'chat'">chat Answer 需要必填的 answer:str 输出字段和 Answer 节点。</p>
    <button v-if="definition.kind === 'chat' && !readonly && !definition.outputs.some((field) => field.key === 'answer')" data-testid="meta-add-answer" type="button" class="app-btn app-btn--secondary" @click="addAnswer">添加 answer 输出</button>
    <FieldDefEditor :model-value="definition.outputs" :readonly="readonly" @update:model-value="patch('outputs', $event)" @draft-validity="setFieldValidity('outputs', $event)" />
    <h3>功能</h3>
    <label>Memory <input data-testid="meta-memory-enabled" type="checkbox" :checked="definition.features.memory?.enabled ?? false" :disabled="readonly" @change="changeMemory('enabled', ($event.target as HTMLInputElement).checked)" /></label>
    <label>Memory strategy <select :value="definition.features.memory?.strategy ?? 'full'" :disabled="readonly" @change="changeMemory('strategy', ($event.target as HTMLSelectElement).value as 'full' | 'window')"><option value="full">full</option><option value="window">window</option></select></label>
    <label>Memory window <input type="number" min="1" :value="definition.features.memory?.window ?? ''" :disabled="readonly" @change="changeMemory('window', Number(($event.target as HTMLInputElement).value))" /></label>
    <label>Streaming <input type="checkbox" :checked="definition.features.streaming" :disabled="readonly" @change="changeFeature('streaming', ($event.target as HTMLInputElement).checked)" /></label>
    <label>Timeout (seconds) <input type="number" min="1" :value="definition.features.timeout" :disabled="readonly" @change="changeFeature('timeout', Number(($event.target as HTMLInputElement).value))" /></label>
    <label>允许私有网络 <input type="checkbox" :checked="definition.features.allow_private_networks" :disabled="readonly" @change="changeFeature('allow_private_networks', ($event.target as HTMLInputElement).checked)" /></label>
    <h3>Config JSON</h3><textarea data-testid="meta-config" :value="configText" :readonly="readonly" @input="parseObject('config', $event)" /><span v-if="errors.config" role="alert">{{ errors.config }}</span>
    <h3>State JSON</h3><p>State 变量声明；assign/dispatch 节点将在 P8 提供。</p><textarea data-testid="meta-state" :value="stateText" :readonly="readonly" @input="parseObject('state', $event)" /><span v-if="errors.state" role="alert">{{ errors.state }}</span>
    <label>最大循环次数 <input data-testid="meta-max-cycles" type="text" inputmode="numeric" :value="cyclesText" :disabled="readonly" @input="changeCycles" /></label><span v-if="errors.max_cycles" role="alert">{{ errors.max_cycles }}</span>
    <h3>Secrets 引用</h3><p>仅配置环境变量名或 provider 引用。</p>
    <div v-for="(secret, name) in definition.secrets" :key="name" class="workflow-meta__row"><span>{{ name }}: {{ secret?.env ? 'env' : secret?.provider ? 'provider' : '无效引用' }} {{ secret?.env ?? secret?.provider ?? '' }}</span><button v-if="!readonly" type="button" class="app-btn app-btn--danger" @click="removeSecret(String(name))">删除</button></div>
    <div v-if="!readonly" class="workflow-meta__row"><input data-testid="meta-secret-name" v-model="secretName" placeholder="名称" /><select data-testid="meta-secret-source" v-model="secretSource"><option value="env">env</option><option value="provider">provider</option></select><input data-testid="meta-secret-ref" v-model="secretRef" placeholder="引用名称" /><button data-testid="meta-secret-add" type="button" class="app-btn app-btn--secondary" @click="addSecret">添加引用</button></div>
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
</style>

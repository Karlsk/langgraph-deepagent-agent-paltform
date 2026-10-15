<script setup lang="ts">
import { computed, inject, onMounted, onScopeDispose, ref, watch } from 'vue'
import { listWorkflows, listWorkflowVersions, type WorkflowSummary, type WorkflowVersionSummary } from '@/api/workflow'
import type { FieldDefDTO, VariableCatalogDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { useSubworkflowContract } from '@/composables/useSubworkflowContract'
import { useNodeDescriptorContext } from '@/composables/useNodeDescriptors'
import { useWorkflowFieldDrafts } from '@/composables/useWorkflowFieldDrafts'
import { WORKFLOW_FIELD_CONTEXT, draftWithin } from '@/workflow/fieldDrafts'
import { isRefValue } from '@/workflow/v2ParamTypes'
import { resolveRefType } from '@/workflow/v2Catalog'
import BoundValueField from './BoundValueField.vue'
import NodeValueFieldsV2 from './NodeValueFieldsV2.vue'
const props = withDefaults(defineProps<{
  config: Record<string, unknown>; readonly?: boolean; excludeWorkflowId?: string;
  definition?: WorkflowDefinitionV2DTO; catalog?: VariableCatalogDTO | null;
  previewConfig?: Record<string, unknown>; refreshRevision?: number;
}>(), { readonly: false, excludeWorkflowId: '', catalog: null, refreshRevision: 0 })
const emit = defineEmits<{ 'update:config': [value: Record<string, unknown>]; 'draft-validity': [invalid: boolean]; 'draft-change': [] }>()
const context = inject(WORKFLOW_FIELD_CONTEXT, null)
const drafts = useWorkflowFieldDrafts()
const descriptors = useNodeDescriptorContext()
const nodeKey = computed(() => context?.nodeKey.value ?? '$standalone')
const mappingOwner = computed(() => ({ nodeKey: nodeKey.value, fieldPath: ['config', 'inputs_mapping'] }))
const mapping = computed<Record<string, unknown> | null>(() => props.config.inputs_mapping === undefined ? {} : record(props.config.inputs_mapping) ? props.config.inputs_mapping : null)
const source = computed(() => {
  const workflowId = typeof props.config.workflow_id === 'string' ? props.config.workflow_id : ''
  const raw = props.config.version ?? null
  const preview = raw === null && props.previewConfig?.workflow_id === workflowId ? props.previewConfig?.version : undefined
  return { workflowId, version: preview === undefined ? raw : preview }
})
const reader = useSubworkflowContract(() => source.value, () => props.refreshRevision)
const contract = reader.contract, contractError = reader.error, contractLoading = reader.loading
watch(() => JSON.stringify([source.value, props.refreshRevision]), () => { void reader.refresh() }, { immediate: true })
const workflows = ref<WorkflowSummary[]>([]), versions = ref<WorkflowVersionSummary[]>([])
const directoryLoading = ref(false)
const directoryFailed = ref(false), versionsFailed = ref(false), loading = ref(false), upgrading = ref(false)
const page = ref(1), total = ref(0)
const errors = ref(new Map<string, boolean>())
let generation = 0, upgradeGeneration = 0, directoryGeneration = 0
const options = computed(() => workflows.value.filter(w => w.workflow_id !== (props.excludeWorkflowId || props.definition?.workflow_id) && w.kind === 'task'))
const declarations = computed(() => contract.value?.inputs ?? [])
const pendingKeys = computed(() => drafts.blockingReasons.value.filter(item => draftWithin(mappingOwner.value, item.owner)).map(item => item.owner.fieldPath[2]).filter((key): key is string => key !== undefined))
const extraKeys = computed(() => [...new Set([...Object.keys(mapping.value ?? {}), ...pendingKeys.value])].filter(key => !declarations.value.some(field => field.key === key)))
const mappingRootInvalid = computed(() => Boolean(drafts.read(mappingOwner.value)?.error))
const otherConfig = computed(() => Object.fromEntries(Object.entries(props.config).filter(([key]) => !['workflow_id', 'version', 'inputs_mapping', 'timeout'].includes(key))))
const changes = ref<string[]>([])
let previous: { id: string; version: number; hash: string; inputs: FieldDefDTO[] } | null = null
watch(contract, next => {
  if (!next) return
  const notes: string[] = []
  if (previous && (previous.id !== next.workflow_id || previous.version !== next.version || previous.hash !== next.body_hash)) {
    notes.push(`契约从 ${previous.id} v${previous.version} 切换到 ${next.workflow_id} v${next.version}；映射原值保留`)
    for (const field of next.inputs) {
      const old = previous.inputs.find(item => item.key === field.key)
      if (!old) notes.push(`新增 ${field.required ? '必填' : '可选'}参数 ${field.key}`)
      else if (JSON.stringify(old) !== JSON.stringify(field)) notes.push(`参数 ${field.key} 声明已变化`)
    }
    for (const field of previous.inputs) if (!next.inputs.some(item => item.key === field.key)) notes.push(`原参数 ${field.key} 已不在新契约中`)
  }
  changes.value = notes
  previous = { id: next.workflow_id, version: next.version, hash: next.body_hash, inputs: next.inputs }
})
function record(value: unknown): value is Record<string, unknown> { return value !== null && typeof value === 'object' && !Array.isArray(value) }
function value(key: string): unknown { return mapping.value && Object.hasOwn(mapping.value, key) ? mapping.value[key] : undefined }
function assignable(type: string, expected: string): boolean { return expected === 'json' || type === expected || type === 'int' && expected === 'float' }
function matches(field: FieldDefDTO, input: unknown): boolean | null {
  if (isRefValue(input)) {
    const type = props.definition ? resolveRefType(input.ref, props.definition, props.catalog, descriptors.value)?.type : null
    return type ? assignable(type, field.type) : null
  }
  if (field.type === 'json') return true
  if (field.type === 'str') return typeof input === 'string'
  if (field.type === 'bool') return typeof input === 'boolean'
  if (field.type === 'int') return typeof input === 'number' && Number.isFinite(input) && Number.isInteger(input)
  if (field.type === 'float') return typeof input === 'number' && Number.isFinite(input)
  if (field.type === 'list') return Array.isArray(input)
  if (!record(input)) return false
  if (field.fields == null) return true
  return Object.keys(input).every(key => field.fields!.some(child => child.key === key))
    && field.fields.every(child => !Object.hasOwn(input, child.key) ? !child.required : matches(child, input[child.key]) !== false)
}
const mappingIssues = computed(() => {
  if (!contract.value) return ['尚未取得可用快照契约，原映射保留；请加载后预检。']
  const issues: string[] = []
  for (const field of declarations.value) {
    if (!mapping.value || !Object.hasOwn(mapping.value, field.key)) { if (field.required) issues.push(`必填参数 ${field.key} 未绑定`); continue }
    const result = matches(field, value(field.key))
    if (result === false) issues.push(`参数 ${field.key} 的类型或对象结构需要修正`)
    else if (result === null) issues.push(`参数 ${field.key} 的引用来源待预检证明`)
  }
  for (const key of extraKeys.value) issues.push(`原参数 ${key} 不在当前契约中，已保留，请修复或显式清除`)
  return issues
})
function validity(key: string, invalid: boolean): void { errors.value.set(key, invalid); emit('draft-validity', [...errors.value.values()].some(Boolean)) }
function patch(value: Record<string, unknown>): void { if (!props.readonly) { emit('draft-change'); emit('update:config', { ...props.config, ...value }) } }
function parameter(key: string, input: unknown): void { if (mapping.value !== null) patch({ inputs_mapping: { ...mapping.value, [key]: input } }) }
function clearParameter(key: string): void {
  if (props.readonly || mapping.value === null) return
  const next = { ...mapping.value }; delete next[key]
  validity(`row:${key}`, false); patch({ inputs_mapping: next })
}
function clearConfig(key: string): void { if (!props.readonly) { const config = { ...props.config }; delete config[key]; emit('draft-change'); emit('update:config', config) } }
function target(event: Event): void { patch({ workflow_id: (event.target as HTMLSelectElement).value, version: null }) }
async function loadVersions(reset = true): Promise<void> {
  const token = ++generation
  if (reset) { versions.value = []; page.value = 1; total.value = 0 }
  const id = props.config.workflow_id
  if (typeof id !== 'string' || !id) { loading.value = false; return }
  loading.value = true
  try {
    const result = await listWorkflowVersions(id, page.value, 20)
    if (token !== generation) return
    versions.value = [...versions.value, ...result.items]; total.value = result.total; versionsFailed.value = false
  } catch { if (token === generation) versionsFailed.value = true }
  finally { if (token === generation) loading.value = false }
}
function more(): void { page.value++; void loadVersions(false) }
async function upgrade(): Promise<void> {
  if (props.readonly || upgrading.value) return
  const id = props.config.workflow_id, pin = props.config.version, token = ++upgradeGeneration
  if (typeof id !== 'string' || !id) return
  upgrading.value = true
  try {
    const result = await listWorkflowVersions(id, 1, 1)
    if (token !== upgradeGeneration || props.config.workflow_id !== id || props.config.version !== pin) return
    const latest = result.items[0]
    if (result.items.length !== 1 || !latest || latest.kind !== 'task' || !Number.isSafeInteger(latest.version) || latest.version <= 0) throw new Error('latest_task_unavailable')
    patch({ version: latest.version })
  } catch { if (token === upgradeGeneration) versionsFailed.value = true }
  finally { if (token === upgradeGeneration) upgrading.value = false }
}
watch(() => props.config.workflow_id, () => { void loadVersions() }, { immediate: true })
watch(() => [props.config.workflow_id, props.config.version], () => { upgradeGeneration++; upgrading.value = false }, { flush: 'sync' })
async function loadWorkflows(): Promise<void> {
  const token = ++directoryGeneration
  directoryLoading.value = true
  try {
    const result = await listWorkflows()
    if (token !== directoryGeneration) return
    workflows.value = result; directoryFailed.value = false
  } catch { if (token === directoryGeneration) directoryFailed.value = true }
  finally { if (token === directoryGeneration) directoryLoading.value = false }
}
onScopeDispose(() => { generation++; upgradeGeneration++; directoryGeneration++ })
onMounted(() => { void loadWorkflows() })
</script>
<template>
  <div class="subworkflow-node-form">
    <fieldset :disabled="readonly">
      <legend>子工作流与版本</legend>
      <label>task 工作流 <select data-testid="subworkflow-target" :value="config.workflow_id" @change="target"><option value="">选择目标</option><option v-if="config.workflow_id && !options.some(w => w.workflow_id === config.workflow_id)" :value="String(config.workflow_id)" disabled>{{ config.workflow_id }}（当前不可选，原值保留）</option><option v-for="w in options" :key="w.workflow_id" :value="w.workflow_id">{{ w.workflow_id }}</option></select></label>
      <label>不可变版本 <select data-testid="subworkflow-version" :value="config.version ?? ''" @change="patch({ version: ($event.target as HTMLSelectElement).value ? Number(($event.target as HTMLSelectElement).value) : null })"><option value="">自动钉选</option><option v-if="config.version && !versions.some(v => v.version === config.version && v.kind === 'task')" :value="Number(config.version)" disabled>v{{ config.version }}（尚未加载或不可选，保留原 pin）</option><option v-for="v in versions.filter(v => v.kind === 'task')" :key="v.version" :value="v.version">v{{ v.version }} · {{ v.status }}</option></select></label>
      <button v-if="versions.length < total" class="app-btn app-btn--secondary" type="button" :disabled="loading" @click="more">更多版本</button>
      <button v-if="config.version != null" data-testid="subworkflow-upgrade" class="app-btn app-btn--secondary" type="button" :disabled="readonly || upgrading" @click="upgrade">明确升级 pin 到最高 task 快照</button>
      <button class="app-btn app-btn--secondary" data-testid="subworkflow-refresh-contract" type="button" :disabled="contractLoading" @click="reader.refresh()">刷新精确契约</button>
      <button v-if="versionsFailed" class="app-btn app-btn--secondary" type="button" @click="loadVersions()">重试版本</button>
    </fieldset>
    <button v-if="directoryFailed" data-testid="subworkflow-retry-directory" class="app-btn app-btn--secondary" type="button" :disabled="directoryLoading" @click="loadWorkflows">重试工作流目录</button>
    <p v-if="directoryFailed || versionsFailed" role="alert">目录或版本加载失败；已保存配置保留。</p>
    <p v-if="contractLoading" role="status">读取精确快照契约…</p><p v-if="contractError" data-testid="subworkflow-contract-error" role="alert">{{ contractError }}</p>
    <p v-if="contract" data-testid="subworkflow-contract-source">{{ contract.workflow_id }} · {{ config.version == null ? '暂定参数来自' : '固定参数来自' }} v{{ contract.version }} · {{ contract.status }}。{{ config.version == null ? '预检和保存都会再次选快照，当前预览没有锁定版本。' : '显式 pin 不自动升级。' }}</p>
    <p v-if="changes.length" data-testid="subworkflow-contract-changes" role="status">{{ changes.join('；') }}</p>
    <section v-if="mapping !== null"><h3>输入参数绑定</h3>
      <div v-for="field in declarations" :key="field.key" :data-testid="`subworkflow-field-${field.key}`">
        <p>{{ field.key }} · {{ field.type }} · {{ field.required ? '必填' : '可选，未绑定时省略' }} · {{ field.description }} <span v-if="Object.hasOwn(field, 'default')">默认：{{ JSON.stringify(field.default) }}（由子流入口处理，不回填绑定）</span></p>
        <BoundValueField :model-value="value(field.key)" :field="field" :title="field.key" :test-id="`mapping-${field.key}`" :field-path="['config', 'inputs_mapping', field.key]" :definition="definition" :catalog="catalog" :readonly="readonly" @update:model-value="parameter(field.key, $event)" @clear="clearParameter(field.key)" @draft-validity="validity(`row:${field.key}`, $event)" @draft-change="emit('draft-change')" />
      </div>
      <div v-for="key in extraKeys" :key="key" :data-testid="`subworkflow-extra-${key}`"><p>原参数 {{ key }}（不在当前契约，原值保留）</p><BoundValueField :model-value="value(key)" :title="key" :test-id="`mapping-${key}`" :field-path="['config', 'inputs_mapping', key]" :definition="definition" :catalog="catalog" :readonly="readonly" @update:model-value="parameter(key, $event)" @clear="clearParameter(key)" @draft-validity="validity(`row:${key}`, $event)" @draft-change="emit('draft-change')" /></div>
    </section>
    <p v-else role="alert">现有输入映射无法表示为参数行；原值保留，请在下方高级值中修正。</p>
    <p v-if="mappingIssues.length" data-testid="subworkflow-mapping-issues" role="status">{{ mappingIssues.join('；') }}。类型和作用域以预检为准。</p>
    <section v-if="contract"><h3>子流输出（v{{ contract.version }} 契约，只读预览）</h3><ul><li v-for="field in contract.outputs" :key="field.key">{{ field.key }} · {{ field.type }} · {{ field.description }}</li></ul><p>保存成功后才安装服务器返回的实际 pin 与输出声明。</p></section>
    <BoundValueField :model-value="config.timeout" type="float" title="超时（秒）" test-id="config-timeout" :field-path="['config', 'timeout']" :supports-ref="false" :supports-template="false" :readonly="readonly" @update:model-value="patch({ timeout: $event })" @clear="clearConfig('timeout')" @draft-validity="validity('timeout', $event)" @draft-change="emit('draft-change')" />
    <details :open="mappingRootInvalid"><summary>高级输入映射（保留原值）</summary><BoundValueField :model-value="config.inputs_mapping" type="object" title="输入映射" test-id="config-inputs_mapping" :field-path="['config', 'inputs_mapping']" :supports-ref="false" :supports-template="false" :readonly="readonly" @update:model-value="patch({ inputs_mapping: $event })" @clear="clearConfig('inputs_mapping')" @draft-validity="validity('mapping-root', $event)" @draft-change="emit('draft-change')" /></details>
    <details v-if="Object.keys(otherConfig).length"><summary>其他设置</summary><NodeValueFieldsV2 :model-value="otherConfig" :keys="Object.keys(otherConfig)" title="其他设置" section="config" node-type="subworkflow" :readonly="readonly" @update:model-value="value => emit('update:config', { ...Object.fromEntries(Object.entries(config).filter(([key]) => ['workflow_id', 'version', 'inputs_mapping', 'timeout'].includes(key))), ...value })" @draft-validity="validity('other', $event)" @draft-change="emit('draft-change')" /></details>
    <p>task 草稿快照可用于保存，发布还须检查依赖的 published 状态。映射不会隐式继承父输入；timeout 在节点边界检查，不能强制终止已启动的同步代码。</p>
  </div>
</template>
<style scoped>.subworkflow-node-form { display: flex; flex-direction: column; gap: 8px; } label { display: flex; flex-direction: column; } p { font-size: 12px; color: var(--color-text-secondary); } fieldset { min-width: 0; border: 1px solid var(--color-border-default); } h3 { font-size: 13px; }</style>

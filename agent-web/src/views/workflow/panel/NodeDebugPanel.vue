<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useNodeDebug } from '@/composables/useNodeDebug'
import type { FieldDefDTO, WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import type { DebugBinding, DebugContext, DebugJson, DebugRequirement } from '@/workflow/v2NodeDebug'
import type { LocatedV2Issue } from '@/workflow/v2Issues'
import { nodeLabelOf } from '@/workflow/labels'

const props = defineProps<{ definition: WorkflowDefinitionV2DTO; nodeKey: string; canEdit: boolean; draftInvalid: boolean }>()
const emit = defineEmits<{ close: []; issue: [issue: LocatedV2Issue] }>()
const { phase, prepared, result, fieldIssues, prepare, execute, invalidate } = useNodeDebug()
const panelElement = ref<HTMLElement | null>(null)
const submittedPaths = ref<string[]>([])
const samples = ref<Record<string, string>>({})
const indexText = ref('0')
const itemText = ref('')
const historyText = ref('[]')
const localIssues = ref<{ field: string; message: string }[]>([])
const nodeType = computed(() => props.definition.nodes.find(node => node.key === props.nodeKey)?.type)
const supported = computed(() => ['llm', 'http', 'python', 'react', 'subworkflow', 'output'].includes(nodeType.value ?? ''))
const busy = computed(() => phase.value === 'preparing' || phase.value === 'running')
const blocked = computed(() => !props.canEdit || props.draftInvalid || !supported.value)
const bindingRequirements = computed(() => {
  const unique = new Map<string, DebugRequirement>()
  for (const requirement of prepared.value?.requirements ?? []) {
    if (requirement.source !== 'binding' || !requirement.binding_path) continue
    const key = JSON.stringify(requirement.binding_path)
    // The exact shortest path supplies the parent object's type/fields contract.
    if (!unique.has(key) || JSON.stringify(requirement.path) === key) unique.set(key, requirement)
  }
  return [...unique.values()]
})
const needsHistory = computed(() => prepared.value?.requirements.some(r => r.source === 'context' && r.path[0] === 'sys' && ['history', 'history_text'].includes(r.path[1])))
const orphanNodes = computed(() => result.value?.nodes.filter(node => !result.value?.runs.some(run => run.run_id === node.run_id)) ?? [])
const projectionLabels = { text_truncated: '文本已截断', payload_omitted: '载荷已省略', non_json_value: '非 JSON 值已省略' }
function reset(): void {
  invalidate()
  samples.value = {}
  submittedPaths.value = []
  indexText.value = '0'
  itemText.value = ''
  historyText.value = '[]'
  localIssues.value = []
}
watch([() => props.definition, () => props.nodeKey, () => props.canEdit, () => props.draftInvalid], reset, { deep: true, flush: 'sync' })
function close(): void { reset(); emit('close') }
async function onPrepare(): Promise<void> {
  if (blocked.value || busy.value) return
  samples.value = {}; submittedPaths.value = []; localIssues.value = []; indexText.value = '0'; itemText.value = ''; historyText.value = '[]'
  await prepare(props.definition, props.nodeKey)
}
function finite(value: unknown): value is DebugJson {
  if (typeof value === 'number') return Number.isFinite(value)
  if (Array.isArray(value)) return value.every(finite)
  if (value !== null && typeof value === 'object') return Object.values(value).every(finite)
  return value === null || ['string', 'boolean'].includes(typeof value)
}
function matches(value: DebugJson, type: string, fields: FieldDefDTO[] | null | undefined): boolean {
  if (type === 'json') return true
  if (type === 'str') return typeof value === 'string'
  if (type === 'bool') return typeof value === 'boolean'
  if (type === 'int') return typeof value === 'number' && Number.isInteger(value)
  if (type === 'float') return typeof value === 'number'
  if (type === 'list') return Array.isArray(value)
  if (type !== 'object' || !value || typeof value !== 'object' || Array.isArray(value)) return false
  if (!fields) return true
  return Object.keys(value).every(key => fields.some(field => field.key === key)) && fields.every(field =>
    Object.hasOwn(value, field.key) ? matches(value[field.key], field.type, field.fields) : !field.required)
}
function parse(text: string, field: string): DebugJson | undefined {
  try {
    const value: unknown = JSON.parse(text)
    if (finite(value)) return value
  } catch { /* Report only a safe locator; never echo entered data. */ }
  localIssues.value.push({ field, message: '请输入合法、有限的 JSON 值' })
  return undefined
}
async function onExecute(): Promise<void> {
  if (blocked.value || busy.value || !prepared.value) return
  localIssues.value = []
  const bindings: DebugBinding[] = []
  for (const [index, requirement] of bindingRequirements.value.entries()) {
    const text = samples.value[JSON.stringify(requirement.binding_path)] ?? ''
    const field = `bindings/${index}/value`
    if (!text.trim()) {
      if (requirement.required) localIssues.value.push({ field, message: '必须显式填写样例；默认值不替代必填值' })
      continue
    }
    const value = parse(text, field)
    if (value === undefined) continue
    if (!matches(value, requirement.type, requirement.fields)) {
      localIssues.value.push({ field, message: `样例不符合 ${requirement.type} 声明（null 仅适用于 json）` })
      continue
    }
    bindings.push({ path: requirement.binding_path!, value })
  }
  const context: DebugContext = {}
  if (prepared.value.loop_context) {
    const index = Number(indexText.value)
    if (!indexText.value.trim() || !Number.isInteger(index) || index < 0) localIssues.value.push({ field: 'context/iteration_index', message: '游标必须是非负整数' })
    else context.iteration_index = index
    if (prepared.value.loop_context.item_required) {
      const value = parse(itemText.value, 'context/iteration_item')
      if (value !== undefined) context.iteration_item = value
    }
  }
  if (needsHistory.value) {
    const value = parse(historyText.value, 'context/history')
    if (Array.isArray(value) && value.every(message => message !== null && typeof message === 'object' && !Array.isArray(message) && (message.role === 'user' || message.role === 'assistant') && typeof message.content === 'string' && Object.keys(message).every(key => ['role', 'content'].includes(key)))) context.history = value as DebugContext['history']
    else localIssues.value.push({ field: 'context/history', message: '历史必须为 user/assistant 的 role、content 消息列表' })
  }
  if (localIssues.value.length) return
  submittedPaths.value = bindings.map(binding => JSON.stringify(binding.path))
  await execute(bindings, context)
}
function locateIssue(issue: LocatedV2Issue): void {
  if (issue.field.startsWith('definition/')) { emit('issue', issue); return }
  const bindingIndex = /^bindings\/(\d+)(?:\/|$)/.exec(issue.field)?.[1]
  let target: string | undefined
  if (bindingIndex !== undefined) {
    const path = submittedPaths.value[Number(bindingIndex)]
    const index = bindingRequirements.value.findIndex(requirement => JSON.stringify(requirement.binding_path) === path)
    if (index >= 0) target = `debug-binding-${index}`
  } else {
    const contextTargets: Record<string, string> = { iteration_index: 'debug-index', iteration_item: 'debug-item', history: 'debug-history' }
    if (issue.field.startsWith('context/')) target = contextTargets[issue.field.split('/')[1]]
  }
  if (target) panelElement.value?.querySelector<HTMLElement>(`[data-testid="${target}"]`)?.focus()
}
defineExpose({ invalidate: reset })
</script>
<template>
  <section ref="panelElement" data-node-debug data-testid="node-debug-panel" class="node-debug-panel" aria-label="临时单节点调试">
    <header><h3>临时调试 · {{ nodeLabelOf(definition, nodeKey) }}</h3><button data-testid="debug-close" class="app-btn app-btn--secondary" @click="close">停止接收</button></header>
    <p>仅本次内存记录。不会保存草稿；实际模型、HTTP、工具调用及部署 tracing 仍生效。</p>
    <p>停止接收或修改草稿只停止本次交付，不代表服务端已取消；不会自动重试或补读结果。</p>
    <p v-if="!canEdit">当前不可调试。</p>
    <p v-if="nodeType === 'loop'">loop 容器请使用完整 task 试运行；可以选择 body 内节点调试。</p>
    <p v-else-if="!supported">此节点类型不支持临时调试。</p>
    <p v-if="draftInvalid">请先修正当前未提交的草稿输入。</p>
    <button data-testid="debug-prepare" class="app-btn app-btn--secondary" :disabled="blocked || busy" @click="onPrepare">{{ phase === 'preparing' ? '准备中…' : '准备输入' }}</button>
    <div v-if="localIssues.length || fieldIssues.length" data-testid="debug-errors" role="alert">
      <p v-for="issue in localIssues" :key="issue.field">{{ issue.field }}: {{ issue.message }}</p>
      <button v-for="(issue, i) in fieldIssues" :key="i" class="node-debug-panel__issue" @click="locateIssue(issue)">{{ issue.code }} · {{ issue.field }}: {{ issue.message }}</button>
    </div>
    <template v-if="prepared">
      <p>基于保存版本 {{ prepared.base_version }} 的临时快照 · 等待预算 {{ prepared.limits.timeout_seconds }} 秒 + 15 秒交付余量</p>
      <details><summary>本次规范化草稿与 pin（未保存）</summary><pre>{{ JSON.stringify(prepared.definition, null, 2) }}</pre></details>
      <p v-for="warning in prepared.warnings" :key="warning.field">{{ warning.code }} · {{ warning.field }}: {{ warning.message }}</p>
      <ul aria-label="原引用及使用位置"><li v-for="(requirement, i) in prepared.requirements" :key="i">
        {{ requirement.path.join('/') }} · {{ requirement.type }} · {{ requirement.required ? '必填' : '可选' }} · {{ requirement.source }}
        <span>{{ requirement.has_default ? `默认值：${JSON.stringify(requirement.default)}` : '无默认值' }}</span>
        <span v-for="use in requirement.uses" :key="use.join('/')">使用于 {{ use.join('/') }}</span>
        <pre v-if="requirement.fields">{{ JSON.stringify(requirement.fields, null, 2) }}</pre>
      </li></ul>
      <label v-for="(requirement, i) in bindingRequirements" :key="JSON.stringify(requirement.binding_path)">
        {{ requirement.binding_path?.join('/') }} · {{ requirement.type }} 样例（JSON；字符串需双引号；留空表示不提交）
        <textarea :data-testid="`debug-binding-${i}`" v-model="samples[JSON.stringify(requirement.binding_path)]" :disabled="busy || blocked" spellcheck="false" />
      </label>
      <template v-if="prepared.loop_context">
        <p>模拟 {{ prepared.loop_context.loop_key }} / {{ prepared.loop_context.mode }} 游标，不执行 loop 调度</p>
        <label>iteration_index<input data-testid="debug-index" v-model="indexText" :disabled="busy || blocked" /></label>
        <label v-if="prepared.loop_context.item_required">iteration_item（JSON）<textarea data-testid="debug-item" v-model="itemText" :disabled="busy || blocked" /></label>
      </template>
      <label v-if="needsHistory">模拟历史（JSON，仅 user/assistant，不读取真实会话）<textarea data-testid="debug-history" v-model="historyText" :disabled="busy || blocked" /></label>
      <button data-testid="debug-execute" class="app-btn app-btn--primary" :disabled="busy || blocked" @click="onExecute">{{ phase === 'running' ? '执行中…' : '执行本次样例' }}</button>
    </template>
    <p v-if="phase === 'not_received'" role="alert">结果未收到，无法判定业务终态；不代表服务端已取消。再次执行将发起新的调用。</p>
    <div v-if="result" data-testid="debug-result">
      <h4>{{ result.status === 'success' ? '成功' : '失败' }} · {{ result.duration_ms }} ms · {{ result.failure_reason }}</h4>
      <p>{{ result.error }}</p>
      <p v-if="result.result_omitted">输出已省略（展示容量限制）</p>
      <pre v-if="result.status === 'success' && result.outputs !== null">{{ JSON.stringify(result.outputs, null, 2) }}</pre>
      <template v-if="result.status === 'failed' && result.diagnostic_outputs !== null"><h4>诊断部分输出（非成功结果）</h4><pre>{{ JSON.stringify(result.diagnostic_outputs, null, 2) }}</pre></template>
      <p v-if="result.process_incomplete">过程不完整：{{ result.process_reasons.join(' / ') }}</p>
      <p v-for="(issue, i) in result.projection_issues" :key="i">{{ projectionLabels[issue.kind] }} · {{ issue.path.join('/') }}</p>
      <h4>本次过程 · 按实际运行关联</h4>
      <details v-for="run in result.runs" :key="run.run_id" data-testid="debug-run">
        <summary>{{ run.workflow_id }} @ {{ run.base_version }} · {{ run.status }} · {{ run.duration_ms }} ms · {{ run.run_id }}</summary>
        <p v-if="run.parent_run_id">父运行 / 调用节点：{{ run.parent_run_id }} / {{ run.parent_node_key ? nodeLabelOf(definition, run.parent_node_key) : '—' }}</p><p>{{ run.error }}</p>
        <details v-for="node in result.nodes.filter(n => n.run_id === run.run_id)" :key="node.execution_id" data-testid="debug-node">
          <summary>{{ nodeLabelOf(definition, node.node_key) }} · {{ node.status }} · {{ node.duration_ms }} ms · attempt {{ node.attempt }} · iteration {{ node.iteration_index }} · {{ node.execution_id }}</summary>
          <p v-if="node.sub_run_id">子运行：{{ node.sub_run_id }}</p><p v-if="node.status === 'failed'">诊断记录（非成功结果）</p><pre>{{ JSON.stringify(node, null, 2) }}</pre>
        </details>
      </details>
      <details v-for="node in orphanNodes" :key="node.execution_id" data-testid="debug-node"><summary>{{ nodeLabelOf(definition, node.node_key) }} · {{ node.status }} · 运行记录缺失 {{ node.run_id }}</summary><pre>{{ JSON.stringify(node, null, 2) }}</pre></details>
    </div>
  </section>
</template>
<style scoped>
.node-debug-panel { display: flex; flex-direction: column; gap: 8px; margin-block: 12px; padding: 12px; border: 1px solid var(--color-border-default); border-radius: var(--radius-md); background: var(--color-bg-subtle); font-size: 12px; }
.node-debug-panel header { display: flex; align-items: center; justify-content: space-between; }
.node-debug-panel h3, .node-debug-panel h4, .node-debug-panel p { margin: 4px 0; }
.node-debug-panel label, .node-debug-panel li span { display: block; }
.node-debug-panel textarea { width: 100%; box-sizing: border-box; min-height: 64px; }
.node-debug-panel pre { white-space: pre-wrap; overflow-wrap: anywhere; }
.node-debug-panel details { padding-left: 8px; border-left: 1px solid var(--color-border-default); }
.node-debug-panel__issue { display: block; border: 0; background: none; color: var(--color-danger-600); text-align: left; cursor: pointer; }
</style>

<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import { getWorkflow, streamTask, fetchTaskStreamUpdates, getWorkflowRunTree, type WorkflowTaskResult, type WorkflowRunTreeRow } from '@/api/workflow'
import type { StreamEvent } from '@/types'
import { createContiguousTaskCursor } from '@/utils/contiguousTaskCursor'
import { projectLiveInstance, type CanvasExecution } from '@/workflow/v2RunOverlay'
import { getUser } from '@/utils/authStorage'
import type { WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { issuesFromV2Error, type LocatedV2Issue } from '@/workflow/v2Issues'

const props = defineProps<{ modelValue: boolean; workflowId: string }>()
interface LiveTaskState { instances: CanvasExecution[]; runId: string | null; workflowVersion: number | null; active: boolean }
const emit = defineEmits<{ 'update:modelValue': [value: boolean]; executed: [result: WorkflowTaskResult]; live: [state: LiveTaskState]; closed: [] }>()
const definition = ref<WorkflowDefinitionV2DTO | null>(null)
const values = ref<Record<string, string>>({})
const result = ref<WorkflowTaskResult | null>(null)
const issues = ref<LocatedV2Issue[]>([])
const error = ref('')
const loading = ref(false)
const tree = ref<WorkflowRunTreeRow[] | null>(null)
const treeLoading = ref(false)
const deliveryStatus = ref<'pending' | 'success' | 'failed'>('pending')
let generation = 0
let abort: AbortController | null = null
let pollTimer: ReturnType<typeof setInterval> | null = null
let cursor: ReturnType<typeof createContiguousTaskCursor> | null = null
let taskId: string | null = null
let done = false
let rootRunId: string | null = null
let workflowVersion: number | null = null
let pollInFlight = false
const instances = ref<CanvasExecution[]>([])
const recovery = ref(false)
interface StoredTask { taskId: string; workflowId: string; runId: string; workflowVersion: number | null; ownerId: number }
function storageKey(id: string): string { return `workflow-task:${id}` }
function rememberTask(id: string): void {
  const ownerId = getUser()?.id
  if (!taskId || !rootRunId || ownerId == null) return
  try { sessionStorage.setItem(storageKey(id), JSON.stringify({ taskId, workflowId: id, runId: rootRunId, workflowVersion, ownerId })) }
  catch { /* private browsing or storage quota */ }
}
function forgetTask(id: string): void {
  try { sessionStorage.removeItem(storageKey(id)) } catch { /* storage unavailable */ }
}

function stopDelivery(): void {
  abort?.abort()
  abort = null
  if (pollTimer) clearInterval(pollTimer)
  pollTimer = null
  cursor = null
  taskId = null
  pollInFlight = false
}
function publishLive(active: boolean): void {
  emit('live', { instances: [...instances.value], runId: rootRunId, workflowVersion, active })
}
function showRecovery(): void {
  recovery.value = true
  loading.value = false
  publishLive(false)
  if (pollTimer) clearInterval(pollTimer)
  pollTimer = null
}
function handleFrame(event: StreamEvent): void {
  if (event.type === 'task_init') {
    rootRunId = event.run_id ?? null
    workflowVersion = event.workflow_version ?? null
    rememberTask(props.workflowId)
  }
  if (event.type === 'run_started' && event.run_id === rootRunId) workflowVersion = event.workflow_version ?? workflowVersion
  const instance = projectLiveInstance(event)
  if (instance) {
    const index = instances.value.findIndex(row => row.instance_id === instance.instance_id)
    if (event.type === 'node_started' && index !== -1) return
    const parent = event.run_id === rootRunId ? null : runParents.get(event.run_id ?? '')
    instance.parent_run_id = parent?.parentRunId ?? null
    instance.parent_node_key = parent?.parentNodeKey ?? null
    if (parent) instance.canvas_key = parent.rootCanvasKey
    if (index === -1) instances.value.push(instance)
    else instances.value.splice(index, 1, { ...instances.value[index], ...instance })
  }
  if (event.type === 'run_started' && event.run_id && event.parent_run_id && event.parent_node_key) {
    const parent = runParents.get(event.parent_run_id)
    runParents.set(event.run_id, { parentRunId: event.parent_run_id, parentNodeKey: event.parent_node_key,
      rootCanvasKey: parent?.rootCanvasKey ?? event.parent_node_key })
  }
  if (event.type === 'task_result' && event.run_id && event.outputs && event.workflow_version !== undefined) {
    result.value = { run_id: event.run_id, workflow_version: event.workflow_version,
      duration_ms: event.duration_ms ?? 0, outputs: event.outputs,
      output_json: event.output_json ?? JSON.stringify(event.outputs) }
    emit('executed', result.value)
  }
  if (event.type === 'error') error.value = event.message ?? '任务执行失败'
  if (event.type === 'done') {
    done = true
    deliveryStatus.value = event.status === 'success' ? 'success' : 'failed'
    loading.value = false
    if ((event.status === 'success' && !result.value) || (event.status === 'failed' && result.value)) showRecovery()
    if (event.replay_incomplete) showRecovery()
    if (pollTimer) clearInterval(pollTimer)
    pollTimer = null
  }
  publishLive(!done && !recovery.value)
}
const runParents = new Map<string, { parentRunId: string; parentNodeKey: string; rootCanvasKey: string }>()
function acceptFrame(event: StreamEvent): void {
  if (event.type === 'task_init' && event.task_id && !cursor) {
    taskId = event.task_id
    cursor = createContiguousTaskCursor(event.task_id, -1, handleFrame)
  }
  if (cursor) cursor.accept(event)
  if (event.replay_incomplete) showRecovery()
}
async function restoreTask(id: string, current: number): Promise<void> {
  let saved: StoredTask | null = null
  try { saved = JSON.parse(sessionStorage.getItem(storageKey(id)) ?? 'null') as StoredTask | null }
  catch { forgetTask(id); return }
  if (!saved) return
  if (saved.workflowId !== id || saved.ownerId == null || saved.ownerId !== getUser()?.id
    || typeof saved.taskId !== 'string' || typeof saved.runId !== 'string') { forgetTask(id); return }
  try {
    const response = await fetchTaskStreamUpdates(id, saved.taskId, 0)
    if (current !== generation) return
    const init = response.events.find(event => event.type === 'task_init')
    // The updates route authorizes owner + workflow; task_init carries task/root/version only.
    if ((response.run_id != null && response.run_id !== saved.runId)
      || (init && (init.task_id !== saved.taskId || init.run_id !== saved.runId
        || (init.workflow_id != null && init.workflow_id !== id)
        || (saved.workflowVersion != null && init.workflow_version !== saved.workflowVersion)))) {
      forgetTask(id)
      return
    }
    // Authorization precedes projection. Replay from zero so displayed state and cursor agree.
    for (const event of response.events) acceptFrame(event)
    if (!cursor && response.run_id === saved.runId) {
      rootRunId = saved.runId
      workflowVersion = saved.workflowVersion
    }
    if (!cursor) {
      if (rootRunId) showRecovery()
      else forgetTask(id)
      return
    }
    if (response.replay_incomplete || response.replay_state === 'incomplete') { showRecovery(); return }
    if (response.replay_state === 'complete' && response.status !== 'running' && !done) { showRecovery(); return }
    if (!done && cursor) startPolling(current, id)
  } catch {
    if (current !== generation) return
    // An expired buffer may still have an authorized, persistent audit tree.
    try {
      const rows = await getWorkflowRunTree(id, saved.runId)
      if (current !== generation) return
      if (rows.some(row => row.run_id === saved.runId && row.workflow_id === id)) {
        rootRunId = saved.runId
        workflowVersion = saved.workflowVersion
        tree.value = rows
        showRecovery()
        return
      }
    } catch { /* denied or unavailable: display no cached metadata */ }
    if (current === generation) forgetTask(id)
  }
}
function startPolling(current: number, id: string): void {
  if (!taskId || pollTimer || recovery.value || done) return
  pollTimer = setInterval(async () => {
    if (current !== generation || !taskId || !cursor || pollInFlight) return
    pollInFlight = true
    const polledTaskId = taskId
    try {
      const response = await fetchTaskStreamUpdates(id, polledTaskId, cursor.nextCursor)
      if (current !== generation || taskId !== polledTaskId || !cursor) return
      for (const event of response.events) acceptFrame(event)
      if (response.replay_incomplete || response.replay_state === 'incomplete') { showRecovery(); return }
      if (response.replay_state === 'complete' && response.status !== 'running' && !done) showRecovery()
    } catch { if (current === generation && taskId === polledTaskId) showRecovery() }
    finally { if (current === generation) pollInFlight = false }
  }, 1000)
}

watch(() => [props.modelValue, props.workflowId] as const, async ([visible]) => {
  const current = ++generation
  stopDelivery()
  if (!visible) emit('closed')
  runParents.clear()
  rootRunId = null
  workflowVersion = null
  done = false
  deliveryStatus.value = 'pending'
  treeLoading.value = false
  instances.value = []
  recovery.value = false
  definition.value = null
  result.value = null
  tree.value = null
  issues.value = []
  values.value = {}
  error.value = ''
  loading.value = false
  if (!visible) return
  try {
    const loaded = await getWorkflow(props.workflowId)
    if (current !== generation) return
    if (!('schema_version' in loaded) || loaded.schema_version !== '2' || loaded.kind !== 'task') {
      error.value = '仅 DSL v2 task 可在此试运行；chat 请使用已发布 AgentApp 会话。'
      return
    }
    definition.value = loaded
    for (const field of loaded.inputs) {
      values.value[field.key] = !field.required && field.default != null
        ? field.type === 'str' ? String(field.default) : JSON.stringify(field.default)
        : ''
    }
    await restoreTask(props.workflowId, current)
  } catch { if (current === generation) error.value = '无法加载当前定义，请关闭后重试。' }
}, { immediate: true })
onBeforeUnmount(() => { generation++; stopDelivery(); emit('closed') })

async function execute(): Promise<void> {
  if (!definition.value || loading.value) return
  const inputs: Record<string, unknown> = {}
  issues.value = []
  error.value = ''
  result.value = null
  tree.value = null
  treeLoading.value = false
  forgetTask(props.workflowId)
  stopDelivery()
  runParents.clear()
  instances.value = []
  recovery.value = false
  rootRunId = null
  workflowVersion = null
  done = false
  deliveryStatus.value = 'pending'
  for (const field of definition.value.inputs) {
    const raw = values.value[field.key] ?? ''
    if (raw === '' && !field.required) continue
    try { inputs[field.key] = field.type === 'str' ? raw : JSON.parse(raw) }
    catch { error.value = `${field.key}: 请输入有效 JSON 值`; return }
  }
  const current = ++generation
  const id = props.workflowId
  abort = new AbortController()
  loading.value = true
  try {
    await streamTask(id, inputs, event => {
      if (current !== generation) return
      acceptFrame(event)
      if (cursor?.hasGap) startPolling(current, id)
    }, abort.signal)
    if (current !== generation) return
    if (!done && taskId) startPolling(current, id)
    else if (!done) { error.value = '连接已中断，无法确认任务状态。'; loading.value = false }
  } catch (cause) {
    if (current !== generation) return
    if (!taskId) { issues.value = issuesFromV2Error(cause, definition.value); loading.value = false }
    else startPolling(current, id)
  }
}
async function openTree(): Promise<void> {
  if ((!result.value && !rootRunId) || treeLoading.value) return
  const current = generation
  const runId = result.value?.run_id ?? rootRunId!
  const id = props.workflowId
  treeLoading.value = true
  try {
    const rows = await getWorkflowRunTree(id, runId)
    if (current === generation && (result.value?.run_id ?? rootRunId) === runId) tree.value = rows
  } catch { if (current === generation && (result.value?.run_id ?? rootRunId) === runId) error.value = '无法读取运行树，请重试。' }
  finally { if (current === generation) treeLoading.value = false }
}
</script>

<template>
  <el-dialog :model-value="modelValue" title="Task 试运行" width="720px" @update:model-value="emit('update:modelValue', $event)">
    <p>运行服务器当前已保存定义（包括草稿）。按声明提供 inputs；object/list/json 使用 JSON。</p>
    <p v-if="definition">{{ definition.status }} · v{{ definition.version }}</p>
    <label v-for="field in definition?.inputs ?? []" :key="field.key" class="task-field">
      {{ field.key }} · {{ field.type }} · {{ field.required ? '必填' : '可选，留空使用默认值' }}
      <span>{{ field.description }}</span>
      <textarea v-model="values[field.key]" :data-testid="`task-input-${field.key}`" :disabled="loading" />
      <small v-if="field.fields">字段契约：{{ JSON.stringify(field.fields) }}</small>
    </label>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-for="issue in issues" :key="issue.field" role="alert">{{ issue.field }}: {{ issue.message }}</p>
    <button class="app-btn app-btn--primary" data-testid="run-task" :disabled="!definition || loading" @click="execute">{{ loading ? '运行中…' : '运行' }}</button>
    <p v-if="rootRunId">运行 {{ rootRunId }} · v{{ workflowVersion ?? '—' }}</p>
    <p v-if="recovery" role="alert">过程补读不完整；请查看有权审计，{{ result ? '业务输出已收到，交付状态须单独确认。' : '结果状态尚未确认。' }}</p>
    <section v-if="result">
      <h3>执行结果</h3>
      <p>{{ result.run_id }} · v{{ result.workflow_version }} · {{ result.duration_ms }} ms</p>
      <pre>{{ JSON.stringify(result.outputs, null, 2) }}</pre>
    </section>
    <p v-if="result && deliveryStatus !== 'success'" data-testid="delivery-status">{{ deliveryStatus === 'failed' ? '交付失败，请查看运行审计。' : '交付终态未确认，正在等待补读或审计确认。' }}</p>
    <button v-if="rootRunId && (result || recovery)" class="app-btn app-btn--secondary" data-testid="run-tree-link" :disabled="treeLoading" @click="openTree">查看运行审计树</button>
    <ul v-if="tree" data-testid="run-tree">
      <li v-for="row in tree" :key="row.run_id">{{ row.run_id }} · {{ row.workflow_id }} v{{ row.workflow_version }} · {{ row.status }}<span v-if="row.parent_run_id"> ← {{ row.parent_run_id }} / {{ row.parent_node_key }}</span></li>
    </ul>
  </el-dialog>
</template>
<style scoped>
.task-field { display: flex; flex-direction: column; gap: 6px; margin-bottom: 12px; }
textarea, pre { font-family: monospace; overflow: auto; }
[role="alert"] { color: var(--color-danger-600); }
</style>

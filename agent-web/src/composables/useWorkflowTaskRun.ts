import { onScopeDispose, ref, watch } from 'vue'
import { getWorkflow, streamTask, fetchTaskStreamUpdates, getWorkflowRunTree, type WorkflowTaskResult, type WorkflowRunTreeRow } from '@/api/workflow'
import type { StreamEvent } from '@/types'
import { createContiguousTaskCursor } from '@/utils/contiguousTaskCursor'
import { projectLiveInstance, type CanvasExecution } from '@/workflow/v2RunOverlay'
import { getUser } from '@/utils/authStorage'
import { cloneV2Value, type WorkflowDefinitionV2DTO } from '@/workflow/v2Model'
import { issuesFromV2Error, type LocatedV2Issue } from '@/workflow/v2Issues'
export interface LiveTaskState { instances: CanvasExecution[]; runId: string | null; workflowVersion: number | null; active: boolean }
export function useWorkflowTaskRun(options: { workflowId: () => string; blocked?: () => boolean; onExecuted?: (result: WorkflowTaskResult) => void; onLive?: (state: LiveTaskState) => void }) {
  const definition = ref<WorkflowDefinitionV2DTO | null>(null)
  const values = ref<Record<string, string>>({})
  const result = ref<WorkflowTaskResult | null>(null)
  const issues = ref<LocatedV2Issue[]>([])
  const error = ref('')
  const loading = ref(false)
  const definitionLoading = ref(false)
  let disposed = false
  let readAbort: AbortController | null = null
  const tree = ref<WorkflowRunTreeRow[] | null>(null)
  const treeLoading = ref(false)
  const deliveryStatus = ref<'pending' | 'success' | 'failed'>('pending')
  let generation = 0
  let abort: AbortController | null = null
  let pollTimer: ReturnType<typeof setInterval> | null = null
  let cursor: ReturnType<typeof createContiguousTaskCursor> | null = null
  let taskId: string | null = null
  let done = false
  let publishedResult: string | null = null
  const rootRunId = ref<string | null>(null)
  const workflowVersion = ref<number | null>(null)
  let pollInFlight = false
  const instances = ref<CanvasExecution[]>([])
  const recovery = ref(false)
  interface StoredTask { taskId: string; workflowId: string; runId: string; workflowVersion: number | null; ownerId: number }
  let ownedTask: StoredTask | null = null
  function storageKey(id: string): string { return `workflow-task:${id}` }
  function rememberTask(id: string): void {
    const ownerId = getUser()?.id
    if (!taskId || !rootRunId.value || ownerId == null) return
    ownedTask = { taskId, workflowId: id, runId: rootRunId.value, workflowVersion: workflowVersion.value, ownerId }
    try { sessionStorage.setItem(storageKey(id), JSON.stringify(ownedTask)) }
    catch { /* private browsing or storage quota */ }
  }
  function forgetTask(id: string): void {
    try { sessionStorage.removeItem(storageKey(id)) } catch { /* storage unavailable */ }
  }

  function releaseDelivery(): void {
    abort?.abort()
    abort = null
    readAbort?.abort(); readAbort = null
    if (pollTimer) clearInterval(pollTimer)
    pollTimer = null
    cursor = null
    taskId = null
    pollInFlight = false
  }
  function publishLive(active: boolean): void {
    options.onLive?.({ instances: [...instances.value], runId: rootRunId.value, workflowVersion: workflowVersion.value, active })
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
      rootRunId.value = event.run_id ?? null
      workflowVersion.value = event.workflow_version ?? null
      rememberTask(options.workflowId())
    }
    if (event.type === 'run_started' && event.run_id === rootRunId.value) workflowVersion.value = event.workflow_version ?? workflowVersion.value
    const instance = projectLiveInstance(event)
    if (instance) {
      const index = instances.value.findIndex(row => row.instance_id === instance.instance_id)
      if (event.type === 'node_started' && index !== -1) return
      const parent = event.run_id === rootRunId.value ? null : runParents.get(event.run_id ?? '')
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
    if (event.type === 'task_result' && event.run_id && event.run_id === rootRunId.value && event.outputs && event.workflow_version !== undefined) {
      workflowVersion.value = event.workflow_version
      result.value = { run_id: event.run_id, workflow_version: event.workflow_version,
        duration_ms: event.duration_ms ?? 0, outputs: event.outputs,
        output_json: event.output_json ?? JSON.stringify(event.outputs) }
      const resultIdentity = `${taskId}:${event.run_id}`
      if (publishedResult !== resultIdentity) { publishedResult = resultIdentity; options.onExecuted?.(result.value) }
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
    if (event.replay_incomplete) showRecovery()
    publishLive(!done && !recovery.value)
  }
  const runParents = new Map<string, { parentRunId: string; parentNodeKey: string; rootCanvasKey: string }>()
  function acceptFrame(event: StreamEvent): void {
    if (event.type === 'task_init' && event.task_id && !cursor) {
      taskId = event.task_id
      cursor = createContiguousTaskCursor(event.task_id, -1, handleFrame)
    }
    if (cursor) cursor.accept(event)
  }
  async function restoreTask(id: string, current: number, own?: StoredTask | null): Promise<void> {
    let saved: StoredTask | null = own ?? null
    try { if (own === undefined) saved = JSON.parse(sessionStorage.getItem(storageKey(id)) ?? 'null') as StoredTask | null }
    catch { forgetTask(id); return }
    if (!saved) return
    if (saved.workflowId !== id || saved.ownerId == null || saved.ownerId !== getUser()?.id
      || typeof saved.taskId !== 'string' || typeof saved.runId !== 'string') { forgetTask(id); return }
    try {
      const response = await fetchTaskStreamUpdates(id, saved.taskId, 0, readAbort?.signal)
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
      ownedTask = saved
      // Authorization precedes projection. Replay from zero so displayed state and cursor agree.
      for (const event of response.events) acceptFrame(event)
      if (!cursor && response.run_id === saved.runId) {
        rootRunId.value = saved.runId
        workflowVersion.value = null
      }
      if (!cursor) {
        if (rootRunId.value) showRecovery()
        else forgetTask(id)
        return
      }
      if (response.replay_incomplete || response.replay_state === 'incomplete') { showRecovery(); return }
      if (response.replay_state === 'complete' && response.status !== 'running' && !done) { showRecovery(); return }
      if (!done && cursor) { loading.value = true; startPolling(current, id) }
    } catch {
      if (current !== generation) return
      // An expired buffer may still have an authorized, persistent audit tree.
      try {
        const rows = await getWorkflowRunTree(id, saved.runId, readAbort?.signal)
        if (current !== generation) return
        const root = rows.find(row => row.run_id === saved.runId && row.workflow_id === id)
        if (root) {
          ownedTask = saved
          rootRunId.value = saved.runId
          workflowVersion.value = root.workflow_version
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
        const response = await fetchTaskStreamUpdates(id, polledTaskId, cursor.nextCursor, readAbort?.signal)
        if (current !== generation || taskId !== polledTaskId || !cursor || done) return
        for (const event of response.events) acceptFrame(event)
        if (response.replay_incomplete || response.replay_state === 'incomplete') { showRecovery(); return }
        if (response.replay_state === 'complete' && response.status !== 'running' && !done) showRecovery()
      } catch { if (current === generation && taskId === polledTaskId && !done) showRecovery() }
      finally { if (current === generation) pollInFlight = false }
    }, 1000)
  }

  function reset(): void {
    generation++; releaseDelivery(); opening = null; publishedResult = null; ownedTask = null
    runParents.clear(); rootRunId.value = null; workflowVersion.value = null; done = false
    deliveryStatus.value = 'pending'; treeLoading.value = false; instances.value = []; recovery.value = false
    definition.value = null; result.value = null; tree.value = null; issues.value = []; values.value = {}; error.value = ''; loading.value = false; definitionLoading.value = false
  }
  let opening: Promise<void> | null = null
  function open(): Promise<void> {
    if (disposed || definition.value) return Promise.resolve()
    if (opening) return opening
    const current = generation; const id = options.workflowId()
    if (!id) return Promise.resolve()
    definitionLoading.value = true; error.value = ''
    readAbort = new AbortController()
    opening = (async () => {
      try {
        const loaded = await getWorkflow(id, 'json', readAbort!.signal)
        if (current !== generation) return
        if (!('schema_version' in loaded) || loaded.schema_version !== '2' || loaded.kind !== 'task') { error.value = '仅 DSL v2 task 可在此试运行；chat 请使用已发布 AgentApp 会话。'; return }
        definition.value = cloneV2Value(loaded)
        for (const field of loaded.inputs) values.value[field.key] = !field.required && field.default != null ? field.type === 'str' ? String(field.default) : JSON.stringify(field.default) : ''
        await restoreTask(id, current)
      } catch { if (current === generation) error.value = '无法加载当前定义，请关闭后重试。' }
      finally { if (current === generation) { definitionLoading.value = false; opening = null } }
    })()
    return opening
  }
  async function reloadInputs(): Promise<void> {
    if (disposed || loading.value || definitionLoading.value) return
    const current = ++generation; const id = options.workflowId()
    releaseDelivery(); treeLoading.value = false; error.value = ''; issues.value = []
    definitionLoading.value = true; readAbort = new AbortController()
    try {
      const loaded = await getWorkflow(id, 'json', readAbort.signal)
      if (current !== generation) return
      if (!('schema_version' in loaded) || loaded.schema_version !== '2' || loaded.kind !== 'task') { error.value = '仅 DSL v2 task 可在此试运行；chat 请使用已发布 AgentApp 会话。'; return }
      const retained = { ...values.value }
      for (const field of loaded.inputs) {
        if (!Object.hasOwn(retained, field.key)) retained[field.key] = !field.required && field.default != null ? field.type === 'str' ? String(field.default) : JSON.stringify(field.default) : ''
      }
      definition.value = cloneV2Value(loaded); values.value = retained
    } catch { if (current === generation) error.value = '无法重新读取输入契约，原输入已保留。' }
    finally { if (current === generation) definitionLoading.value = false }
  }
  function stopDelivery(): void {
    generation++; releaseDelivery(); opening = null; definitionLoading.value = false; loading.value = false; treeLoading.value = false
    if (rootRunId.value && !done) recovery.value = true
    publishLive(false)
  }
  async function resume(): Promise<void> {
    if (disposed || definitionLoading.value || loading.value) return
    stopDelivery(); const current = generation
    done = false; recovery.value = false; loading.value = true; readAbort = new AbortController()
    await restoreTask(options.workflowId(), current, ownedTask)
    if (current === generation && !cursor) { loading.value = false; recovery.value = true }
  }
  watch(options.workflowId, reset, { flush: 'sync' })
  onScopeDispose(() => { disposed = true; generation++; releaseDelivery() })

  async function execute(): Promise<void> {
    if (disposed || options.blocked?.() || !definition.value || loading.value || definitionLoading.value) return
    const inputs: Record<string, unknown> = {}
    issues.value = []
    error.value = ''
    for (const field of definition.value.inputs) {
      const raw = values.value[field.key] ?? ''
      if (raw === '' && !field.required) continue
      try { inputs[field.key] = field.type === 'str' ? raw : JSON.parse(raw) }
      catch { error.value = `${field.key}: 请输入有效 JSON 值`; return }
    }
    result.value = null
    tree.value = null
    treeLoading.value = false
    forgetTask(options.workflowId())
    publishedResult = null; ownedTask = null
    releaseDelivery()
    runParents.clear()
    instances.value = []
    recovery.value = false
    rootRunId.value = null
    workflowVersion.value = null
    done = false
    deliveryStatus.value = 'pending'
    const current = ++generation
    const id = options.workflowId()
    abort = new AbortController()
    readAbort = new AbortController()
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
    if ((!result.value && !rootRunId.value) || treeLoading.value) return
    const current = generation
    readAbort ??= new AbortController()
    const runId = result.value?.run_id ?? rootRunId.value!
    const id = options.workflowId()
    treeLoading.value = true
    try {
      const rows = await getWorkflowRunTree(id, runId, readAbort?.signal)
      if (current === generation && (result.value?.run_id ?? rootRunId.value) === runId) {
        tree.value = rows
        const root = rows.find(row => row.run_id === rootRunId.value && row.workflow_id === id)
        if (root) workflowVersion.value = root.workflow_version
      }
    } catch { if (current === generation && (result.value?.run_id ?? rootRunId.value) === runId) error.value = '无法读取运行树，请重试。' }
    finally { if (current === generation) treeLoading.value = false }
  }
  return { definition, values, result, issues, error, definitionLoading, loading, tree, treeLoading, deliveryStatus, recovery, instances, rootRunId, workflowVersion, open, execute, resume, openTree, stopDelivery, reloadInputs, reset }
}
export type WorkflowTaskRunController = ReturnType<typeof useWorkflowTaskRun>

/**
 * 聊天流状态机（G4 spec-g4-chat §9.1/§9.3）。
 *
 * 职责：把 `utils/sse.ts` 产出的 SSE 帧流分发为 UI 可渲染的 ChatViewItem
 * 列表，并维护 streaming / pendingInterrupt / errorMessage 三态：
 * - message 帧按 source 归并（coordinator 归一为 null），subagent 切换开新卡
 * - subagent tool_call 帧挂入当前 run 卡片并 closed 拆轮（卡片粒度 = 每个
 *   LLM 轮次）；coordinator tool_call 维持平铺折叠面板
 * - interrupt 帧重建审批卡片，submitDecisions 以 decisions JSON 消息通道
 *   resume（§5.2），本地先投影为胶囊
 * - loadHistory 拉取 L2 行经同一 reducer 投影（实时 / 刷新视图同构）并
 *   恢复 pending（§5.3）
 *
 * SSE 主 + 轮询兜底：SSE 首帧携带 task_init（task_id），前端存入
 * sessionStorage；SSE 断连后若有 task_id 则自动切轮询模式（1.5s 间隔
 * 拉取 /chat/updates）；页面刷新后 loadHistory 检查 sessionStorage 恢复
 * 轮询，实现刷新不丢失正在生成的回复。
 *
 * 生命周期：不注册 onBeforeUnmount（无组件实例的调用方会告警），由
 * ChatSessionView 在 onUnmounted 中显式调用 stop()。
 */
import { ref, watch, type Ref } from 'vue'

import { fetchMessages, fetchTaskStatus, fetchTaskUpdates } from '@/api/chat'
import { sseFetch } from '@/utils/sse'
import { createContiguousTaskCursor } from '@/utils/contiguousTaskCursor'
import { getUser } from '@/utils/authStorage'
import type { HistoryItem, InterruptPayload, StreamEvent } from '@/types'

/** 子智能体 run 卡片内收集的工具调用（名称 + 输出） */
export interface RunToolCall {
  name: string
  content: string
}

/** 消息列表视图模型：流式 assistant 块带归一 source，历史投影不带 */
export type ChatViewItem =
  | { kind: 'message'; role: 'user'; content: string }
  | { kind: 'message'; role: 'assistant'; content: string; source?: string | null }
  | {
      kind: 'subagent_run'
      source: string
      content: string
      running: boolean
      toolCalls: RunToolCall[]
      /** 工具调用已截断本轮文本：后续同 source 文本开新卡 */
      closed: boolean
    }
  | { kind: 'tool_call'; name: string; content: string }
  | { kind: 'summary'; content: string }
  | { kind: 'decision'; approved: number; rejected: number }
  | {
      kind: 'workflow_node'; runId: string; executionId: string; nodeKey: string
      displayKind: 'llm' | 'tools'; status: 'running' | 'success' | 'failed'
      outputs?: Record<string, unknown>; error?: string; durationMs?: number
      iterationIndex?: number; subRunId?: string; parentRunId?: string
    }

type SubAgentRunItem = Extract<ChatViewItem, { kind: 'subagent_run' }>

type DecisionCapsule = Extract<ChatViewItem, { kind: 'decision' }>

/** decisions JSON 消息通道前缀（与后端 _build_resume_value 生成格式对齐） */
const DECISIONS_PREFIX = '{"decisions"'

const DISCONNECTED_MESSAGE = '连接中断，本轮交付未确认。请查看对话历史'
const RECOVERY_MESSAGE = '过程补读不完整，请查看有权运行审计确认结果'
const AGENT_REPLAY_UNAVAILABLE_MESSAGE = '本轮对话的断线补读不可用'

/** sessionStorage key 前缀：按 session 存储 task_id 供刷新恢复 */
const STORAGE_PREFIX = 'chat:task:'
const RECOVERY_PREFIX = 'chat:recovery:'

/** 轮询间隔（毫秒） */
const POLL_INTERVAL_MS = 1500

/** 识别 decisions JSON 胶囊；非胶囊或解析失败返回 null（降级普通气泡） */
function parseDecisionCapsule(content: string): DecisionCapsule | null {
  if (!content.trimStart().startsWith(DECISIONS_PREFIX)) return null
  try {
    const parsed = JSON.parse(content) as { decisions?: Array<{ type?: string }> }
    if (!Array.isArray(parsed.decisions)) return null
    const approved = parsed.decisions.filter((d) => d.type === 'approve').length
    const rejected = parsed.decisions.filter((d) => d.type === 'reject').length
    if (approved + rejected === 0) return null
    return { kind: 'decision', approved, rejected }
  } catch {
    return null
  }
}

/** coordinator / system 归一为 null，其余 source 原样保留 */
function normalizeSource(rawSource: string | undefined | null): string | null {
  return !rawSource || rawSource === 'coordinator' || rawSource === 'system' ? null : rawSource
}

/**
 * message 归并（实时帧与历史行共用，保证两视图同构）：
 * - coordinator（归一为 null）：同 source 末块拼接；末位若为 run 卡片则收尾。
 * - subagent：末位为同 source 且未 closed 的 run 卡片则追加文本，否则开新卡
 *   （旧卡收尾）。
 */
function applyMessage(items: ChatViewItem[], content: string, rawSource: string | undefined | null): void {
  const source = normalizeSource(rawSource)
  const last = items.at(-1)
  if (source === null) {
    if (last?.kind === 'subagent_run') last.running = false
    if (last?.kind === 'message' && last.role === 'assistant' && !last.source) {
      last.content += content
      return
    }
    items.push({ kind: 'message', role: 'assistant', content, source })
    return
  }
  if (last?.kind === 'subagent_run' && last.source === source && !last.closed) {
    last.content += content
    return
  }
  if (last?.kind === 'subagent_run') last.running = false
  items.push({ kind: 'subagent_run', source, content, running: true, toolCalls: [], closed: false })
}

/** subagent tool_call 挂入末位同 source run 卡片并 closed；无则开新卡 */
function applyRunToolCall(items: ChatViewItem[], name: string, content: string, source: string): void {
  const last = items.at(-1)
  if (last?.kind === 'subagent_run' && last.source === source) {
    last.toolCalls.push({ name, content })
    last.closed = true
    return
  }
  if (last?.kind === 'subagent_run') last.running = false
  items.push({ kind: 'subagent_run', source, content: '', running: true, toolCalls: [{ name, content }], closed: true })
}

/**
 * tool_call 归并：subagent source 挂入 run 卡片（抽屉展示，不平铺）；
 * coordinator / 无 source 维持平铺折叠面板并截断 run 连续性。
 */
function applyToolCall(items: ChatViewItem[], name: string, content: string, rawSource: string | undefined | null): void {
  const source = normalizeSource(rawSource)
  if (source !== null) {
    applyRunToolCall(items, name, content, source)
    return
  }
  if (items.at(-1)?.kind === 'subagent_run') {
    const last = items.at(-1) as SubAgentRunItem
    last.running = false
  }
  items.push({ kind: 'tool_call', name, content })
}

/** L2 历史行 → 视图模型（无 source 行沿用旧投影，§6.1） */
function projectHistoryRow(row: HistoryItem): ChatViewItem {
  if (row.type === 'tool_call') {
    return { kind: 'tool_call', name: row.name ?? '', content: row.summary ?? '' }
  }
  if (row.type === 'summary') {
    return { kind: 'summary', content: row.content ?? '' }
  }
  const content = row.content ?? ''
  if (row.role === 'user') {
    const capsule = parseDecisionCapsule(content)
    if (capsule) return capsule
  }
  if (row.role === 'assistant') {
    return { kind: 'message', role: 'assistant', content }
  }
  return { kind: 'message', role: 'user', content }
}

/**
 * L2 行序列 → 视图模型列表：带 source 的 message / tool_call 行经与实时帧
 * 相同的 reducer 归并（刷新后卡片拆分与实时视图一致）；其余行走
 * projectHistoryRow。
 */
function projectHistoryRows(rows: HistoryItem[]): ChatViewItem[] {
  const items: ChatViewItem[] = []
  for (const row of rows) {
    if (row.type === 'message' && row.role === 'assistant' && row.source) {
      applyMessage(items, row.content ?? '', row.source)
      continue
    }
    if (row.type === 'tool_call' && row.source) {
      applyToolCall(items, row.name ?? '', row.content ?? row.summary ?? '', row.source)
      continue
    }
    items.push(projectHistoryRow(row))
  }
  return items
}

/** History projections are JSON-safe view data; never share mutable rows with live state. */
function copyHistoryItems(items: ChatViewItem[]): ChatViewItem[] {
  return structuredClone(items)
}

export function useChatStream(sessionId: Ref<string>) {
  const items = ref<ChatViewItem[]>([])
  const streaming = ref(false)
  const pendingInterrupt = ref<InterruptPayload | null>(null)
  const errorMessage = ref<string | null>(null)
  const recovery = ref<{ workflowId: string | null; runId: string | null } | null>(null)

  let controller: AbortController | null = null
  const taskId = ref<string | null>(null)
  let taskCursor: ReturnType<typeof createContiguousTaskCursor> | null = null
  let workflowId: string | null = null
  let runId: string | null = null
  let workflowAnswer = false
  let finalAnswer = false
  let receivedDone = false
  let roundStartIndex = 0
  let pollTimer: ReturnType<typeof setInterval> | null = null
  let generation = 0
  let authorizedHistoryItems: ChatViewItem[] | null = null

  function storageKey(): string {
    return STORAGE_PREFIX + sessionId.value
  }

  function clearTaskId(): void {
    taskId.value = null
    taskCursor = null
    try { sessionStorage.removeItem(storageKey()) } catch { /* quota / private mode */ }
  }

  function persist(): void {
    if (!taskId.value || !taskCursor) return
    try {
      sessionStorage.setItem(storageKey(), JSON.stringify({
        taskId: taskId.value, cursor: taskCursor.lastDisplayedSeq,
        items: items.value, workflowId, runId, workflowAnswer, finalAnswer, roundStartIndex,
        ownerId: getUser()?.id ?? null,
      }))
    } catch { /* quota / private mode */ }
  }

  function showRecovery(): void {
    if (runId || workflowAnswer) {
      recovery.value = { workflowId, runId }
      try {
        sessionStorage.setItem(RECOVERY_PREFIX + sessionId.value, JSON.stringify({
          ...recovery.value, ownerId: getUser()?.id ?? null,
        }))
      } catch { /* quota / private mode */ }
      errorMessage.value = RECOVERY_MESSAGE
    } else {
      errorMessage.value ??= AGENT_REPLAY_UNAVAILABLE_MESSAGE
    }
    streaming.value = false
    stopPolling()
    clearTaskId()
  }

  async function recoverFromPoll(expectedGeneration: number, expectedSession: string): Promise<void> {
    const confirmedFinal = finalAnswer ? answerItem()?.content ?? null : null
    const currentRoundNumber = items.value.slice(0, roundStartIndex + 1)
      .filter((item) => (item.kind === 'message' && item.role === 'user') || item.kind === 'decision').length
    try {
      const history = await fetchMessages(expectedSession)
      if (generation !== expectedGeneration || sessionId.value !== expectedSession) return
      authorizedHistoryItems = copyHistoryItems(projectHistoryRows(history.messages))
      pendingInterrupt.value = history.pending_interrupt ?? null
    } catch {
      // The last successfully authorized history remains the safe fallback.
    }
    if (generation !== expectedGeneration || sessionId.value !== expectedSession) return
    if (authorizedHistoryItems) {
      items.value = copyHistoryItems(authorizedHistoryItems)
      if (confirmedFinal !== null) {
        let roundNumber = 0
        let currentMarker = -1
        items.value.forEach((item, index) => {
          if ((item.kind === 'message' && item.role === 'user') || item.kind === 'decision') {
            roundNumber += 1
            if (roundNumber === currentRoundNumber) currentMarker = index
          }
        })
        const currentReply = currentMarker < 0 ? -1 : items.value.findIndex((item, index) =>
          index > currentMarker && item.kind === 'message' && item.role === 'assistant')
        if (currentReply >= 0) {
          const reply = items.value[currentReply]
          if (reply.kind === 'message' && reply.role === 'assistant') reply.content = confirmedFinal
          for (let index = items.value.length - 1; index > currentReply; index -= 1) {
            const item = items.value[index]
            if (item.kind === 'message' && item.role === 'assistant') items.value.splice(index, 1)
          }
        } else {
          items.value.push({ kind: 'message', role: 'assistant', content: confirmedFinal, source: null })
        }
      }
    } else if (!finalAnswer) {
      const partial = answerItem()
      if (partial) items.value.splice(items.value.indexOf(partial), 1)
    }
    roundStartIndex = items.value.length
    showRecovery()
  }

  function answerItem(): Extract<ChatViewItem, { kind: 'message'; role: 'assistant' }> | null {
    for (let i = items.value.length - 1; i >= roundStartIndex; i -= 1) {
      const item = items.value[i]
      if (item.kind === 'message' && item.role === 'assistant') return item
    }
    return null
  }

  function setAnswer(content: string, replace: boolean): void {
    const current = answerItem()
    if (current) current.content = replace ? content : current.content + content
    else if (content) items.value.push({ kind: 'message', role: 'assistant', content, source: null })
  }

  function applyNode(event: StreamEvent): void {
    if (!event.run_id || !event.execution_id || !event.node_key) return
    const index = items.value.findIndex((item) => item.kind === 'workflow_node'
      && item.runId === event.run_id && item.executionId === event.execution_id)
    const previous = index < 0 ? null : items.value[index]
    const row: Extract<ChatViewItem, { kind: 'workflow_node' }> = {
      kind: 'workflow_node', runId: event.run_id, executionId: event.execution_id,
      nodeKey: event.node_key, displayKind: event.display_kind === 'llm' ? 'llm' : 'tools',
      status: event.type === 'node_started' ? 'running' : event.status === 'failed' ? 'failed' : 'success',
      outputs: event.outputs, error: event.error, durationMs: event.duration_ms,
      iterationIndex: event.iteration_index, subRunId: event.sub_run_id,
      parentRunId: event.parent_run_id,
    }
    if (event.type === 'node_started' && previous) return
    if (index >= 0) items.value.splice(index, 1)
    items.value.push(row)
  }

  function handleFrame(event: StreamEvent): void {
    if (event.type === 'task_init' && event.run_id) {
      runId = event.run_id
      if (event.workflow_id) workflowId = event.workflow_id
    } else if (event.run_id && event.root_run_id && event.run_id === event.root_run_id) {
      runId = event.root_run_id
      if (event.workflow_id) workflowId = event.workflow_id
    }
    switch (event.type) {
      case 'task_init':
        if (event.task_id) {
          taskId.value = event.task_id
          persist()
        }
        break
      case 'message':
        if (!workflowAnswer) applyMessage(items.value, event.content ?? '', event.source)
        break
      case 'node_started':
      case 'node_finished':
        workflowAnswer = true
        applyNode(event)
        break
      case 'answer_delta':
        workflowAnswer = true
        if (!finalAnswer) setAnswer(event.content ?? '', false)
        break
      case 'answer_reset':
        workflowAnswer = true
        if (!finalAnswer) {
          const current = answerItem()
          if (current) items.value.splice(items.value.indexOf(current), 1)
        }
        break
      case 'answer_final':
        workflowAnswer = true
        setAnswer(event.content ?? '', true)
        finalAnswer = true
        break
      case 'tool_call':
        applyToolCall(items.value, event.name ?? '', event.content ?? '', event.source)
        break
      case 'summary':
        items.value.push({ kind: 'summary', content: event.summary_text ?? '' })
        break
      case 'interrupt':
        pendingInterrupt.value = { action_requests: event.action_requests ?? [] }
        break
      case 'error':
        errorMessage.value = event.message ?? '未知错误'
        break
      case 'done':
        receivedDone = true
        for (const item of items.value) {
          if (item.kind === 'subagent_run') item.running = false
        }
        if (event.replay_incomplete) showRecovery()
        else clearTaskId()
        break
    }
  }

  function acceptFrame(event: StreamEvent): void {
    if (event.type === 'task_init' && event.task_id && !taskCursor) {
      taskId.value = event.task_id
      taskCursor = createContiguousTaskCursor(event.task_id, -1, handleFrame)
    }
    if (taskCursor && event.seq !== undefined) taskCursor.accept(event)
    else if (event.seq === undefined) handleFrame(event) // legacy frames
    persist()
  }

  function stopPolling(): void {
    if (pollTimer !== null) {
      clearInterval(pollTimer)
      pollTimer = null
    }
  }

  function startPolling(): void {
    if (pollTimer !== null) return
    const polledSession = sessionId.value
    const polledGeneration = generation
    let inFlight = false
    streaming.value = true
    errorMessage.value = null
    pollTimer = setInterval(async () => {
      if (generation !== polledGeneration || sessionId.value !== polledSession) return
      if (!taskId.value) { stopPolling(); return }
      if (inFlight) return
      inFlight = true
      try {
        const result = await fetchTaskUpdates(polledSession, taskId.value, taskCursor?.nextCursor ?? 0)
        if (generation !== polledGeneration || sessionId.value !== polledSession) return
        for (const event of result.events) {
          acceptFrame(event)
        }
        if (result.run_id) runId = result.run_id
        if (result.replay_incomplete || result.replay_state === 'incomplete') {
          await recoverFromPoll(polledGeneration, polledSession)
          return
        }
        if (result.replay_state === 'complete' && result.status !== 'running') {
          // A complete cache without a contiguous done is a visible gap, not a result.
          if (taskId.value) await recoverFromPoll(polledGeneration, polledSession)
          else { stopPolling(); streaming.value = false }
        }
      } catch {
        if (generation !== polledGeneration || sessionId.value !== polledSession) return
        await recoverFromPoll(polledGeneration, polledSession)
      } finally {
        inFlight = false
      }
    }, POLL_INTERVAL_MS)
  }

  async function runStream(outgoing: ChatViewItem, payload: string): Promise<void> {
    const previousTask = taskId.value
    const previousAudit = { workflowId, runId }
    stop()
    if (previousTask) {
      if (previousAudit.workflowId && previousAudit.runId) {
        recovery.value = previousAudit
        try {
          sessionStorage.setItem(RECOVERY_PREFIX + sessionId.value, JSON.stringify({
            ...previousAudit, ownerId: getUser()?.id ?? null,
          }))
        } catch { /* quota / private mode */ }
      }
      if (!finalAnswer) {
        const partial = answerItem()
        if (partial) items.value.splice(items.value.indexOf(partial), 1)
      }
      clearTaskId()
    }
    const streamGeneration = ++generation
    const sentSession = sessionId.value
    receivedDone = false
    roundStartIndex = items.value.length
    workflowAnswer = false
    finalAnswer = false
    workflowId = null
    runId = null
    if (!previousTask) {
      recovery.value = null
      try { sessionStorage.removeItem(RECOVERY_PREFIX + sentSession) } catch { /* private mode */ }
    }
    items.value.push(outgoing)
    pendingInterrupt.value = null
    errorMessage.value = null
    streaming.value = true
    const streamController = new AbortController()
    controller = streamController
    try {
      await sseFetch({
        url: '/api/v1/chat/stream',
        headers: { 'X-Session-Id': sentSession },
        body: { messages: [{ role: 'user', content: payload }] },
        signal: streamController.signal,
        onEvent: (data) => {
          if (generation !== streamGeneration || sessionId.value !== sentSession) return
          try {
            acceptFrame(JSON.parse(data) as StreamEvent)
          } catch {
            // 非 JSON 帧忽略（心跳注释帧已在 sse.ts 过滤，此处兜底）
          }
        },
        onError: () => {
          if (generation !== streamGeneration || sessionId.value !== sentSession || receivedDone) return
          if (taskId.value) {
            startPolling()
          } else {
            errorMessage.value = DISCONNECTED_MESSAGE
            streaming.value = false
          }
        },
      })
    } catch {
      // onError 已写入提示或启动轮询；吞掉避免未处理 rejection
    } finally {
      if (generation !== streamGeneration || sessionId.value !== sentSession || controller !== streamController) return
      if (taskId.value && !pollTimer && !streamController.signal.aborted) startPolling()
      if (!pollTimer) {
        if (!receivedDone && !streamController.signal.aborted) errorMessage.value ??= DISCONNECTED_MESSAGE
        streaming.value = false
      }
    }
  }

  function send(content: string): Promise<void> {
    return runStream({ kind: 'message', role: 'user', content }, content)
  }

  function submitDecisions(approvals: boolean[]): Promise<void> {
    const approved = approvals.filter(Boolean).length
    const payload = JSON.stringify({
      decisions: approvals.map((ok) => ({ type: ok ? 'approve' : 'reject' })),
    })
    return runStream(
      { kind: 'decision', approved, rejected: approvals.length - approved },
      payload,
    )
  }

  function stop(): void {
    generation += 1
    controller?.abort()
    controller = null
    stopPolling()
    streaming.value = false
  }

  async function loadHistory(): Promise<void> {
    const requestedSession = sessionId.value
    const requestedGeneration = generation
    const data = await fetchMessages(requestedSession)
    if (generation !== requestedGeneration || sessionId.value !== requestedSession) return
    const authoritativeItems = projectHistoryRows(data.messages)
    authorizedHistoryItems = copyHistoryItems(authoritativeItems)
    items.value = copyHistoryItems(authoritativeItems)
    roundStartIndex = items.value.length
    for (const item of items.value) {
      if (item.kind === 'subagent_run') item.running = false
    }
    pendingInterrupt.value = data.pending_interrupt ?? null

    // Only inspect local state after authorized history has succeeded.
    const saved = (() => { try { return sessionStorage.getItem(storageKey()) } catch { return null } })()
    if (saved) {
      try {
        if (!saved.startsWith('{')) {
          await fetchTaskStatus(requestedSession, saved)
          if (generation !== requestedGeneration || sessionId.value !== requestedSession) return
          taskId.value = saved
          taskCursor = createContiguousTaskCursor(saved, -1, handleFrame)
          startPolling()
          return
        }
        const snapshot = JSON.parse(saved) as {
          taskId: string; cursor: number; items: ChatViewItem[]; workflowId: string | null
          runId: string | null; workflowAnswer: boolean; finalAnswer: boolean; ownerId: number | null
          roundStartIndex: number
        }
        if (!snapshot.taskId || !Number.isSafeInteger(snapshot.cursor) || !Array.isArray(snapshot.items)
          || !Number.isSafeInteger(snapshot.roundStartIndex) || snapshot.roundStartIndex < 0
          || snapshot.roundStartIndex > snapshot.items.length) throw new Error('invalid task snapshot')
        if (snapshot.ownerId !== (getUser()?.id ?? null)) {
          clearTaskId()
          return
        }
        taskId.value = snapshot.taskId
        taskCursor = createContiguousTaskCursor(snapshot.taskId, snapshot.cursor, handleFrame)
        items.value = snapshot.items
        workflowId = snapshot.workflowId
        runId = snapshot.runId
        workflowAnswer = snapshot.workflowAnswer
        finalAnswer = snapshot.finalAnswer
        roundStartIndex = snapshot.roundStartIndex
        const currentStatus = await fetchTaskStatus(sessionId.value, snapshot.taskId)
        if (generation !== requestedGeneration || sessionId.value !== requestedSession) return
        runId = currentStatus.run_id ?? snapshot.runId
        if (currentStatus.replay_state === 'incomplete' || currentStatus.replay_incomplete) {
          items.value = copyHistoryItems(authoritativeItems)
          roundStartIndex = items.value.length
          showRecovery()
        }
        else startPolling()
        return
      } catch {
        if (generation !== requestedGeneration || sessionId.value !== requestedSession) return
        items.value = copyHistoryItems(authoritativeItems)
        roundStartIndex = items.value.length
        showRecovery()
      }
    }
    const savedRecovery = (() => {
      try { return sessionStorage.getItem(RECOVERY_PREFIX + requestedSession) } catch { return null }
    })()
    if (savedRecovery) {
      try {
        const record = JSON.parse(savedRecovery) as { workflowId: string | null; runId: string | null; ownerId: number | null }
        if (record.ownerId === (getUser()?.id ?? null)) {
          recovery.value = { workflowId: record.workflowId, runId: record.runId }
          errorMessage.value = RECOVERY_MESSAGE
        }
      } catch { /* ignore malformed local state */ }
    }
  }

  watch(sessionId, () => {
    stop()
    const watchedGeneration = generation
    taskId.value = null
    taskCursor = null
    items.value = []
    pendingInterrupt.value = null
    errorMessage.value = null
    recovery.value = null
    workflowId = null
    runId = null
    workflowAnswer = false
    finalAnswer = false
    roundStartIndex = 0
    authorizedHistoryItems = null
    void loadHistory().catch(() => {
      if (generation === watchedGeneration) errorMessage.value = '历史读取失败'
    })
  })

  return {
    items,
    streaming,
    pendingInterrupt,
    errorMessage,
    recovery,
    send,
    submitDecisions,
    stop,
    loadHistory,
  }
}

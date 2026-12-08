// @vitest-environment happy-dom
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick, ref } from 'vue'
import { useChatStream } from '@/composables/useChatStream'

let authenticatedUserId: number | null = null
vi.mock('@/utils/authStorage', () => ({ getUser: () => authenticatedUserId === null ? null : { id: authenticatedUserId } }))

const sse = vi.fn()
const updates = vi.fn()
const messages = vi.fn()
const status = vi.fn()
vi.mock('@/utils/sse', () => ({ sseFetch: (...args: unknown[]) => sse(...args) }))
vi.mock('@/api/chat', () => ({
  fetchTaskUpdates: (...args: unknown[]) => updates(...args),
  fetchMessages: (...args: unknown[]) => messages(...args),
  fetchTaskStatus: (...args: unknown[]) => status(...args),
}))

async function frames(...events: Record<string, unknown>[]): Promise<void> {
  const call = sse.mock.calls.at(-1)?.[0] as { onEvent: (data: string) => void }
  for (const event of events) call.onEvent(JSON.stringify(event))
}

beforeEach(() => {
  vi.clearAllMocks()
  authenticatedUserId = null
  sessionStorage.clear()
  vi.useFakeTimers()
  sse.mockImplementation(async () => undefined)
  messages.mockResolvedValue({ messages: [], pending_interrupt: null })
  status.mockResolvedValue({ status: 'running', replay_state: 'pending', replay_incomplete: false })
  updates.mockResolvedValue({ events: [], status: 'running', next_cursor: 0, replay_state: 'pending', replay_incomplete: false })
})

describe('workflow chat stream', () => {
  it('updates one execution row in finish order and keeps node output separate from Answer', async () => {
    const chat = useChatStream(ref('s1'))
    const sending = chat.send('question')
    await frames(
      { type: 'task_init', task_id: 't1', seq: 0, run_id: 'r' },
      { type: 'node_started', task_id: 't1', seq: 1, run_id: 'r', execution_id: 'e1', node_key: 'a', node_type: 'http', display_kind: 'tools' },
      { type: 'node_started', task_id: 't1', seq: 2, run_id: 'r', execution_id: 'e2', node_key: 'a', node_type: 'llm', display_kind: 'llm' },
      { type: 'node_finished', task_id: 't1', seq: 3, run_id: 'r', execution_id: 'e2', node_key: 'a', node_type: 'llm', display_kind: 'llm', status: 'success', outputs: { response: 'second' } },
      { type: 'node_finished', task_id: 't1', seq: 4, run_id: 'r', execution_id: 'e1', node_key: 'a', node_type: 'http', display_kind: 'tools', status: 'success', outputs: { response: '<script>x</script>' } },
      { type: 'answer_delta', task_id: 't1', seq: 5, content: 'partial' },
      { type: 'answer_reset', task_id: 't1', seq: 6 },
      { type: 'answer_delta', task_id: 't1', seq: 7, content: 'retry' },
      { type: 'answer_final', task_id: 't1', seq: 8, content: 'final' },
      { type: 'message', task_id: 't1', seq: 9, content: 'wrapper', source: 'coordinator' },
      { type: 'done', task_id: 't1', seq: 10, status: 'success' },
    )
    await sending
    expect(chat.items.value.filter((x) => x.kind === 'workflow_node').map((x) => x.executionId)).toEqual(['e2', 'e1'])
    expect(chat.items.value.filter((x) => x.kind === 'workflow_node').map((x) => x.displayKind)).toEqual(['llm', 'tools'])
    expect(chat.items.value.filter((x) => x.kind === 'workflow_node')).toHaveLength(2)
    expect(chat.items.value.filter((x) => x.kind === 'message' && x.role === 'assistant').map((x) => x.content)).toEqual(['final'])
  })

  it('holds a gap and asks updates from the first missing seq, deduping cached replay', async () => {
    const chat = useChatStream(ref('s1'))
    const sending = chat.send('q')
    await frames({ type: 'task_init', task_id: 't1', seq: 0 }, { type: 'answer_delta', task_id: 't1', seq: 2, content: 'two' })
    await sending
    expect(chat.items.value.filter((x) => x.kind === 'message' && x.role === 'assistant')).toHaveLength(0)
    updates.mockResolvedValueOnce({ events: [
      { type: 'answer_delta', task_id: 't1', seq: 1, content: 'one' },
      { type: 'answer_delta', task_id: 't1', seq: 2, content: 'two' },
    ], status: 'running', next_cursor: 3, replay_state: 'pending', replay_incomplete: false })
    await vi.advanceTimersByTimeAsync(1500)
    expect(updates).toHaveBeenCalledWith('s1', 't1', 1)
    expect(chat.items.value.filter((x) => x.kind === 'message' && x.role === 'assistant').map((x) => x.content)).toEqual(['onetwo'])
    chat.stop()
  })

  it('removes a provisional Answer on reset before any final reply', async () => {
    const chat = useChatStream(ref('s1'))
    const sending = chat.send('q')
    await frames(
      { type: 'task_init', task_id: 't1', seq: 0 },
      { type: 'answer_delta', task_id: 't1', seq: 1, content: 'discard' },
      { type: 'answer_reset', task_id: 't1', seq: 2 },
    )
    await sending
    expect(chat.items.value.filter((x) => x.kind === 'message' && x.role === 'assistant')).toEqual([])
    chat.stop()
  })

  it('restores displayed state with contiguous cursor on a fresh mount and keeps session state separate', async () => {
    const session = ref('s1')
    const first = useChatStream(session)
    const sending = first.send('q')
    await frames({ type: 'task_init', task_id: 't1', seq: 0 }, { type: 'answer_delta', task_id: 't1', seq: 1, content: 'one' })
    await sending
    first.stop()
    const second = useChatStream(session)
    await second.loadHistory()
    expect(second.items.value.filter((x) => x.kind === 'message' && x.role === 'assistant').map((x) => x.content)).toEqual(['one'])
    updates.mockResolvedValueOnce({ events: [{ type: 'answer_delta', task_id: 't1', seq: 2, content: 'two' }], status: 'running', next_cursor: 3, replay_state: 'pending', replay_incomplete: false })
    await vi.advanceTimersByTimeAsync(1500)
    expect(updates).toHaveBeenCalledWith('s1', 't1', 2)
    expect(second.items.value.filter((x) => x.kind === 'message' && x.role === 'assistant').map((x) => x.content)).toEqual(['onetwo'])
    second.stop()
    session.value = 's2'
    const third = useChatStream(session)
    await third.loadHistory()
    expect(third.items.value).toEqual([])
  })

  it('uses chat recovery guidance when ordinary Agent replay fails after EOF', async () => {
    const chat = useChatStream(ref('s1'))
    const sending = chat.send('q')
    await frames({ type: 'task_init', task_id: 't1', seq: 0 })
    await sending
    updates.mockRejectedValueOnce(new Error('Valkey offline'))
    await vi.advanceTimersByTimeAsync(1500)
    expect(chat.errorMessage.value).toBe('本轮对话的断线补读不可用')
    expect(chat.recovery.value).toBeNull()
    expect(chat.streaming.value).toBe(false)
  })

  it('shows audit recovery for incomplete replay without inventing success', async () => {
    const chat = useChatStream(ref('s1'))
    const sending = chat.send('q')
    await frames({ type: 'task_init', task_id: 't1', seq: 0, run_id: 'r1', workflow_id: 'w1' })
    await sending
    updates.mockResolvedValueOnce({ events: [], status: 'done', next_cursor: 1, replay_state: 'incomplete', replay_incomplete: true, run_id: 'r1' })
    await vi.advanceTimersByTimeAsync(1500)
    expect(chat.recovery.value?.runId).toBe('r1')
    expect(chat.recovery.value?.workflowId).toBe('w1')
    expect(chat.items.value.filter((x) => x.kind === 'message' && x.role === 'assistant')).toHaveLength(0)
    chat.stop()
  })

  it('does not reveal a stored process snapshot when history authorization fails', async () => {
    const first = useChatStream(ref('s1'))
    const sending = first.send('private')
    await frames({ type: 'task_init', task_id: 't1', seq: 0 }, { type: 'answer_delta', task_id: 't1', seq: 1, content: 'secret' })
    await sending
    first.stop()
    messages.mockRejectedValueOnce(new Error('forbidden'))
    const second = useChatStream(ref('s1'))
    await expect(second.loadHistory()).rejects.toThrow('forbidden')
    expect(second.items.value).toEqual([])
  })

  it('does not restore another authenticated user’s local snapshot', async () => {
    authenticatedUserId = 1
    const first = useChatStream(ref('s1'))
    const sending = first.send('private')
    await frames({ type: 'task_init', task_id: 't1', seq: 0 }, { type: 'answer_delta', task_id: 't1', seq: 1, content: 'secret' })
    await sending
    first.stop()
    authenticatedUserId = 2
    const second = useChatStream(ref('s1'))
    await second.loadHistory()
    expect(second.items.value).toEqual([])
    expect(sessionStorage.getItem('chat:task:s1')).toBeNull()
    authenticatedUserId = null
  })

  it('clears the active projection when the same view changes session', async () => {
    const session = ref('s1')
    const chat = useChatStream(session)
    const sending = chat.send('q')
    await frames({ type: 'task_init', task_id: 't1', seq: 0 }, { type: 'answer_final', task_id: 't1', seq: 1, content: 's1 answer' })
    await sending
    session.value = 's2'
    await nextTick()
    expect(chat.items.value).toEqual([])
    expect(chat.streaming.value).toBe(false)
  })

  it('offers audit after a task cache expires on refresh', async () => {
    const first = useChatStream(ref('s1'))
    const sending = first.send('q')
    await frames({ type: 'task_init', task_id: 't1', seq: 0, workflow_id: 'w1', run_id: 'r1' })
    await sending
    first.stop()
    messages.mockResolvedValue({ messages: [
      { type: 'message', seq: 1, ts: 't1', role: 'user', content: 'q' },
      { type: 'message', seq: 2, ts: 't2', role: 'assistant', content: 'authoritative final' },
    ], pending_interrupt: null })
    status.mockRejectedValueOnce(new Error('expired'))
    const second = useChatStream(ref('s1'))
    await second.loadHistory()
    expect(second.recovery.value).toEqual({ workflowId: 'w1', runId: 'r1' })
    expect(second.items.value.filter((x) => x.kind === 'message' && x.role === 'assistant').map((x) => x.content)).toEqual(['authoritative final'])
    const third = useChatStream(ref('s1'))
    await third.loadHistory()
    expect(third.recovery.value).toEqual({ workflowId: 'w1', runId: 'r1' })
  })

  it('detaches a stopped task before binding the next task in the same session', async () => {
    const chat = useChatStream(ref('s1'))
    const first = chat.send('first')
    await frames({ type: 'task_init', task_id: 't1', seq: 0 }, { type: 'answer_delta', task_id: 't1', seq: 1, content: 'partial' })
    await first
    chat.stop()
    const second = chat.send('second')
    await frames({ type: 'task_init', task_id: 't2', seq: 0 }, { type: 'answer_final', task_id: 't2', seq: 1, content: 'final' }, { type: 'done', task_id: 't2', seq: 2, status: 'success' })
    await second
    expect(chat.items.value.filter((x) => x.kind === 'message' && x.role === 'assistant').map((x) => x.content)).toEqual(['final'])
    expect(updates).not.toHaveBeenCalledWith('s1', 't1', expect.any(Number))
  })

  it('ignores an in-flight poll result and error after stop or a replacement round', async () => {
    const chat = useChatStream(ref('s1'))
    const first = chat.send('first')
    await frames({ type: 'task_init', task_id: 't1', seq: 0 })
    await first
    let resolveOld!: (value: unknown) => void
    updates.mockImplementationOnce(() => new Promise((resolve) => { resolveOld = resolve }))
    await vi.advanceTimersByTimeAsync(1500)
    chat.stop()
    const second = chat.send('second')
    await frames({ type: 'task_init', task_id: 't2', seq: 0 })
    resolveOld({ events: [{ type: 'answer_final', task_id: 't1', seq: 1, content: 'old' }], status: 'done', next_cursor: 2, replay_state: 'incomplete', replay_incomplete: true, run_id: 'old-run' })
    await Promise.resolve()
    expect(chat.recovery.value).toBeNull()
    expect(chat.items.value.some((x) => x.kind === 'message' && x.role === 'assistant' && x.content === 'old')).toBe(false)
    await frames({ type: 'answer_final', task_id: 't2', seq: 1, content: 'new' }, { type: 'done', task_id: 't2', seq: 2, status: 'success' })
    await second
    expect(chat.items.value.filter((x) => x.kind === 'message' && x.role === 'assistant').map((x) => x.content)).toEqual(['new'])
  })

  it('ignores an old SSE finalizer after the replacement request starts', async () => {
    const chat = useChatStream(ref('s1'))
    let finishOld!: () => void
    sse.mockImplementationOnce(() => new Promise<void>((resolve) => { finishOld = resolve }))
    const first = chat.send('first')
    await frames({ type: 'task_init', task_id: 't1', seq: 0 })
    chat.stop()
    const second = chat.send('second')
    await frames({ type: 'task_init', task_id: 't2', seq: 0 })
    finishOld()
    await first
    expect(chat.streaming.value).toBe(true)
    await vi.advanceTimersByTimeAsync(1500)
    expect(updates).toHaveBeenCalledWith('s1', 't2', 1)
    expect(updates.mock.calls.every((call) => call[1] === 't2')).toBe(true)
    await frames({ type: 'answer_final', task_id: 't2', seq: 1, content: 'new' }, { type: 'done', task_id: 't2', seq: 2, status: 'success' })
    await second
  })

  it('ignores an in-flight poll rejection after stop in the same session', async () => {
    const chat = useChatStream(ref('s1'))
    const sending = chat.send('q')
    await frames({ type: 'task_init', task_id: 't1', seq: 0 })
    await sending
    let rejectPoll!: (error: Error) => void
    updates.mockImplementationOnce(() => new Promise((_resolve, reject) => { rejectPoll = reject }))
    await vi.advanceTimersByTimeAsync(1500)
    chat.stop()
    rejectPoll(new Error('late error'))
    await Promise.resolve()
    expect(chat.recovery.value).toBeNull()
    expect(chat.errorMessage.value).toBeNull()
  })

  it('keeps the root workflow and run paired when child frames precede incomplete recovery', async () => {
    const chat = useChatStream(ref('s1'))
    const sending = chat.send('q')
    await frames(
      { type: 'task_init', task_id: 't1', seq: 0, run_id: 'root', workflow_id: 'root-workflow' },
      { type: 'run_started', task_id: 't1', seq: 1, run_id: 'root', root_run_id: 'root', workflow_id: 'root-workflow' },
      { type: 'run_started', task_id: 't1', seq: 2, run_id: 'child', root_run_id: 'root', workflow_id: 'child-workflow', parent_run_id: 'root' },
      { type: 'done', task_id: 't1', seq: 3, status: 'failed', replay_incomplete: true },
    )
    await sending
    expect(chat.recovery.value).toEqual({ workflowId: 'root-workflow', runId: 'root' })
  })

  it('keeps final authorized history when a restored pending task later reports incomplete replay', async () => {
    const first = useChatStream(ref('s1'))
    const sending = first.send('q')
    await frames({ type: 'task_init', task_id: 't1', seq: 0, run_id: 'root', workflow_id: 'w1' }, { type: 'answer_delta', task_id: 't1', seq: 1, content: 'partial' })
    await sending
    first.stop()
    messages.mockResolvedValue({ messages: [
      { type: 'message', seq: 1, ts: 't1', role: 'user', content: 'q' },
      { type: 'message', seq: 2, ts: 't2', role: 'assistant', content: 'final history' },
    ], pending_interrupt: null })
    const restored = useChatStream(ref('s1'))
    await restored.loadHistory()
    updates.mockResolvedValueOnce({ events: [], status: 'done', next_cursor: 2, replay_state: 'incomplete', replay_incomplete: true, run_id: 'root' })
    await vi.advanceTimersByTimeAsync(1500)
    expect(restored.recovery.value).toEqual({ workflowId: 'w1', runId: 'root' })
    expect(restored.items.value.filter((x) => x.kind === 'message' && x.role === 'assistant').map((x) => x.content)).toEqual(['final history'])
  })

  it('removes a later provisional Answer when history refresh fails during incomplete recovery', async () => {
    messages.mockResolvedValue({ messages: [
      { type: 'message', seq: 1, ts: 'old', role: 'assistant', content: 'previous authoritative answer' },
    ], pending_interrupt: null })
    const chat = useChatStream(ref('s1'))
    await chat.loadHistory()
    const sending = chat.send('new question')
    await frames(
      { type: 'task_init', task_id: 't1', seq: 0, workflow_id: 'w1', run_id: 'r1' },
      { type: 'answer_delta', task_id: 't1', seq: 1, content: 'unconfirmed partial' },
    )
    await sending
    messages.mockRejectedValueOnce(new Error('history unavailable'))
    updates.mockResolvedValueOnce({ events: [], status: 'done', next_cursor: 2, replay_state: 'incomplete', replay_incomplete: true, run_id: 'r1' })
    await vi.advanceTimersByTimeAsync(1500)
    expect(chat.items.value.filter((x) => x.kind === 'message' && x.role === 'assistant').map((x) => x.content)).toEqual(['previous authoritative answer'])
    expect(chat.recovery.value).toEqual({ workflowId: 'w1', runId: 'r1' })
  })

  it('retains a received final Answer once when fallback history predates it', async () => {
    const first = useChatStream(ref('s1'))
    const sending = first.send('q')
    await frames(
      { type: 'task_init', task_id: 't1', seq: 0, workflow_id: 'w1', run_id: 'r1' },
      { type: 'answer_delta', task_id: 't1', seq: 1, content: 'partial' },
    )
    await sending
    first.stop()
    const restored = useChatStream(ref('s1'))
    await restored.loadHistory()
    messages.mockRejectedValueOnce(new Error('history unavailable'))
    updates.mockResolvedValueOnce({ events: [
      { type: 'answer_final', task_id: 't1', seq: 2, content: 'known final' },
    ], status: 'done', next_cursor: 3, replay_state: 'incomplete', replay_incomplete: true, run_id: 'r1' })
    await vi.advanceTimersByTimeAsync(1500)
    expect(restored.items.value.filter((x) => x.kind === 'message' && x.role === 'assistant').map((x) => x.content)).toEqual(['known final'])
    expect(restored.recovery.value).toEqual({ workflowId: 'w1', runId: 'r1' })
  })

  it('keeps nested authorized history independent from later live item mutation', async () => {
    messages.mockResolvedValue({ messages: [
      { type: 'message', seq: 1, ts: 'old', role: 'assistant', content: 'original', source: 'writer' },
      { type: 'tool_call', seq: 2, ts: 'old', name: 'lookup', content: 'original tool', source: 'writer' },
    ], pending_interrupt: null })
    sessionStorage.setItem('chat:task:s1', 'legacy-task')
    const chat = useChatStream(ref('s1'))
    await chat.loadHistory()
    const row = chat.items.value[0]
    if (row.kind === 'subagent_run') {
      row.content = 'mutated live row'
      row.toolCalls[0].content = 'mutated nested tool'
    }
    messages.mockRejectedValueOnce(new Error('history unavailable'))
    updates.mockResolvedValueOnce({ events: [], status: 'done', next_cursor: 1, replay_state: 'incomplete', replay_incomplete: true })
    await vi.advanceTimersByTimeAsync(1500)
    expect(chat.items.value[0]).toMatchObject({
      kind: 'subagent_run', content: 'original', toolCalls: [{ name: 'lookup', content: 'original tool' }],
    })
  })

  it('does not duplicate a received final already present in authorized history', async () => {
    const first = useChatStream(ref('s1'))
    const sending = first.send('q')
    await frames({ type: 'task_init', task_id: 't1', seq: 0, workflow_id: 'w1', run_id: 'r1' }, { type: 'answer_delta', task_id: 't1', seq: 1, content: 'partial' })
    await sending
    first.stop()
    messages.mockResolvedValue({ messages: [
      { type: 'message', seq: 1, ts: 't1', role: 'user', content: 'q' },
      { type: 'message', seq: 2, ts: 't2', role: 'assistant', content: 'known final' },
    ], pending_interrupt: null })
    const restored = useChatStream(ref('s1'))
    await restored.loadHistory()
    messages.mockRejectedValueOnce(new Error('history unavailable'))
    updates.mockResolvedValueOnce({ events: [{ type: 'answer_final', task_id: 't1', seq: 2, content: 'known final' }], status: 'done', next_cursor: 3, replay_state: 'incomplete', replay_incomplete: true, run_id: 'r1' })
    await vi.advanceTimersByTimeAsync(1500)
    expect(restored.items.value.filter((x) => x.kind === 'message' && x.role === 'assistant').map((x) => x.content)).toEqual(['known final'])
  })

  it('replaces a stale current-turn history reply with the received final', async () => {
    const first = useChatStream(ref('s1'))
    const sending = first.send('q')
    await frames({ type: 'task_init', task_id: 't1', seq: 0, workflow_id: 'w1', run_id: 'r1' }, { type: 'answer_delta', task_id: 't1', seq: 1, content: 'partial' })
    await sending
    first.stop()
    messages.mockResolvedValue({ messages: [
      { type: 'message', seq: 1, ts: 't1', role: 'user', content: 'q' },
      { type: 'message', seq: 2, ts: 't2', role: 'assistant', content: 'older projection' },
    ], pending_interrupt: null })
    const restored = useChatStream(ref('s1'))
    await restored.loadHistory()
    messages.mockRejectedValueOnce(new Error('history unavailable'))
    updates.mockResolvedValueOnce({ events: [{ type: 'answer_final', task_id: 't1', seq: 2, content: 'known final' }], status: 'done', next_cursor: 3, replay_state: 'incomplete', replay_incomplete: true, run_id: 'r1' })
    await vi.advanceTimersByTimeAsync(1500)
    expect(restored.items.value.filter((x) => x.kind === 'message' && x.role === 'assistant').map((x) => x.content)).toEqual(['known final'])
  })

  it('keeps a new final even when its text matches an earlier turn', async () => {
    messages.mockResolvedValue({ messages: [
      { type: 'message', seq: 1, ts: 'old', role: 'user', content: 'old question' },
      { type: 'message', seq: 2, ts: 'old', role: 'assistant', content: 'same answer' },
    ], pending_interrupt: null })
    const chat = useChatStream(ref('s1'))
    await chat.loadHistory()
    const sending = chat.send('new question')
    await frames({ type: 'task_init', task_id: 't1', seq: 0, workflow_id: 'w1', run_id: 'r1' }, { type: 'answer_delta', task_id: 't1', seq: 1, content: 'partial' })
    await sending
    messages.mockRejectedValueOnce(new Error('history unavailable'))
    updates.mockResolvedValueOnce({ events: [{ type: 'answer_final', task_id: 't1', seq: 2, content: 'same answer' }], status: 'done', next_cursor: 3, replay_state: 'incomplete', replay_incomplete: true, run_id: 'r1' })
    await vi.advanceTimersByTimeAsync(1500)
    expect(chat.items.value.filter((x) => x.kind === 'message' && x.role === 'assistant').map((x) => x.content)).toEqual(['same answer', 'same answer'])
  })

  it('ignores a rejected old poll after stop and an A to B to A session switch', async () => {
    const session = ref('A')
    const chat = useChatStream(session)
    const first = chat.send('first')
    await frames({ type: 'task_init', task_id: 't1', seq: 0 })
    await first
    let rejectOld!: (error: Error) => void
    updates.mockImplementationOnce(() => new Promise((_resolve, reject) => { rejectOld = reject }))
    await vi.advanceTimersByTimeAsync(1500)
    session.value = 'B'
    await nextTick()
    session.value = 'A'
    await nextTick()
    rejectOld(new Error('old poll failed'))
    await Promise.resolve()
    expect(chat.recovery.value).toBeNull()
    expect(chat.errorMessage.value).toBeNull()
    chat.stop()
  })

  it('does not overlap update reads while the previous poll is unresolved', async () => {
    const chat = useChatStream(ref('s1'))
    const sending = chat.send('q')
    await frames({ type: 'task_init', task_id: 't1', seq: 0 })
    await sending
    let resolvePoll!: (value: unknown) => void
    updates.mockImplementationOnce(() => new Promise((resolve) => { resolvePoll = resolve }))
    await vi.advanceTimersByTimeAsync(1500)
    await vi.advanceTimersByTimeAsync(3000)
    expect(updates).toHaveBeenCalledTimes(1)
    resolvePoll({ events: [], status: 'running', next_cursor: 1, replay_state: 'pending', replay_incomplete: false })
    await Promise.resolve()
    chat.stop()
  })

  it('ignores old history after the session changes A to B to A', async () => {
    const session = ref('A')
    let resolveOld!: (value: unknown) => void
    messages.mockImplementationOnce(() => new Promise((resolve) => { resolveOld = resolve }))
    messages.mockResolvedValue({ messages: [{ type: 'message', seq: 1, ts: 'now', role: 'assistant', content: 'current A' }], pending_interrupt: null })
    const chat = useChatStream(session)
    const oldLoad = chat.loadHistory()
    session.value = 'B'
    await nextTick()
    session.value = 'A'
    await nextTick()
    await Promise.resolve()
    resolveOld({ messages: [{ type: 'message', seq: 1, ts: 'old', role: 'assistant', content: 'old A' }], pending_interrupt: null })
    await oldLoad
    expect(chat.items.value.filter((x) => x.kind === 'message' && x.role === 'assistant').map((x) => x.content)).toEqual(['current A'])
  })

  it('keeps the previous reply when an approval continuation receives a new Answer', async () => {
    const chat = useChatStream(ref('s1'))
    const first = chat.send('q')
    await frames({ type: 'message', content: 'earlier', source: 'coordinator' }, { type: 'done' })
    await first
    const second = chat.submitDecisions([true])
    await frames(
      { type: 'task_init', task_id: 't2', seq: 0 },
      { type: 'answer_final', task_id: 't2', seq: 1, content: 'later' },
      { type: 'done', task_id: 't2', seq: 2, status: 'success' },
    )
    await second
    expect(chat.items.value.filter((x) => x.kind === 'message' && x.role === 'assistant').map((x) => x.content)).toEqual(['earlier', 'later'])
  })

  it('continues a previously stored legacy task ID from the start of replay', async () => {
    sessionStorage.setItem('chat:task:s1', 'legacy-task')
    const chat = useChatStream(ref('s1'))
    await chat.loadHistory()
    expect(chat.streaming.value).toBe(true)
    await vi.advanceTimersByTimeAsync(1500)
    expect(updates).toHaveBeenCalledWith('s1', 'legacy-task', 0)
    chat.stop()
  })
})

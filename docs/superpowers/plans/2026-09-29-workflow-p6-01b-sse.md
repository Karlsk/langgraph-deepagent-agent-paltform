# Workflow P6-01B SSE Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Execution status (2026-09-30):** User separately approved this plan. Tasks 1–8, per-task independent reviews, the whole-change review and its single consolidated fix/scoped re-review are complete. Seven technical verification dimensions PASS at `b8dee89`; final document consistency/acceptance is recorded in the [verification report](../../changelog/workflow-reimp/evidence/p6-01b/verification-report.md). Original step checklists below preserve the approved plan; actual execution/evidence is in the dated outcome and persistent ledger, including missing historical raw-output limits. P6-02/03 remain unimplemented.

**Goal:** Deliver per-node workflow progress and a separate authoritative Answer in chat, plus task SSE and a live v2 canvas, with one execution, bounded live delivery, short Valkey replay, and faithful audit fallback.

**Architecture:** Keep the synchronous registry and frozen recorder/port signatures. A run-scoped engine sink emits paired execution events; the host projects them through a thread-to-async bridge into SSE and Valkey. Chat and task share the buffer/replay rules but retain their own authorization and final result semantics. The v2 editor projects the same execution identity onto its existing canvas.

**Tech Stack:** Python ≥3.13 (per `pyproject.toml`), LangGraph 1.x, FastAPI, SQLModel/PostgreSQL, `redis.asyncio` against Valkey, Pydantic v2, Vue 3, TypeScript, Vitest.

**Spec:** [Spec-P6-01B](../../changelog/workflow-reimp/spec-p6-01b-sse.md) · [approved design](../specs/2026-09-29-workflow-p6-01b-sse-design.md) · [CONTRACT-v2 v2.6.1](../../changelog/workflow-reimp/CONTRACT-v2.md) §4.12/§4.16/§13.

## Global Constraints

- Implement only TC-P6-01B-01..06; P6-02/03 and P7/P8 business semantics are out of scope. P6-01A is the frontend base.
- Preserve `WorkflowRegistry.execute_workflow`, `EventSink.emit`, `NodeDeps`, `RunRecorder`, and `RunContext` signatures, registry audit order, and the engine's no-`app.core` dependency rule. `NodeMeta`/`RunEvent` gain only the approved defaulted tail fields.
- Chat enhancement requires a published, pinned workflow App with `features.streaming=true`; explicit task stream executes the selected current definition once. Deepagents and non-streaming workflows retain their established frames.
- Per-node process outputs/errors use the existing audit sanitization and 10,000-character limit; task final business outputs remain complete. Final chat Answer comes from `RunResult.output.answer`.
- Cache initialization failure before execution is HTTP 503. Midrun cache failure never changes business run status; replay may be incomplete. Initial safety TTL is 3600 seconds, renewal every 60 seconds, completion TTL 300 seconds.
- No real external network or LLM in tests. All imports at file top; structured logging and rate limiting follow AGENTS.md. Every task uses RED→GREEN→REFACTOR, `uv run pytest -m unit`, `make lint`, `make typecheck`; relevant frontend tasks also run Vitest, type-check, and build. New code coverage ≥80% at final acceptance.
- Work on the user's chosen current branch. Implement each task with a fresh subagent and independent contract/quality review before the next task; no push, merge, deployment, or unapproved history reset.
- Before each commit inspect `git status --short` and `git diff --cached`; stage only files owned by that task, including any reviewed test changes. Never sweep unrelated user files into a commit.

## Review Focus

1. **Ambiguous Valkey acknowledgment:** RPUSH may commit and then time out. Task 3 tests stable `(task_id, seq)` identity, no duplicate replay, and no false `complete` from another process after both append and gap-marker writes fail.
2. **Slow or disconnected client:** Task 3 tests queue overflow and disconnect before the first response iteration; execution proceeds once, missing middle seq is detected, and an undeliverable `done` is never claimed as received.
3. **Outer chat failure after inner success:** Task 5 tests successful workflow audit followed by awaited checkpoint failure: `run_finished=success`, `done=failed`, no `answer_final`.
4. **Provider metadata chunks and retries:** Task 2 tests empty/usage-only chunks, one real text chunk, two real text chunks, attempt reset, and no fabricated invoke tokenization.
5. **Authorization on replay:** Tasks 4–5 test another user's task_id/session/workflow mismatch as 404; an ID or root_run_id alone never grants access to process or audit data.

---

## File Map and Task Dependencies

| Unit | Files and single responsibility | Depends on |
| --- | --- | --- |
| Engine event boundary | `app/workflow/ports.py`, `_audit.py`, new `_events.py`, `nodes/base.py`, `nodes/loop_node.py`, `registry.py`, host `db_run_recorder.py` | P6 EXP and frozen contract |
| True Answer stream | new `app/workflow/answer_stream.py`, `nodes/llm_node.py`, `registry.py` | Engine event boundary |
| Host buffer and bridge | `app/core/cache.py`, `app/services/agents/task_buffer.py`, new `stream_bridge.py`, `app/schemas/chat.py` | Engine event boundary |
| Task API | `app/services/agents/workflow_bridge.py`, `app/workflow/api.py`, `app/core/config.py` | Engine events + host buffer |
| Chat API | `app/services/agents/chatflow_graph.py`, `chat_service.py`, `runtime.py`, `app/api/v1/chat.py` | True Answer stream + host buffer |
| Frontend projection | `agent-web/src/types/index.ts`, chat API/composable/views, workflow API/execute dialog/overlay/designer | Task and chat frames |
| Acceptance | tests and `docs/changelog/workflow-reimp/evidence/p6-01b/` | All product tasks |

### Task 1: Paired engine events and audit identity (TC-P6-01B-01)

**Files:** Create `app/workflow/_events.py`, `tests/unit/workflow/test_sse_run_events.py`. Modify `app/workflow/ports.py`, `_audit.py`, `nodes/base.py`, `nodes/loop_node.py`, `registry.py`, `app/services/workflow/db_run_recorder.py`; extend existing loop/subflow tests only where the new behavior crosses them.

**Interfaces:** `use_run_event_sink(sink: EventSink) -> ContextManager[None]` binds and resets a run-scoped ContextVar; `emit_run_event(event: RunEvent) -> None` calls the sink best-effort. `NodeMeta.execution_id` and `RunEvent` tail fields match CONTRACT §4.12 verbatim. Registry public signatures do not change. Host recorder saves `meta.execution_id` in the existing JSON column.

- [ ] **Step 1: RED.** Add behavior tests `test_run_events_follow_recorder_calls`, `test_repeated_node_and_loop_activation_ids_pair`, `test_fanout_subrun_and_overlap_isolation`, and `test_sink_or_recorder_error_does_not_change_result`. Assert exact start/finish identity, run/parent/root fields, actual completion order, one sink per overlapping root, sink-only execution without a recorder, static injected `NodeDeps.event_sink` on direct/CLI runs, and persisted `meta.execution_id`.
- [ ] **Step 2: Verify RED.** Run `uv run pytest -m unit tests/unit/workflow/test_sse_run_events.py -q`; expect missing event/identity assertions to fail against current code.
- [ ] **Step 3: GREEN.** Add the defaulted fields and scoped emitter; emit after the matching best-effort recorder calls in registry/BaseNode/_LoopAudit, or at the corresponding boundary when no recorder is injected. Generate one execution ID per actual activation and reuse it at finish/drain. A request-scoped sink takes precedence over the static injected `NodeDeps.event_sink` used by direct/CLI calls; never mutate the latter on shared compiled nodes. Persist the ID in existing `meta` without a migration.
- [ ] **Step 4: Verify and refactor.** Run focused tests, `uv run pytest -m unit`, `make lint`, `make typecheck`. Reviewer checks CONTRACT §4.12, audit order, context reset, P3/P8 boundary, and no engine→core import.
- [ ] **Step 5: Commit.** `git add app/workflow app/services/workflow/db_run_recorder.py tests/unit/workflow && git commit -m "feat(workflow): emit scoped execution events"`.

### Task 2: Conservative true Answer tokens (TC-P6-01B-04 engine part)

**Files:** Create `app/workflow/answer_stream.py`, `tests/unit/workflow/test_answer_stream_policy.py`; modify `app/workflow/nodes/llm_node.py`, `app/workflow/registry.py`, relevant LLM callback tests.

**Interfaces:** `answer_stream_source(definition: WorkflowDefinition) -> str | None` returns only the uniquely provable outer terminal `llm` key or `None`. A private run-scoped policy ties that key to the root `run_id`; `LLMNode` emits `answer_delta`/`answer_reset` through Task 1's `emit_run_event`, with attempt and execution identity. The public `execute_workflow` and `LLMNode.execute` signatures stay frozen.

- [ ] **Step 1: RED.** Test direct unique terminal LLM, `outputs.answer`, branch/loop/parallel/postprocessor/subflow, and duplicate node key in a child. Test provider stream `[empty, usage, "abc"]` yields no delta; `["a", empty, "b"]` yields genuine deltas; retry after partial text sends reset before the next attempt; final failure clears partial text. Assert callback still traces once and `RunResult.output.answer` is unchanged.
- [ ] **Step 2: Verify RED.** Run `uv run pytest -m unit tests/unit/workflow/test_answer_stream_policy.py -q`; expect policy/token tests to fail.
- [ ] **Step 3: GREEN.** Implement static proof and bind the root policy per call. In the selected LLM invocation use the provider's `.stream()` iterator, count only nonempty display text fragments, hold the first until a second arrives, preserve usage and tenacity semantics, and emit reset on retry/failure. Keep all other LLM calls on `.invoke()`; never split a completed invoke string into fake tokens.
- [ ] **Step 4: Verify and refactor.** Run focused LLM tests, all unit tests, lint, typecheck. Reviewer checks no duplicate callback token source, isolated nested/concurrent runs, valid Answer fallback, and Langfuse correlation.
- [ ] **Step 5: Commit.** `git add app/workflow tests/unit/workflow && git commit -m "feat(workflow): stream provable answer tokens"`.

### Task 3: Strict Valkey replay and bounded live bridge (TC-P6-01B-02)

**Files:** Create `app/services/agents/stream_bridge.py`, `tests/unit/agents/test_stream_bridge.py`, `tests/unit/agents/test_task_buffer_replay.py`; modify `app/core/cache.py`, `app/services/agents/task_buffer.py`, `app/schemas/chat.py`. Keep existing memory-search cache's best-effort behavior.

**Interfaces:** `RunEventBridge.emit(event: RunEvent) -> None` is the Task 1 sink and schedules host projection without blocking sync workers. Extend task_buffer with `begin_stream_task(task: StreamTaskInit) -> None`, `append_stream_event(task_id: str, event: dict[str, Any]) -> bool`, `finish_stream_task(task_id: str, done: dict[str, Any], *, complete: bool) -> None`, and `read_stream_task(task_id: str, cursor: int) -> StreamTaskSnapshot`. `StreamTaskInit` is a dataclass with `task_id: str`, `owner_id: int`, `session_id: str | None`, `workflow_id: str | None`, `run_id: str | None`, `workflow_version: int | None`; `StreamTaskSnapshot` has `events: list[dict[str, Any]]`, `status: str`, `next_cursor: int`, `replay_state: Literal['pending','complete','incomplete']`, `replay_incomplete: bool`, `run_id: str | None`. Keep existing deepagents callers compatible. A private strict Valkey transaction boundary, separate from best-effort ordinary cache calls, atomically initializes hash/list/TTL and atomically appends final done/complete/TTL.

- [ ] **Step 1: RED.** Test missing/uninitialized client and failed initial transaction cause explicit failure; RPUSH committed then acknowledgment lost preserves seq and never falsely completes; both append and gap-marker writes fail, Valkey recovers, another reader sees pending/incomplete rather than complete. Test 3600-second initial TTL, 60-second renewal/heartbeat, 300-second finish TTL, first-frame-before-disconnect, two concurrent tasks, bounded queue overflow, middle seq gap, and transport loss with cache loss. Existing deepagents frame and status tests must remain valid.
- [ ] **Step 2: Verify RED.** Run `uv run pytest -m unit tests/unit/agents/test_stream_bridge.py tests/unit/agents/test_task_buffer_replay.py -q`; expect strictness/replay assertions to fail.
- [ ] **Step 3: GREEN.** Start each task with confirmed task_init seq 0 before launching its detached pump. Allocate `(task_id, seq)` before append; after first append failure/uncertainty set a sticky gap flag and stop subsequent writes, while online frames continue with their original seq. Only a confirmed prefix plus atomically saved done/complete can report complete. Project node outputs/error with the same `db_run_recorder._sanitize(..., max_len=10_000)` rule; never expose raw engine payloads. Both cross-thread handoff and live-client queues are finite; overflow marks replay incomplete or closes the slow connection, never blocks the run or claims the client got done. In-memory fallback uses equivalent atomicity under a lock within one process.
- [ ] **Step 4: Verify and refactor.** Run focused tests, all unit tests, lint, typecheck. Reviewer checks transaction ambiguity, cross-process read-side fail-closed behavior, TTL expiry, secret redaction, no unbounded live queue, and no Valkey-to-Redis replacement.
- [ ] **Step 5: Commit.** `git add app/core/cache.py app/services/agents app/schemas/chat.py tests/unit/agents && git commit -m "feat(agents): add strict SSE replay buffer"`.

### Task 4: Task stream API and selected snapshot (TC-P6-01B-03)

**Files:** Modify `app/services/agents/workflow_bridge.py`, `app/workflow/api.py`, `app/core/config.py`; create `tests/unit/workflow/test_api_task_stream.py`, `tests/integration/workflow/test_p6_task_stream.py`. Use Task 3's buffer/bridge rather than making a second task cache.

**Interfaces:** Private `PreparedWorkflowRun` holds detached selected root, pinned descendants and normalized payload. `_prepare_current_workflow(session: Session, registry: WorkflowRegistry, workflow_id: str, preflight: Callable[[WorkflowDefinition], dict[str, Any]]) -> PreparedWorkflowRun` selects and validates under the current same-ID lock; `_execute_prepared_workflow(prepared: PreparedWorkflowRun, registry: WorkflowRegistry, run_ctx: RunContext) -> RunResult` executes that exact snapshot once without a DB session. Existing `_execute_current_workflow_details` reuses these helpers. New routes are `POST /workflows/{workflow_id}/tasks/stream` and `GET /workflows/{workflow_id}/tasks/updates`; their request/error/response shapes are CONTRACT §4.16.

- [ ] **Step 1: RED.** Add API tests for 401/403/404/409/422/503 **before** StreamingResponse and zero run rows, independent rate-limit keys, creator/admin read and wrong workflow/task 404, negative cursor 422, unavailable buffer 503. Add a PUT-between-prepare-and-execute test proving one run of the original selected version/pin closure, and task_result outputs exactly matching `/tasks` without audit truncation. Test disconnect and later authorized replay/audit.
- [ ] **Step 2: Verify RED.** Run `uv run pytest -m unit tests/unit/workflow/test_api_task_stream.py -q`; expect route/preparation tests to fail.
- [ ] **Step 3: GREEN.** Split existing preflight from execution without changing `/tasks` behavior. Preallocate run_id/version, complete strict Valkey task initialization, start detached pump, and only then return no-buffering SSE response. Use FastAPI DI, async worker adaptation for sync DB/registry calls, authorized updates, and a separate limiter config key for each route. Task stream emits root/child node events plus terminal task_result or error/done once.
- [ ] **Step 4: Verify and refactor.** Run focused unit and isolated PostgreSQL integration, all unit tests, lint, typecheck. Reviewer checks concurrent PUT, P3 audit authorization, 4xx/503 timing, no duplicate run, and unchanged `/tasks` JSON contract.
- [ ] **Step 5: Commit.** `git add app/services/agents/workflow_bridge.py app/workflow/api.py app/core/config.py tests/unit/workflow/test_api_task_stream.py tests/integration/workflow/test_p6_task_stream.py && git commit -m "feat(workflow): stream task execution progress"`.

### Task 5: Chat stream parity and checkpoint outcome (TC-P6-01B-04 host part)

**Files:** Modify `app/services/agents/chatflow_graph.py`, `chat_service.py`, `runtime.py`, `app/api/v1/chat.py`, `app/schemas/chat.py`; create `tests/unit/agents/test_chat_workflow_sse.py`, `tests/integration/agents/test_chat_workflow_sse_checkpoint.py`; extend existing chat route tests.

**Interfaces:** Both `/chat/stream` and `/chat/stream_async` use Task 3's task buffer and bridge and share one workflow frame projector. The wrapper invokes its pinned chat definition once and returns the authoritative Answer only after awaited outer processing succeeds. `run_finished.status` reports workflow business status; `done.status` reports request delivery status, with optional known `workflow_status`.

- [ ] **Step 1: RED.** Test workflow `features.streaming=true` per-node chunks, llm/tools display kind, true answer_delta plus one replacing answer_final, disabled streaming and deepagents compatibility, async-entry updates parity, and unknown process chunk rejection rather than message fallback. Test inner successful run followed by awaited checkpoint/projection failure produces success audit plus failed done, reset/error and no answer_final. Test disconnect before first response iteration, detached completion and exactly one checkpointer history entry in isolated PostgreSQL.
- [ ] **Step 2: Verify RED.** Run `uv run pytest -m unit tests/unit/agents/test_chat_workflow_sse.py -q`; expect frame/outcome tests to fail.
- [ ] **Step 3: GREEN.** Move chat startup/preflight and strict task_init ahead of response generation; share a detached pump between sync SSE and async task-start paths. Bind Task 1's sink only for the selected pinned workflow call; keep registry instance immutable. Project node and Answer frames separately, hold answer_final until outer awaited processing succeeds, preserve existing tracing/history and session ownership, and remove `_process_chunk`'s unsafe unknown→message fallback for workflow process chunks.
- [ ] **Step 4: Verify and refactor.** Run focused tests, isolated PostgreSQL checkpointer test, all unit tests, lint, typecheck. Reviewer checks P5 pin, true Answer equality, double failure status, read permissions, Langfuse tracing, and deepagents regressions.
- [ ] **Step 5: Commit.** `git add app/services/agents app/api/v1/chat.py app/schemas/chat.py tests/unit/agents tests/integration/agents && git commit -m "feat(agents): expose workflow chat process and answer"`.

### Task 6: Chat process reducer and cursor recovery (TC-P6-01B-05 chat part)

**Files:** Modify `agent-web/src/types/index.ts`, `src/api/chat.ts`, `src/composables/useChatStream.ts`, `src/views/chat/ChatSessionView.vue`, `src/views/chat/ChatMessageList.vue`; create `agent-web/tests/composables/workflow-chat-stream.spec.ts`, extend `agent-web/tests/components/chat-message-list.spec.ts`.

**Interfaces:** `StreamEvent` TypeScript union gains frozen frame fields; the chat reducer stores per-execution process records keyed by `(run_id, execution_id)`, provisional answer text, and task-local last **contiguous** displayed seq. Existing deepagents reducer and L2 history projection remain available. `fetchTaskUpdates` exposes replay_state/replay_incomplete from Task 5.

- [ ] **Step 1: RED.** Test node_started→node_finished update without duplicate process rows, actual finish order and llm/tools label, sanitized output display, Answer delta reset/final replacement, 10→12 gap held until 11 replay, ambiguous cached duplicate dedupe, replay incomplete → audit link, and deepagents message/tool_call/interrupt/history rendering unchanged.
- [ ] **Step 2: Verify RED.** Run `cd agent-web && npm test -- tests/composables/workflow-chat-stream.spec.ts tests/components/chat-message-list.spec.ts`; expect new process/cursor assertions to fail.
- [ ] **Step 3: GREEN.** Add a workflow process area without appending node outputs to assistant reply. Persist task ID and contiguous cursor together for refresh; poll updates from the first missing seq. A pending replay state cannot be shown as complete; expired/incomplete replay offers authorized run audit, never resends the user prompt automatically.
- [ ] **Step 4: Verify and refactor.** Run focused Vitest, full `npm test`, `npm run type-check`, `npm run build`. Reviewer checks session switching, source/deepagents behavior, duplicate final reply prevention, and no HTML injection via node outputs.
- [ ] **Step 5: Commit.** `git add agent-web/src/types agent-web/src/api/chat.ts agent-web/src/composables/useChatStream.ts agent-web/src/views/chat agent-web/tests && git commit -m "feat(web): show workflow chat process and answer"`.

### Task 7: Live task canvas and final result (TC-P6-01B-05 task part)

**Files:** Modify `agent-web/src/api/workflow.ts`, `src/views/workflow/WorkflowExecuteDialog.vue`, `src/views/workflow/WorkflowActionsV2.vue`, `src/views/workflow/WorkflowDesignerView.vue`, `src/views/workflow/canvas/WorkflowRunOverlay.vue`, `src/workflow/v2RunOverlay.ts`; create `agent-web/tests/workflow/v2-task-stream.spec.ts`, extend overlay/view tests.

**Interfaces:** `streamTask(id: string, inputs: Record<string, unknown>, onFrame: (event: StreamEvent) => void): Promise<void>` follows `src/utils/sse.ts`; `fetchTaskStreamUpdates(id: string, taskId: string, cursor: number): Promise<TaskStreamUpdatesResponse>` uses the authorized task updates route. `projectLiveInstance(event: StreamEvent): CanvasExecution | null` uses stable `node.key` for canvas location and `run_id + execution_id` for runtime identity. Completed audit projection remains independently readable.

- [ ] **Step 1: RED.** Test v2 task launch uses `/tasks/stream`, prestream field issues appear in existing form, node started/finished live state and result projection, repeated loop/parallel/subflow instances not conflated, final full business outputs and run-tree link, disconnect→authorized replay without rerun, and 10→12 gap/expired buffer fallback. Existing completed audit overlay tests must still pass.
- [ ] **Step 2: Verify RED.** Run `cd agent-web && npm test -- tests/workflow/v2-task-stream.spec.ts tests/workflow/v2-run-overlay.spec.ts`; expect live-stream assertions to fail.
- [ ] **Step 3: GREEN.** Attach task SSE to P6-01A's execute form and canvas, reuse a single event cursor/reducer policy, show status/duration/sanitized node result per execution, and show `task_result.outputs` without audit truncation. Keep the existing completed audit path and no-loss v2 editor save behavior intact.
- [ ] **Step 4: Verify and refactor.** Run focused Vitest, full frontend tests, type-check, build. Reviewer checks route calls via shared request/SSE utilities, stable node key mapping, cleanup on view change, and result/audit separation.
- [ ] **Step 5: Commit.** `git add agent-web/src/api/workflow.ts agent-web/src/views/workflow agent-web/src/workflow/v2RunOverlay.ts agent-web/tests && git commit -m "feat(web): display live workflow task runs"`.

### Task 8: Product-chain verification and document closure (TC-P6-01B-06)

**Files:** Create/extend `tests/integration/workflow/test_p6_sse_product_chain.py`, `agent-web/tests/views/workflow-p6-sse-cross-path.spec.ts`, `docs/changelog/workflow-reimp/evidence/p6-01b/verification-report.md`; update `spec-p6-01b-sse.md`, `p6-progress.md`, `spec-p6-streaming-debug-snippet.md`, `README.md`, and CONTRACT §13 status only after evidence supports it.

**Interfaces:** No new product contract. Deliver a task-to-code/test/evidence matrix for TC-P6-01B-01..06 and leave P6-02/03 explicitly open.

- [ ] **Step 1: Cross-path RED where needed.** Run a real registry-compiled serial/fan-out/loop/subflow graph with two overlapping roots, fake LLM, strict Valkey fault stand-ins, and isolated PostgreSQL checkpointer. Add tests only for uncovered behavior found in this product chain; record RED before fixing. Include prestream 4xx/503, one-run guarantee, attempt reset, ambiguous append, partial replay, and final audit rights.
- [ ] **Step 2: Fix and verify.** Apply focused TDD to product-chain failures. Run `uv run pytest -m unit`, relevant `uv run pytest -m integration tests/integration/workflow tests/integration/agents`, `make lint`, `make typecheck`, frontend `npm test`, `npm run type-check`, `npm run build`, and backend/frontend coverage; require ≥80% for added code. Save commands, exit codes and logs in `docs/changelog/workflow-reimp/evidence/p6-01b/` before any temporary environment cleanup.
- [ ] **Step 3: Whole-change review and acceptance.** Independent reviewer checks the full diff against CONTRACT/spec and the five Review Focus cases. After important fixes, run targeted review/tests again. Hand the same snapshot and persistent evidence to `rdp-verification` for seven-dimension acceptance; do not call the stage complete on task-level tests alone.
- [ ] **Step 4: Close documents to actual evidence.** Update spec DoD, P6 progress/navigation, CONTRACT change log, and verification report only for passed behavior. Preserve the EXP as feasibility evidence, not final acceptance; leave P6-02/03 separate and unimplemented.
- [ ] **Step 5: Commit.** `git add tests agent-web/tests docs/changelog/workflow-reimp docs/superpowers/plans/2026-09-29-workflow-p6-01b-sse.md && git commit -m "docs(workflow): close P6-01B acceptance"`. No push/merge/deploy; branch handoff happens only after formal verification.

## Execution Gate

At proposal time this plan required separate user confirmation before Tasks 1–8. The user subsequently confirmed it and execution followed the selected **subagent-driven, task-by-task implementation with independent reviews** on the current branch. Final acceptance/document closure is controlled by the report; no push, merge or deployment is authorized by this plan or its verification.

## Execution outcome — 2026-09-30

| Plan task | Implementation and review outcome | Durable evidence |
| --- | --- | --- |
| 1 Paired events/audit identity | Implemented; task review and scoped correction accepted | [Task histories and manifests](../../changelog/workflow-reimp/evidence/p6-01b/history/manifest.txt) |
| 2 True Answer tokens | Implemented; genuine usage/reset/fallback behavior and correction accepted | Same history; [final fix](../../changelog/workflow-reimp/evidence/p6-01b/final-fix/report.md) preserves disabled/no-sink invoke compatibility |
| 3 Strict Valkey/bridge | Implemented; ambiguous acknowledgment, immutable identity and completion proof accepted | Task history; final unit/adapter evidence |
| 4 Task API/snapshot | Implemented; prestream guards, selected pin closure and full result accepted | Task history; current unit/applicable PG |
| 5 Chat/checkpointer | Implemented; outer versus business status, detached execution accepted | Task history; [Task8](../../changelog/workflow-reimp/evidence/p6-01b/task-8/task-8-report.md) and final PG |
| 6 Chat UI | Implemented; history/Answer/generation fixes accepted | History; final full907 + affected19/type/build |
| 7 Task canvas | Implemented; actual backend initial-frame restoration fixed and independently verified | [Final scoped review](../../changelog/workflow-reimp/evidence/p6-01b/reviews/final-rereview.md) |
| 8 Product-chain and closure | Hardening, whole review, single final fix/scoped review and seven technical dimensions complete; final document-check status is in report | [Seven-dimension report and TC/DoD matrix](../../changelog/workflow-reimp/evidence/p6-01b/verification-report.md) |

Final gates:3168 backend unit,9 current affected real-PG,119 strict ResourceWarning tests,907 frontend product-source tests plus final19 fixture-loader verification,type/build/lint/pyright/compile PASS. Added executable coverage877/927 backend94.61%,634/656 frontend96.65%. Historical broad integration exit1(390pass/one watchdog failure) remains; current affected replacement and unchanged-source applicability are explicit.325 SQLite warnings are not all proven baseline. Historical raw RED/network/credential-output limits remain recorded; no production Valkey/LLM/platform claim.

The controller preserves [engineering rulings and costs](../../changelog/workflow-reimp/evidence/p6-01b/reviews/rulings.md) and all required records before cleaning this plan's scratch workspace. The technical seven-dimension result precedes status/navigation closure; the same verifier performs the final bounded document check without repeating unchanged suites. P6-02/03 each require their own clarification, frozen spec and separately approved plan.

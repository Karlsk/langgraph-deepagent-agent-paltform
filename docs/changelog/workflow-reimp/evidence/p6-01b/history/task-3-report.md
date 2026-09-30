# Task 3 implementation report

Status: COMPLETE (Task 3 only; route/chat pump integration remains Tasks 4/5).

Commit: `9d1b087` — `feat(agents): add strict SSE replay buffer` (six task-owned files only). Normal git staging hit the read-only `.git` sandbox; precise elevated staging and commit were approved and succeeded.

## Scope and governing decisions

Read Task 3 brief first, repository AGENTS.md, CONTRACT-v2 §4.16, spec-p6-01b-sse §2.2–2.3, approved design buffer/bridge sections, superpowers:test-driven-development and writing-good-tests.md. Used verification-before-completion before final completion claims. No subagents, worktree, push, merge, deployment, frontend, P6-02/03 or Task 4/5 changes.

Task 1/2 RunEvent fields, scoped sink, Answer source/attempt semantics and frozen engine signatures remain unchanged. Existing memory-search cache and legacy deepagents task helpers retain their best-effort behavior. Explicit memory instances are single-process development/test stand-ins only; deployment routes must require the Valkey backend and successful initialization (503 before starting a pump otherwise).

## Files

- `app/core/cache.py`: separate private strict transaction boundary. Valkey uses WATCH/MULTI/EXEC; init/finish and paired TTLs are atomic. No command failures are swallowed. WATCH guards expiry and prefix length without fetching the whole replay for each append. Memory uses an asyncio lock and equivalent atomic mutation. Close clears the client so later strict access fails.
- `app/services/agents/task_buffer.py`: frozen init/snapshot dataclasses; strict begin/append/finish/read; strict ownership metadata getter; sticky producer uncertainty; initial seq 0; pre-append sequence allocation; 3600-second safety TTL, 60-second heartbeat, 300-second finished TTL; shared-data-only completion proof verification.
- `app/services/agents/stream_bridge.py`: bounded handoff and client queues, at most one scheduled wake callback, audit-compatible projection/sanitization, independent worker/heartbeat, nonblocking emit, transport-only disconnect, host publish, idempotent finish.
- `app/schemas/chat.py`: compatible optional workflow fields and new frame kinds; update completeness fields.
- `tests/unit/agents/test_stream_bridge.py`, `tests/unit/agents/test_task_buffer_replay.py`: 23 offline behavior tests, including real Valkey adapter with offline command transport.

## RED → GREEN evidence

Environment on test commands:

```sh
APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1 \
UV_CACHE_DIR=/private/tmp/p6-uv-cache \
TIKTOKEN_CACHE_DIR=/Users/gaorenjie/.cache/uv/archive-v0/GV5Rq18WZ6osBZFwmmdFl/llama_index/core/_static/tiktoken_cache
```

1. Initial test collection used an unsupported `asyncio` marker. Corrected to project-supported anyio with an asyncio backend before implementation; that collection error was NOT treated as RED.
2. `uv run pytest -m unit tests/unit/agents/test_stream_bridge.py tests/unit/agents/test_task_buffer_replay.py -q`: **12 failed, 1 passed** for missing strict replay/bridge behavior. Legacy buffer compatibility already passed. Raw evidence: `task-3-red.log`.
3. First implementation passed 13 tests; Valkey adapter faults, strict ownership and snapshots extended coverage to 18.
4. Additional hardening RED: host error frames leaked unredacted text and malformed projection raised without recording a gap. **2 failed, 6 passed**, in `task-3-red-hardening.log`. Fixed by host error sanitization and sticky handoff loss on projection errors.
5. Focused final plus coverage: **23 passed**. Command adds `--cov=app.services.agents.stream_bridge --cov=app.services.agents.task_buffer --cov=app.core.cache --cov-report=term-missing --cov-report=json:.superpowers/sdd/2026-09-29-workflow-p6-01b-sse/task-3-coverage.json`; raw `task-3-coverage.log` / JSON. Tests cover init failure, initial ack loss, append ack loss, marker failure/recovery, stale heartbeat, expiry, middle gap, concurrent tasks, disconnected-before-iteration, live overflow, handoff overflow, one scheduled callback under 10,000 emissions, 60-second renewal, payload snapshots, sanitization and one done.
6. Final `uv run pytest -m unit`: **3103 passed, 405 deselected**, 84.23 s. Raw `task-3-unit.log`.
7. Final `make lint`: **All checks passed**, raw `task-3-lint.log`.
8. Final `make typecheck`: **0 errors, 0 warnings, 0 informations**, raw `task-3-typecheck.log`.
9. `git diff --check`: clean. Formatting applied only to the six task files.

Added executable line coverage: **314/333 = 94.3%** (`task-3-diff-coverage.txt`). Per-file added lines: cache 94.4%, bridge 95.8%, task buffer 92.6%. Whole-file focused coverage includes untouched legacy branches (cache 58%, buffer 79%, bridge 96%); it is not presented as new-code coverage. No real network/LLM/Valkey/DB requests were made. Integration tests remain part of later cross-path acceptance, not this task's unit gate.

## Integration API for Tasks 4/5

```python
# After authorization, definition selection and input preflight:
bridge = await RunEventBridge.create(
    StreamTaskInit(task_id, owner_id, session_id, workflow_id, run_id, workflow_version)
)
# Only now create the independent business pump, then return StreamingResponse.
# Bind this bridge through the existing scoped sink around the worker execution.
# In the pump, after registry/checkpointer/result projection:
await bridge.publish({"type": "task_result", ...})  # or answer_final
await bridge.finish({"type": "done", "status": "success", ...})
# Response generator consumes `async for frame in bridge.events()`.
```

- `RunEventBridge.create(task, *, handoff_capacity=256, client_capacity=256)`: confirms strict task initialization before constructing its event/heartbeat workers; raises on unavailable/uninitialized client, duplicate identity, failed/uncertain transaction, invalid capacities. It does not start the business execution itself. Initial task frame already exists before the response generator first iterates.
- `emit(RunEvent) -> None`: sync sink, no I/O waits, bounded queue and scheduling backlog. It allowlists the public projection, sanitizes node outputs/errors with the exact audit helper, and preserves engine identity fields. Projection or handoff loss marks replay incomplete; no unknown frame falls back to message.
- `await publish(frame)`: waits for earlier accepted engine events, appends the host frame, enriches the input dict with task_id/seq and fault status, and puts an independent deep copy in the bounded client queue. Error message frames are sanitized. task_result outputs are not audit-truncated. Raises if called after finish. Ordinary midrun cache faults do not raise and do not cancel the business run.
- `await finish(done, *, complete=True)`: closes engine handoff, drains accepted events, emits one final done, records the atomic completion proof only if the entire prefix was confirmed, stops bridge worker/heartbeat, and is idempotent. It enriches the passed done with identity and replay_incomplete. `complete=False` explicitly forbids complete replay. Supply business/outer delivery status in done; the bridge does not derive or change that status. Cache failure does not turn success into failed.
- `events()` is an async iterator of independent public frame dictionaries; serializing `data: <json>\n\n` belongs to the response layer. Completion drains its finite queue. Disconnect/overflow closes delivery without claiming that done reached the client. Iteration cleanup calls disconnect, never cancels the pump.
- `disconnect()` immediately stops and clears live delivery. The worker, cache writes and business pump remain independent. No generator iteration is required for them to progress.
- `get_stream_task_metadata(task_id) -> StreamTaskInit`: strict shared read of owner_id, session_id, workflow_id, run_id and selected version. Missing/expired task raises LookupError, unavailable/uninitialized cache raises its failure. Use it for creator/admin/workflow/session authorization, not legacy get_task_status. Route maps unknown or unauthorized to 404 and cache failures to 503.
- `read_stream_task(task_id, cursor) -> StreamTaskSnapshot`: strict atomic shared snapshot; negative cursor raises ValueError. Validates every stored seq/task identity and the terminal done/proof before complete; stale pending or corrupt proof becomes incomplete. Missing/expired raises LookupError; unavailable cache propagates. Reads never use `_producers`, so another process cannot infer completion from local producer state.
- Frozen lower-level `begin_stream_task`, `append_stream_event`, `finish_stream_task` remain available; append mutates the supplied event identity before the first write and returns bool confirmation. Do not bypass bridge ordering by mixing direct append calls with bridge emits. No retry after uncertain append.

## Self-review and remaining boundaries

- Cache/live payloads are snapshotted, so caller mutation cannot alter earlier stored or queued data. The original implementation incorrectly changed the uncertain frame’s live flag after serialization; this was identified by review and is superseded by the fix-round-1 immutable-payload behavior documented below. Readers deduplicate by identity and use shared replay_state; they must not infer coverage from max online seq or a pending contiguous prefix.
- Shared pending plus a valid heartbeat is not proof of completion. If both append and marker fail, recovery exposes pending until heartbeat stales; it never exposes complete. No further event-cache writes occur after the local sticky failure. Metadata/TTL writes may still run.
- WATCH is deliberate: redis-py's watched transaction path raises on connection loss before EXEC acknowledgment instead of retrying an ambiguous mutation. Inspected locally cached redis asyncio implementation to verify that behavior. Runtime redis package is absent in this test environment; offline tests exercise the actual project Valkey adapter with a deterministic command transport. No real Valkey integration claim is made.
- Cross-thread and live queues are independently finite. A handoff gap forbids replay completion; live-only overflow disconnects the client while complete replay can still be saved.
- The queue lock covers only finite in-memory bookkeeping, not I/O. Projection is done in emit so queued node payloads are sanitized snapshots; sequence allocation/cache writes occur on the async worker.
- Detached business pump launch, deployed Valkey backend guard, HTTP mapping/authorization/limits, successful checkpointer delivery semantics and root business status belong to Tasks 4/5. No routes have been modified here.
- No remaining Task 3 blocker identified.

## Fix round 1 — NEEDS_CONTEXT (2026-09-30)

The independent review correctly identified a frozen-contract violation: my earlier self-review description of the ambiguous-frame payload divergence is not authorization to exempt `replay_incomplete` from full payload equality. Task 3 is **not accepted pending this correction**.

Read the exact Important finding in `task-3-review.md` and superpowers:receiving-code-review. Added a four-case full equality regression to `tests/unit/agents/test_task_buffer_replay.py`:

- committed-but-unacknowledged append, marker succeeds;
- committed-but-unacknowledged append, marker fails;
- committed-but-unacknowledged finalization, marker succeeds;
- committed-but-unacknowledged finalization, marker fails.

The reader uses shared storage only, matching another process. It verifies the shared proof state, then compares the entire cached frame with the caller's online frame; no field is exempted. Under the stated environment, ran:

```sh
uv run pytest -m unit tests/unit/agents/test_task_buffer_replay.py -k committed_unacknowledged -q
```

Result: **4 failed, 13 deselected**, each on payload inequality. Raw log: `task-3-fix1-red.log`. Production code unchanged; tests remain uncommitted because this is not GREEN.

### Exact unresolved semantics

`spec-p6-01b-sse.md:55` requires both “在线与补读的同一帧身份及载荷相同” and, after an ambiguous append, “在线帧仍保留原序号并显式携带 replay_incomplete=true”. Lines 53/57 require a unique terminal done generated exactly once. Line 66 requires online fault reporting and a sticky prohibition on subsequent complete marking.

For finalization, the only done must be serialized before submitting its atomic transaction. It has replay_incomplete=false when there is no known fault. If that transaction commits and its acknowledgment is lost, the stored done is already immutable. Changing the online done to true violates full equality; leaving it false and delivering it violates the current post-fault wording; a second done violates unique-terminal semantics; patching/retrying the cached event violates the no-later-event-write rule. Presetting every healthy done to true would destroy successful replay semantics.

Minimal clarification proposed to parent (not implemented): every frame is immutable before its first write; an ambiguous ordinary frame remains unchanged and later newly allocated frames report replay_incomplete=true. If the ambiguous frame is the terminal done, do not deliver that done online, close live transport, and use strict shared replay_state/atomic proof or authorized audit. If final done+complete actually committed but the incomplete marker also failed, an independent reader can confirm the complete shared proof; local producer still never retries or marks complete again. This uses the existing cache-loss delivery limitation, but needs explicit approval of how it resolves the final online fault flag requirement.

Larger alternative: approve a new post-done replay-fault frame (or changed terminal model), which changes the frozen event/terminal contract. No such addition was made.

Awaiting a concrete ruling before a production change. No new commit or completion claim for fix round 1.

## Fix round 1 — approved fail-closed interpretation and implementation

Parent explicitly resolved NEEDS_CONTEXT: preserve every already allocated/serialized payload, including its pre-fault replay flag; report newly discovered sticky uncertainty only through subsequently allocated frames and shared metadata. If the final done transaction acknowledgment is uncertain, suppress that live done and close transport, without a second done or new frame type. This applies CONTRACT-v2 §4.16's existing cache-unavailable no-delivered-done allowance. Public contract wording was not changed and no equality field was exempted.

Shared readers remain independent: a successful incomplete marker makes replay incomplete; if the final transaction actually committed its done/proof and the marker failed, another reader can verify complete. The producer still sets a sticky local fault and never retries or marks complete again. An incomplete marker changes task metadata, not previously serialized event content.

Implementation (only four Task 3 files changed):

- `append_stream_event`: stops rewriting the uncertain frame after its failed acknowledgment. Stable full payload is preserved; the next newly allocated frame receives replay_incomplete=true.
- `finish_stream_task`: keeps the submitted done unchanged and records a private final-ack uncertainty bit. Its public signature remains unchanged.
- `RunEventBridge.finish`: checks that private result and disconnects instead of delivering an uncertain terminal frame. Existing idempotence prevents a second done; business status is not changed and no retry/re-execution is introduced.
- Tests cover append/finalization × marker success/failure using full dictionary equality; bridge tests verify exact ordinary-frame equality, new seq gap flags, no subsequent cached events, suppressed final live done, exactly one stored done, and shared-reader proof independence.

The old expiry test now expects the attempted done payload to remain frozen with its pre-write false flag; missing storage remains missing. The bridge regression proves that such failed final attempts are never delivered online. This is a corrected semantic assertion, not an exemption from payload equality.

Evidence under the same environment documented above:

- `uv run pytest -m unit tests/unit/agents/test_stream_bridge.py tests/unit/agents/test_task_buffer_replay.py -k 'uncertain_final or uncertain_ordinary or committed_unacknowledged' -q`: **8 failed, 23 deselected**, before the fix (`task-3-fix1-red-approved.log`). The earlier four-case RED remains in `task-3-fix1-red.log`.
- Same two complete test files after the fix: **31 passed** (`task-3-fix1-green.log`).
- Focused tests with coverage: **31 passed**, whole two-module coverage 86%; new executable lines **7/7 = 100%** (`task-3-fix1-coverage.log`, `.json`, `task-3-fix1-diff-coverage.txt`).
- `make lint`: **All checks passed** (`task-3-fix1-lint.log`).
- `make typecheck`: **0 errors, 0 warnings, 0 informations** (`task-3-fix1-typecheck.log`).

Integration correction to the original API notes: publish's submitted uncertain frame is immutable, so its flag represents knowledge before that write; later fresh frames signal the fault. finish can intentionally terminate the live iterator without yielding done when the final write acknowledgment is uncertain. Callers must use the bridge rather than directly serializing the supplied done after the lower-level finish helper. Recovery uses shared task metadata/proof or authorized audit, never a changed same-seq frame.

Self-review: all eight regressions exercise real buffer/bridge behavior with fault injection below the strict transaction boundary; marker failure does not erase shared completion proof or fabricate a local one. No cached frame patches, later event writes, retries, duplicated terminal events, or public schema changes were added. Tasks 4/5 integration boundaries and no-real-Valkey-integration limitation remain unchanged.

Final fix-round-1 gate: `uv run pytest -m unit` completed **3111 passed, 405 deselected**, 431.58 s (`task-3-fix1-unit.log`). `git diff --check` is clean. All requested fix gates are GREEN; no remaining blocker in this finding. No real network/LLM/Valkey/DB requests were made.

Fix-round-1 commit: `7a7391f` — `fix(agents): preserve uncertain replay frame payloads` (only the four listed task-owned files). Status: COMPLETE for this fix, ready for independent re-review.

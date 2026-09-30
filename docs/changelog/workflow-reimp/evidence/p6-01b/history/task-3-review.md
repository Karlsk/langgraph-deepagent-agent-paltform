# Task 3 independent spec and quality review

Reviewed base `ad6f6d36781385f0c6c123b70b59e788657eb35e` to head `9d1b087b9ebc35ddebafdc5e477f82f55c940c0d`.

Scope: Task 3 brief, implementation report, supplied full diff package, and targeted source inspection for acknowledgment ambiguity, cross-process proof/TTL, ordering/lifecycle, queue bounds, snapshots and sanitization. CONTRACT-v2 §4.16 and spec-p6-01b-sse §2.2/2.3 govern. The explicit memory stand-in is allowed; deployed backend enforcement and route/pump wiring belong to Tasks 4/5. Checkout, index and HEAD were not changed. This report is the only workspace write.

## Spec verdict: ❌

- **Missing:** An assertion that the ambiguous committed frame has identical online and replay payloads. Existing lost-ack tests verify sequence identity and incomplete/pending state, but not payload equality.
- **Extra:** No unapproved feature scope found. Strict metadata lookup and bounded scheduling support the authorized integration.
- **Misunderstood:** The implementation treats identity equality plus shared replay state as sufficient even when the frame payload differs. Spec §2.2 explicitly requires both identity and payload equality. The implementation report acknowledges the exception, but the report cannot amend the frozen spec.

## Task Quality: Changes Required

### Important — same event identity gets conflicting payloads after lost append acknowledgment

**Location:** `app/services/agents/task_buffer.py:266–270` (serialization at line 261; analogous final-frame mutation at lines 298–300).

`append_stream_event` serializes the event before the transaction. If the append commits and its acknowledgment is lost, the exception handler subsequently adds `replay_incomplete=true` to the caller's live frame. The committed cached frame remains unchanged. Thus online and replay deliver different JSON for the same `(task_id, seq)`, directly violating spec §2.2. A client that deduplicates by the frozen identity can retain different frame content depending on delivery order. The report explicitly documents this divergence as an accepted boundary, but no governing authorization for that exception was supplied.

**Targeted evidence:** Ran one offline Python repro using the actual `InMemoryCacheService` strict transaction and `task_buffer.append_stream_event`. The fault wrapper calls the real transaction, then raises `TimeoutError` only for append. The marker succeeds. Result:

```text
live   = {type: answer_delta, content: hello, task_id: review-ack, seq: 1,
          replay_incomplete: true}
replay = {type: answer_delta, content: hello, task_id: review-ack, seq: 1}
equal_payload = false
replay_state = incomplete
```

**Fix direction:** Reconcile immutable event payloads with delivery/replay fault reporting before accepting this task. Preserve the same serialized event content for a reused identity, and make the fault signal deterministic under both successful and failed marker writes. Add regression assertions for full live/replay equality on committed-but-unacknowledged append and finalization, including marker failure and another reader. If the intended design deliberately exempts the delivery `replay_incomplete` field from payload equality, obtain an explicit frozen-contract clarification rather than silently treating identity alone as sufficient. Do not retry an uncertain append or resume later event-cache writes to patch the discrepancy.

### Critical

None found.

### Minor

None promoted; no speculative style findings.

## Reviewed behavior without an additional blocking finding

- Strict initialization confirms task metadata, seq-0 task_init and paired safety TTL before bridge worker creation. Missing client and initial transaction errors propagate.
- A producer lock serializes sequence allocation; first uncertainty sticks and prevents subsequent event appends. Read-side completion derives from shared data, validates identity/sequence prefix and requires done plus the stored done_seq marker.
- Valkey transactions WATCH both keys before mutation; init/finish and TTL changes share a transaction. Ordinary cache helpers retain best-effort behavior.
- Heartbeat uses 60 seconds, running TTL uses 3600, final TTL uses 300; stale pending becomes incomplete. Finished producer entries are eligible for lazy expiry cleanup at a later begin.
- Handoff and client queues are separate and finite; the handoff schedules at most one wake callback. Sync emit does no cache I/O. Live overflow closes delivery, and disconnect does not own execution.
- Host publish/finish serialization and producer locking preserve accepted-frame ordering in their intended integration. Finish stops both internal tasks on its normal completion path. Task 4/5 remain responsible for detached business-pump lifetime and finalization.
- Projection uses the exact audit `_sanitize(..., max_len=10_000)` helper, allowlists engine fields, and snapshots queued/cached payloads. Host task_result preserves full outputs.
- No cursor blocker raised: the frozen spec explicitly defines next_cursor as the next cache-list index; contiguous displayed-sequence tracking belongs to the consumer. Corrupted stored gaps are marked incomplete.

## Verification and cannot-verify boundaries

- Inspected supplied unit log ending in **3103 passed, 405 deselected** and typecheck log ending in **0 errors, 0 warnings, 0 informations**. Implementation report records focused **23 passed**, lint green and added-line coverage **94.3%**. Did not rerun these suites.
- The only executed repro addressed the precise payload-equality doubt above; it used an explicit in-process backend with no external network/LLM/DB requests.
- Runtime redis package is absent in this environment, as the repro's import diagnostics confirm. The offline adapter tests replace the command transport and therefore do not independently prove actual redis-py retry behavior or real Valkey WATCH/EXEC behavior. The implementation report states a local dependency-source inspection; this review does not claim a real Valkey integration run.
- HTTP status/authorization, deployed Valkey guard, business-pump cancellation/shutdown policy, and route/checkpointer completion remain later-task acceptance responsibilities, not missing Task 3 scope.

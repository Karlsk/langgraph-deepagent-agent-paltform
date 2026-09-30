# P6-01B whole-change final code review

Reviewed **e024e6eb56594335308b653176f7f3037b2bf02a → 4d10f573f6059ec9303e5c1e1a618b1d78865b29**. This is the single whole-change review seat, not seven-dimension formal acceptance or authorization to merge. Product, index and HEAD were not changed; no children or second reviewers were dispatched.

## Strengths

- Event identity is tied to actual node activations, including repeated loop nodes and concurrent roots. Recorder calls precede corresponding events, the same execution ID reaches durable node metadata, and scoped sinks avoid shared compiled-graph mutation. Engine imports remain independent of the host outside the approved composition roots.
- Answer eligibility is deliberately conservative about topology and root identity. Genuine provider chunks are aggregated once, metadata-only chunks do not count as display text, retry/failure resets remove provisional output, streamed OpenAI usage is requested explicitly, and the host waits for outer runtime/checkpoint completion before emitting the authoritative answer.
- Strict cache transactions, stable sequence identity, sticky incomplete state and full-prefix completion proof address ambiguous acknowledgments rather than treating a successful later write as proof that no event was lost. The bounded thread/async bridge separates client delivery from detached business execution. Metadata authorization avoids a redundant payload read without weakening replay validation.
- Task startup captures exact definitions and pinned closure before execution; authorization/preflight/cache readiness precede response construction. Both chat entry points share one pump, while business audit status remains distinct from outer delivery failure. The final same-task test compares complete serialized live/replay dictionaries, resolving the delegated Task 5 parity suggestion.
- PostgreSQL turn ownership covers initial outer checkpoint read through final awaited write/projection on the same leased writer connection. Request-local graph/runtime copies, uncertain-acquisition close, release-before-backoff pool behavior and fresh workflow-question preparation address the actual overlapping-turn failure. Deepagents HIL preparation is preserved. Final affected real-PG evidence covers independent owners, connection loss, exactly-once audits and independent-session progress.

## Issues

### Critical (Must Fix)

None found.

### Important (Should Fix)

1. **Valid task refresh recovery is rejected by a field the server never sends.**
   - **References:** `agent-web/src/views/workflow/WorkflowExecuteDialog.vue:125`; `app/services/agents/task_buffer.py:176`; `tests/unit/agents/test_task_buffer_replay.py:44`; `agent-web/tests/views/workflow-p6-sse-cross-path.spec.ts:19`.
   - **Evidence:** `restoreTask` rejects an initial frame when `init.workflow_id !== id`. The real shared `initial_stream_event` includes only type/task_id/seq and optional run_id/workflow_version. Its backend test asserts that exact shape. Frontend fixtures instead manufacture `workflow_id` on the initial frame.
   - **Effect:** Reopening/refreshing a task with a valid cached prefix finds seq 0, compares `undefined` with the workflow ID, deletes the saved task and returns. Neither pending execution recovery nor completed output recovery works through the actual backend protocol. This violates TC-P6-01B-05 despite the isolated frontend mocks passing.
   - **Fix:** Align the actual initial-frame and consumer contract. Either consistently populate the already available workflow identity on live and cached initial frames, or bind workflow identity through the authorized response/route without requiring an absent field. Preserve owner/task/root validation. Add a successful pending/completed restore regression using the actual serialized server frame shape, alongside mismatch rejection.

2. **Disabled streaming workflows now require a streaming-capable injected model.**
   - **References:** `app/workflow/registry.py:302`; `app/workflow/nodes/llm_node.py:238`, `:266`; `app/workflow/dsl.py:76`; CONTRACT-v2 §4.12, spec §2 chat compatibility and approved plan Task 2/5.
   - **Evidence:** The registry binds `_AnswerStreamPolicy` solely from root identity and topology. It does so even with `features.streaming=false` and no event sink. The selected node then unconditionally calls `llm.stream`, whereas the existing injected-model path used `invoke`. `ChatModelFactory` remains the existing `Callable[..., Any]` injection surface, without a new required streaming protocol.
   - **Effect:** A valid existing simple chat workflow using an invoke-only injected model now fails instead of answering, even though it has not enabled enhanced streaming. This is an actual compatibility regression, not merely extra hidden progress events. The current disabled-capability host test checks frame shape and does not catch it.
   - **Verification:** A narrow final-guard, fake-model registry probe with default `features.streaming=false` and no sink returned `status='failed'` and `LLMNodeError: ... 'InvokeOnly' object has no attribute 'stream'`. The final probe exited 0 after asserting that observed failure. It used `P6_ALLOW_PG=0 bash /private/tmp/p6-task8-env.sh uv run python -`, after reading the full offline handoff, wrapper and final sitecustomize guard; no model/network/DB call was needed. The fake implements only `invoke(messages, config=None) -> AIMessage`, and the definition is one marked terminal LLM with an explicit fake provider_ref. Two preceding diagnostic attempts exited 1 because the probe referenced nonexistent `RunResult.error`, then selected an unsupported structlog threshold; those are probe setup errors, not behavioral RED evidence. The successful probe uses `error_message` and threshold 50. The first attempt's rich traceback was tool-truncated, not retained as a complete raw artifact.
   - **Fix:** Preserve the invoke path when chat streaming is disabled; bind the genuine Answer streaming policy only within the intended enabled capability. Add a regression with a streaming-disabled, otherwise eligible graph and an invoke-only factory. Keep enabled genuine-stream/reset/usage behavior intact.

### Minor (Nice to Have)

1. **The new audit dialog is not scoped to the active chat session.**
   - **References:** `agent-web/src/views/chat/ChatSessionView.vue:44–50`; named router-reuse check `agent-web/src/App.vue:198`.
   - **Evidence/effect:** `openAudit` commits an awaited response without checking the captured session/run, and audit visibility/data are never reset on session change. The unkeyed router view can reuse this component when `/chat/:sessionId` changes. An already open dialog, or a slow audit request from session A, can display A's audit while the page identifies session B. This is confusing stale UI; backend authorization still applies, so this review does not label it unauthorized data access.
   - **Fix:** Capture session/run identity or a generation, discard stale completion, and reset the audit dialog on session changes. A delayed-response route-change test would protect this new boundary.

2. **The connection-loss test overstates its synchronized ordering.**
   - **Reference:** `tests/integration/agents/test_chat_turn_isolation.py:252–256`.
   - **Evidence/effect:** Observing q2 start and sleeping 150 ms does not prove the comment's claim that q2 completes before q1 is released; `assert pending` can be satisfied by held q1. The subsequent failed old delivery and final history assertions remain meaningful fencing coverage, so this does not invalidate the guard implementation or warrant an Important finding.
   - **Fix:** Await q2's own completed checkpoint/replay/task while q1 remains held, or narrow the comment to the actual synchronization guarantee.

## Requirements and evidence assessment

All product/test/non-evidence documentation hunks in the supplied product view were read in bounded passes, with cut-off output recovered from that same package; no broad diff was regenerated. Requirements read include workspace context/progress, applicable AGENTS, full CONTRACT-v2 v2.6.1, SSE spec, approved design/plan, original closed EXP, Task 8 coordination feasibility, requesting-code-review skill/template and SDD final-review contract. Supporting reads included durable Task 8 report/scope/commands/coverage summary, artifact audit and applicable prior review conclusions. Archived raw arrays are evidence, not omitted product code.

| Contract card | Whole-change assessment |
| --- | --- |
| TC-P6-01B-01 | Activation identity/audit ordering, loop/subflow/root separation and failure isolation implemented and meaningfully tested. |
| TC-P6-01B-02 | Strict prestream initialization, ambiguous append/finish, continuous replay, TTL/heartbeat and bounded detached bridge implemented. |
| TC-P6-01B-03 | Exact selected task snapshot, prestream errors, ownership/admin replay, outputs and one detached execution implemented. |
| TC-P6-01B-04 | Genuine Answer/reset/usage, shared chat entry paths, outer checkpoint status and PG turn fencing implemented; Important 2 blocks disabled-capability compatibility. |
| TC-P6-01B-05 | Contiguous reducers, identity-specific process UI, final replacement and live task canvas implemented; Important 1 blocks real task refresh recovery. |
| TC-P6-01B-06 | Real graph/host/PG topology coverage and substantial regression evidence present; formal acceptance and document closure remain pending. |

The five ReviewFocus items were checked end to end: ambiguous Valkey acknowledgment; slow/disconnected clients; inner success followed by outer failure; provider metadata/retry reset; and replay authorization. No additional blocking defect was found in those five mechanisms. Named outside-diff checks were limited to actual interfaces/risks: task initial-frame/restore shape; LLM factory compatibility and FeaturesConfig default; router component reuse for the new audit dialog; runtime destructive-history bypass; and engine/host sanitizer equivalence. No earlier P1–P5/P6-01A changes were independently reviewed.

The final evidence reports 3160 backend unit and 899 frontend tests, successful lint/typecheck/build/import/static gates, and added executable coverage of backend 877/927 (94.61%) and frontend 616/638 (96.55%) relative to the original SSE base. Guard coverage is 49/49 using final unit/focused-PG hits rather than stale broad-run hits. Controller evidence additionally records successful `compileall -q app tests` at unchanged reviewed HEAD, distinct from Task 8's app-only compile. Exact annotation/parameter-kind/default comparison remains the formal verifier's gate; this review found no frozen port signature/status change by source inspection.

Broad integration remains **exit 1, 390 passed / one watchdog failure**, not an all-green run. The narrow final correction changed uncertain-acquisition cleanup and test watchdog/repr; final affected **9 PG** and **41 unit** tests passed with ResourceWarning promoted to error, and source hashes preserve the remaining broad-pass evidence. That adaptive evidence is reasonable for code review; no mechanical whole-suite repetition is demanded without an invalidating change. It does not erase the recorded failed broad run or supersede formal acceptance.

Delegated observations were explicitly triaged: engine and host sanitizer regex/recursive masking currently match, including mask-before-truncate. Duplication is a maintenance risk, not observed drift; retain parity regressions and do not resolve it via a forbidden engine-to-host import. Task 5 full-dictionary parity is now covered. The 150 ms test issue remains Minor above. The 325 unit SQLite ResourceWarnings are not all proven baseline: the exact-original/current unchanged fixture establishes one warning category only, while changed lifecycle paths have strict passing checks. No changed-code leak is established here.

The final complete verification bootstrap includes DNS-before-resolution, sockets, driver/module/class/native libpq entry points, pool and inherited Python subprocess checks. Earlier incomplete-bootstrap passes do not prove isolation. Historical missing Task 1/initial Task 2 raw RED, Task 5/6 network incidents, and a historical disposable-test-DSN tool-output exposure remain limitations; persisted evidence records redaction and an exact decoded scan of 262 artifacts with zero matches. No historical exposure can be retracted or converted into pristine evidence.

## Recommendations

The exact successful I2 reproducer was stdin (no separate probe file), run from the repository root. Tool completion `c388cf` reported exit 0 and the failure dictionary quoted above:

```bash
P6_ALLOW_PG=0 bash /private/tmp/p6-task8-env.sh uv run python - <<'PY'
import structlog
from langchain_core.messages import AIMessage
from app.workflow.dsl import WorkflowDefinition, Node
from app.workflow.ports import NodeDeps
from app.workflow.registry import WorkflowRegistry
structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(50))
class InvokeOnly:
    def invoke(self, messages, config=None):
        return AIMessage(content='previously supported answer')
definition = WorkflowDefinition(workflow_id='review_nonstream', kind='chat', entry_point='reply', nodes=[Node(key='reply', type='llm', is_answer=True, config={'provider_ref': 'review/fake', 'max_retries': 0}, inputs={'user_prompt': 'hello'})])
registry = WorkflowRegistry(deps=NodeDeps(chat_model_factory=lambda *_: InvokeOnly()))
registry.register_workflow(definition)
result = registry.execute_workflow(definition.workflow_id, {'query': 'hello', 'history': []})
print({'streaming': definition.features.streaming, 'status': result.status, 'error_message': result.error_message})
assert definition.features.streaming is False and result.status == 'failed' and "has no attribute 'stream'" in result.error_message
PY
```

Use the controller's one consolidated final fix wave for the two Important findings, with the Minor items explicitly adjudicated. Then perform the single scoped re-review and formal seven-dimension acceptance. Existing evidence can be retained where the final fixes do not invalidate it; add focused actual-protocol restoration and disabled-model compatibility regressions rather than relying solely on broader test counts.

## Declined to judge

- Destructive history clear/delete racing active turns: `_clear` (`runtime.py:1083`) and `delete_thread_checkpoint` (`:1301`) already bypass the invocation guard; unchanged inherited behavior, explicitly documented, and not a claim this SSE change solves. Separate follow-up; do not describe these operations as serialized.
- Workflow rebuild semantics, new fairness/acquisition-timeout guarantees and separate OS-process stress: no such guarantees were introduced; server-side independent-owner PG evidence supports the implemented exclusion, not these additional operational contracts.
- Deployed Valkey latency and real provider/Langfuse/platform behavior: offline/fault-adapter tests and the in-memory scaling smoke cannot establish those properties. No production claim made.
- Completing pending spec/README/CONTRACT status text: controller/formal-acceptance responsibility after gates pass, intentionally not an absent product feature.

## Assessment

**Ready for formal acceptance: No — with fixes.** No Critical finding; **two Important and two Minor findings**. The implementation has strong concurrency, audit and replay foundations, but the actual task refresh protocol is broken and disabled-streaming model compatibility regressed. Address or explicitly adjudicate those blockers before acceptance; this review is not a merge/push/deploy authorization.

# P6-01B consolidated final fix report

Status: implementation complete; independent scoped re-review and controller-owned formal acceptance/document closure pending. Base `4d10f573f6059ec9303e5c1e1a618b1d78865b29`. The implementation commit is the commit introducing this report; exact SHA is supplied after commit creation in `.superpowers/sdd/2026-09-29-workflow-p6-01b-sse/final-fix-report.md` and the agent handoff. `source-snapshot.json` binds the complete final SSE product/test snapshot by SHA256 independently of commit metadata.

Two Important and two Minor whole-review findings are addressed in one consolidated wave. No frozen signatures, API frame requirements, errors, schema or acceptance statuses changed. No push, merge or deployment.

## Changes and TDD

**I1 actual task replay:** The backend's real initial_stream_event serializes only type/task_id/seq/run_id/workflow_version. Generated that exact JSON into a shared fixture, then the mounted completed/pending recovery tests failed before the consumer fix. Restore now derives workflow identity from the authorized updates route, tolerates absence of optional workflow_id and rejects any supplied mismatch. Saved owner/workflow, replay task/root, response root and version constraints remain enforced. Backend regression compares the shared fixture with the actual serialized producer and cached first frame. Final frontend tests verify pending/completed restore, contiguous cursor polling without rerun, mismatches and authorized expired audit.

**I2 ordinary model compatibility:** RED showed four eligible invoke-only runs failed because the registry selected stream without checking streaming capability/delivery sink: disabled/no sink, disabled/scoped sink, disabled/static sink, enabled/no sink. Policy now requires feature enabled and a scoped or static sink before root/topology proof. Existing enabled real-stream, retry, failure reset, callback, usage and overlapping-root tests remain. Additional RED found static injection lost Answer frames; delta/reset now use the same scoped-first fallback as other events. Static success/provider-failure/final-invalid-answer cases cover genuine deltas and reset, not fabricated invoke chunks.

**Minor audit lifecycle:** Deferred pending and already visible audit tests failed on reactive session route reuse before the change. A session/workflow/run generation clears visibility/data and rejects stale completions, including after unmount; API errors remain reported by the request layer.

**Minor owner-loss proof:** Test-only strengthening: q2's actual detached pump is identified and awaited while q1 stays blocked, with complete successful q2 replay asserted before q1 release. Old writer failure, no rerun, final checkpoint history and exact audit count remain. No fabricated RED is claimed for replacing a weak test synchronization; final guarded PG regression verifies the stronger assertion.

Raw RED: `i2-red.log.gz` exit 1 (five failures/21 passes); `frontend-red.log.gz` exit 1 (four valid behavior failures plus one mock-queue contamination failure after the pending case abort). Mock reset isolates the cases. Raw GREEN: backend focused 46, frontend focused 31, then final gates below. All failed setup/typing attempts are retained and identified in `commands.md`; they are not relabeled behavior RED.

## Final gates

| Gate | Result |
|---|---|
| Full backend unit + coverage + durations=10 | exit 0; 3168 passed / 418 deselected, 155.83s, 325 SQLite ResourceWarnings |
| Affected real PG + product-chain coverage | exit 0; 9 passed, 14.14s; ResourceWarning as error; identity/revision verified before/after |
| Changed-path strict ResourceWarning check | exit 0; 119 passed, 9.28s |
| Full frontend coverage (maxWorkers=2) | exit 0; 907 tests / 90 files, 44.44s |
| Final fixture-loader focused frontend | exit 0; 19 passed after test-only JSON loader correction |
| Backend lint / typecheck | exit 0 / 0; pyright zero errors/warnings |
| Final frontend typecheck / production build | exit 0 / 0 |
| Compile app and tests | exit 0 |

Full frontend run predates only the test fixture loader change required by TS6307 and happy-dom's import.meta URL transformation. The final test uses the existing `readFileSync(resolve(__dirname, ...))` convention and the same JSON/behavior assertions. Its focused 19 tests and final type/build pass. Product source is identical to full coverage; do not claim the full 907 ran the exact final test-source snapshot. Full unit/PG tests use the complete final Task8 offline/DNS/socket/driver bootstrap and actual cached tokenizer. Private DB raw output was captured and sanitized before display; sandbox denials are environment diagnostics only.

## Coverage and prior evidence

Whole SSE added executable coverage versus e024e6e: backend **877/927 (94.61%)**, frontend **634/656 (96.65%)**. This fix versus 4d10f57: backend **4/4**, frontend **22/22**, both 100%. Added-line coverage intersects real executable maps; frontend is V8 source-mapped statement start lines, not all raw source lines or all-metrics coverage. Full frontend functions remain 77.02%, not represented as ≥80% in every metric.

Changed registry.py/llm_node.py only use fresh full unit + affected PG hits; stale prior integration hits are excluded for these files. Prior hits for unchanged source are reused only after SHA256 match, and old pre-cancellation turn_guard hits remain excluded. Final snapshots, reports, manifest and decoded audit provide reproducible provenance. Commands and true exits are in `commands.md`; original raw output bytes survive lossless gzip after any required private-value redaction.

Historical broad integration stays **exit 1, 390 passed / one watchdog failure**, with its original logs unchanged. Task/DB/migration/store/audit/compiler/loop/permissions behavior is untouched. Prior chat-flow history/publish tests use explicit outputs.answer Python graphs, already outside the streaming policy. The final nine PG tests cover changed direct/serial eligible chat and fallback graph shapes through host/registry/checkpoint/audit, including deterministic owner loss. This is scoped affected verification, not a blanket unchanged-390 or rerun-all claim. See `review-and-applicability.md` for the boundary.

## Self-review and remaining limits

All changed source/test hunks reviewed: frozen ports unchanged, engine dependency direction preserved, no shared registry/sink mutation, optional workflow identity accepted only after authorization, owner/task/root/version mismatches rejected, stale audit completions discarded, genuine static/scoped stream delta/reset consistent, q2 order tied to completion rather than elapsed time. No open implementation finding remains from this wave. Parent owns independent scoped re-review and formal verification/status/navigation closure.

The 325 ResourceWarnings are not all proven baseline; only the previously documented exact unchanged SQLite fixture category has baseline evidence. New strict changed-path tests and affected PG pass. Existing frontend localstorage/test-Flow/stub and bundler warnings remain documented. Bounded cache replay may still require authorized long-term audit after expiry. No deployed cache latency, real external LLM/platform, destructive history-clear concurrency or process-recovery guarantee is claimed. Prior missing historical RED/network incidents/previous test-DSN tool-output exposure remain historical limitations; new evidence does not erase them. Untracked controller/review evidence is preserved for the controller.

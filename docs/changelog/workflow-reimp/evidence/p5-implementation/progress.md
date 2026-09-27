# SDD ledger — plan: docs/superpowers/plans/2026-09-27-workflow-p5-chat-memory-publish.md

Base HEAD: 78af9f6331adfd67385109442e95dbc0d4a56f82 (`workflow-reimp`), clean checkout. User approved written design/spec/CONTRACT v2.6.0 and this nine-task implementation plan. User chose current branch and sequential implementer plus independent reviewer; no worktree. No P5 product code changed at setup. Pre-implementation evidence in `docs/changelog/workflow-reimp/p5-progress.md`: 2850 baseline unit tests, lint and typecheck passed on prior code; offline tiktoken cache path recorded there.

## Preflight task/interface scan

| Tasks | Produced/consumed file or interface | Finding |
| --- | --- | --- |
| 1 self | field validators, task normalizer, initial-state test vs code | Consistent: public validators pure; private normalizer fills isolated defaults. |
| 2 self | registry task output validation and shared /tasks + /execute service | Consistent: input 422 before run; output failure before audit finish. |
| 3 self | closed chat payload, catalog/ref visibility, initial state | Consistent: chat-only `input.query`, history only in `sys`; no Answer dependency required to inspect state. |
| 4 self | Answer collector, save rule, result finalization | Consistent: field priority; task outputs check from Task 2 remains separate. |
| 5 self | publish guarantee and selected child version state | Consistent: pure validator, conservative path proof, no DB access. |
| 6 self | PUT draft, atomic publish, version list | Consistent: no_change only if current version published; separate public snapshot helper not reused. |
| 7 self | App pin model/migration, selected bridge, cache | Consistent: re-load App under shared ID lock; another previously published App retains old pin after one App is republished. |
| 8 self | chat wrapper memory/Answer with pinned graph | Consistent: optional service keyword does not change CONTRACT §4 public signatures; null pin fails closed. |
| 9 self | cross-path tests and evidence | Consistent: formal acceptance and final spec/README closure belong to controller handoff after final code review. |
| 1 → 2 | `_normalize_task_inputs`, public validators; graph input vs API/registry | Task 2 consumes Task 1 and uses raw field errors before run. |
| 1 → 3 | `graph_builder.py` initial-state branch | Chat branch added without changing task normalization. |
| 1 → 4 | `outputs_contract.py` and `graph_builder.py` | Answer extractor extends pure contract module; wrapper must preserve task path. |
| 1 → 9 | task input normalization → task no-memory integration | No conflict. |
| 2 → 4 | `registry.py` output finalization | Task 4 adds chat extraction before same `finish_run` boundary. |
| 2 → 6 | `api.py`, `app/core/config.py` | Separate rate-limit keys and endpoints; avoid rewriting shared task service. |
| 2 → 9 | task endpoint and audit → integration | No conflict. |
| 3 → 4 | `graph_builder.py`, `validation.py` | Task 4 relies on kind-specific payload/state from Task 3. |
| 3 → 5 | `validation.py` | Publish gate extends same pipeline after chat save/ref rules. |
| 3 → 8 | private `{query,history}` payload → wrapper | Task 8 must pass exact Task 3 shape. |
| 4 → 5 | `validation.py` Answer save rule → publish guarantee | Task 5 reasons about the same two outlet types. |
| 4 → 8 | `RunResult.output.answer` → wrapper | Task 8 never guesses AIMessage/JSON. |
| 5 → 6 | `check_publish_gate` → atomic store publish | Task 6 calls Phase.publish gate in same transaction. |
| 6 → 7 | published snapshot read/status → App pin | Task 7 selects immutable published root, not current draft. |
| 6 → 9 | version state/history → integration | No conflict. |
| 7 → 8 | `workflow_bridge.py`, `runtime.py`, pinned entry | Task 8 consumes pinned host entry and passes App pin into wrapper graph. |
| 7 → 9 | cache identity/App pin → integration | No conflict. |
| 8 → 9 | chat session/memory/Answer → integration | No conflict. |

Preflight result: no plan/spec conflict or plan-mandated review defect found. No rulings needed.

## Task status

Task 1: complete (78af9f6..56e4551; initial 9876ff2, review-boundary fix 56e4551; spec ✅, quality approved; 2,863 unit passed, lint/typecheck passed). See task-1-report.md and task-1-review.md.
Ruling (Task 2): allow a narrow update to existing `tests/unit/workflow/test_api.py` assertions for `/execute` response shape and removal of legacy `{"input": {...}}` unwrapping. The frozen P5 contract deliberately changes both; preserving obsolete assertions would make the full unit gate conflict with the approved behavior. Cost if wrong: legacy expectations are lost, mitigated by explicit new `/tasks`/`/execute` compatibility tests and review.
Ruling (Task 2): allow minimal private host-bridge preflight hook in `app/services/agents/workflow_bridge.py`. API validation and actual definition selection otherwise occur under separate ID locks, so a concurrent PUT can invalidate a 422/409 decision or execute a different shape. The callback executes under the bridge's existing selection lock before any run; public signatures and existing callers remain unchanged. Cost if wrong: one additional private extension in the host layer; mitigate with a selected-version regression test and review.
Task 2: complete (56e4551..b2eb048; initial 127c6c2, review-boundary fix b2eb048; spec ✅, quality approved; 2,878 unit passed, lint/typecheck passed). See task-2-report.md and task-2-review.md.
Ruling (Task 3): allow narrow update to two interim chat tests in `tests/unit/workflow/test_graph_builder.py`. Task 1 intentionally preserved pre-P5 chat empty-payload behavior only until Task 3; the frozen V-12 payload supersedes it. Cost if wrong: interim compatibility assertion disappears, mitigated by replacement coverage for exact `{query,history}` and isolation.
Task 3: complete (b2eb048..9088cae; initial 8514c5a, test-precision follow-up 9088cae; spec ✅, quality approved; 2,899 full unit passed on implementation, 21 focused plus lint/typecheck on test-only follow-up). See task-3-report.md and task-3-review.md.
Ruling (Task 4): allow narrow updates to `tests/unit/workflow/test_api.py`, `test_api_execute_split.py`, `test_api_tasks.py`, `test_chat_state.py`, and `test_validation.py` legacy chat fixtures/diagnostics. New P5 save/run Answer-outlet requirement supersedes their outlet-free assumptions; preserve each test's original target and assert real reply where registry success is expected. Cost if wrong: some legacy fixture shapes change, mitigated by retained target assertions and independent review.
Task 4: complete (9088cae..f3b0d41; initial a55826d, test/evidence follow-up f3b0d41; spec ✅, quality approved; 2,925 standard full unit passed with zero warnings, lint/typecheck passed, targeted 26 passed). See task-4-report.md and task-4-review.md.
Task 5: complete (f3b0d41..f78481f; initial ed6adb7, proof fix f78481f; spec ✅, quality approved; 2,956 unit passed, lint/typecheck passed, focused 31 passed). See task-5-report.md and task-5-review.md.
Task 6: complete (f78481f..e1a8986; initial 220e957, reference rollback test e1a8986; spec ✅, quality approved; 2,976 full unit passed on implementation, 15 guarded PostgreSQL integration and 20 focused unit passed on follow-up, lint/typecheck passed). See task-6-report.md and task-6-review.md.
Ruling (Task 7): add a minimal guarded PostgreSQL concurrency regression in `tests/integration/workflow/` although Task 7's file table names only agent unit tests. Its own acceptance text requires App publish vs PUT/publish linearization; SQLite cannot verify advisory locking. Cost if wrong: one additional integration file and test runtime; isolated fixture verifies URL/live DB identity.
Ruling (Task 7): narrowly update existing `tests/unit/agents/test_runtime.py` wrapper-construction fixture from published-null-pin to a valid pinned snapshot seam. P5 explicitly fails closed on null pins. Preserve original wrapper assertion and separately test null-pin rejection. Cost if wrong: one legacy fixture changes, mitigated by retained behavior and new negative test.
Task 7 → 8 handoff: Task 8 chatflow graph must capture the immutable selected `workflow_version` in its compiled closure; it must not consult mutable `runtime.app_cfg` afresh on each turn.
Task 7: complete (e1a8986..758559b; spec ✅, quality approved; 2,988 full unit passed, 5 guarded PostgreSQL concurrency/migration cases passed, lint/typecheck passed; dedicated DB restored to v8). Minor observation: coverage-only SQLite ResourceWarnings, absent in required ordinary gates; track in formal verification. See task-7-report.md and task-7-review.md.
Ruling (Task 8): narrowly update `tests/unit/agents/test_workflow_runtime.py` old `extract_reply`/whole-message/no-pin expectations. Frozen P5 reply and pin contract supersedes them; preserve runtime/checkpointer/audit assertions and add negative coverage for no pin and no Answer fallback. Cost if wrong: old compatibility tests change, mitigated by explicit new-contract assertions.
Ruling (Task 8): narrowly update `tests/unit/workflow/test_server_bootstrap.py::test_real_chatflow_refreshes_db_in_worker` to use a published chat snapshot and fixed pin. The old no-pin/current-definition call is invalid under V-17, but preserve the test's worker-thread DB-read/execution assertion. Cost if wrong: its previous current-definition refresh shape changes, mitigated by the pinned worker-thread assertion.
Task 8: complete (758559b..a98a148; spec ✅, quality approved; 3,008 unit and 44 focused/integration passed, wrapper coverage 97%, lint/typecheck passed). Minor observation: the optional baseline RED harness emitted import-rewrite warnings; final GREEN gates were clean. See task-8-report.md and task-8-review.md.
Ruling (Task 9): permit narrow contract migrations in six existing integration files diagnosed in `task-9-integration-failures.md`: `test_history_reset.py`, `test_p3_chat_audit.py`, `test_p3_langfuse_offline.py`, `test_save_workflow.py`, `test_store_roundtrip.py`, `test_sync_api.py`. All failures arise from P5 schema/pin/Answer/direct-body changes; preserve each old test's original invariant and use module-local guarded v8↔w9 migration for history reset. Cost if wrong: legacy test fixtures change, mitigated by focused reruns, full integration, independent review, and exact failure inventory.
Task 9: complete (a98a148..6dfff1b; spec ✅, quality approved; 3,008 unit and 369 isolated PostgreSQL workflow/agents integration passed, lint/typecheck passed). Minor observations: coverage-only SQLite ResourceWarnings and model excluded from the focused changed-code coverage invocation; resolve evidence scope during formal verification. See task-9-report.md and task-9-review.md.

Whole-change review of 78af9f6..6dfff1b found two Important App publication defects: semantic validation of a selected legacy published chat snapshot was absent, and a sync advisory-lock wait could block the async event loop. See whole-review.md. Both were repaired in 6aba94a with RED/GREEN regressions; the first scoped review identified two remaining Important boundaries: a PostgreSQL request-Session probe/rollback before thread handoff and generic errors for malformed/missing pinned historical children. See whole-fix-report.md and whole-fix-review.md. Second repair 94e28f4 moved the complete preflight to a serialized worker handoff and produced root-located diagnostics from partial exact-pin facts; RED/GREEN, 3,014 full unit, 371 guarded PostgreSQL integration, lint and typecheck passed. Independent scoped review found no Critical/Important issue, only optional cancellation/corrupt-child regression coverage. See whole-fix2-report.md and whole-fix2-review.md. Formal rdp-verification and document closure remain pending.

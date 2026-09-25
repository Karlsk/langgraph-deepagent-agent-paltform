# Task 7 independent review — 57a3d98..fcdf21f

## Spec Compliance

- ✅ **Spec compliant for TC-P3-08 and the bounded Task 5 follow-up.** Frozen recorder methods stay unchanged; opaque activation tags remain in the engine and DB row IDs remain in the host recorder. `app/workflow/_audit.py:76`, `app/services/workflow/db_run_recorder.py:206`, `app/services/workflow/db_run_recorder.py:279`.
- ✅ A logical loop starts once, carries its activation through cursor updates, and finishes on terminal serial cursor / parallel finalize; ordinary body invocations retain their own audit wrapper. Compiler-owned body membership selects the invocation's cursor rather than another worker's `sys`. `app/workflow/nodes/loop_node.py:278`, `app/workflow/nodes/base.py:100`, `app/workflow/graph_builder.py:308`.
- ✅ Registry drains pending loops before resetting the run context and before constructing/finishing the run result. Each root/child call owns a distinct collector, so a child with identical loop/body keys cannot drain the parent. Both host and engine remove handles before best-effort finish IO. `app/workflow/registry.py:261`, `app/workflow/registry.py:289`, `app/workflow/_audit.py:101`, `app/services/workflow/db_run_recorder.py:306`.
- ✅ Decision-time loop warnings have the exact requested shape. The bounded activation set preserves a parallel truncation warning through a subsequent body failure; exact-bound foreach exhaustion does not warn. `app/workflow/nodes/loop_node.py:346`, `app/workflow/nodes/loop_node.py:299`, `app/workflow/_audit.py:96`, `app/workflow/_audit.py:118`.
- ✅ PostgreSQL regressions exercise actual compiled body instances, overlapping same-key starts with forced reverse finishes, failed middle instances, empty/skipped bodies, child-owned same-key loops, concurrent independent root runs, recorder outages, and fan-out/cycle ordering. The newly added tests assert persisted cardinality, IDs, inputs/outputs, iteration metadata, lineage, status and timing rather than merely recorder call counts. `tests/integration/workflow/test_loop_audit.py:1` (the named tests in this new module); cursor/body drain-before-run ordering additionally has a post-execution assertion in `tests/unit/workflow/test_p3_loop_audit.py:1`.
- ✅ The new invoke/stream regression uses `WorkflowAppRuntime._run` / `_stream` on actual `build_chatflow_graph`, compares the persisted child LLM span ID and trace ID to exported SDK spans, compares token usage, and walks the exported ancestor chain through `sub`, `chatflow`, and `actual-upstream-chat`. It also asserts chat session/creator/root ownership. `tests/integration/workflow/test_p3_langfuse_offline.py:416`; actual async/threadpool path confirmed in `app/services/agents/runtime.py:974`, `app/services/agents/runtime.py:979`, `app/services/agents/chatflow_graph.py:95`.
- ✅ P8 remains excluded: no precise dispatch numbering, run-level max-cycle warning, or new business output contract is introduced. Ordinary cycle coverage asserts actual execution rows and join/exit order only. `tests/integration/workflow/test_loop_audit.py:1`; scope agrees with `docs/changelog/workflow-reimp/CONTRACT-v2.md:70` and `docs/changelog/workflow-reimp/CONTRACT-v2.md:692`.
- ⚠️ This is a task-scoped review, not final whole-P3 acceptance. Checkpoint resume entry wiring and live Langfuse platform visibility remain outside this task; the reused SDK fixture's implementation is unchanged and was not re-reviewed here. No additional in-scope missing behavior was identified.

## Strengths

- The host map routes to one persisted row by `(run_id, node_key, activation_id)`, while ordinary overlapping calls retain the immutable context-local stack. Locks cover only small in-memory operations; database work remains outside locks and uses a fresh session. `app/services/workflow/db_run_recorder.py:279`, `app/services/workflow/db_run_recorder.py:300`.
- Audit finish outages deliberately leave truthful persisted `running` rows while removing in-memory handles; a following invocation is independently paired. No fabricated success record or business-result failure is introduced. `app/services/workflow/db_run_recorder.py:306`, `app/workflow/_audit.py:114`; corresponding start/finish outage and subsequent-run regressions are in `tests/integration/workflow/test_loop_audit.py:1`.
- Tests deliberately force overlap and reverse committed finish order, and test child-owned loops reusing parent keys, providing meaningful coverage of the two distinct identity mechanisms. `tests/integration/workflow/test_loop_audit.py:1`.

## Issues

### Critical

- None found.

### Important

- None found.

### Minor

- `.superpowers/sdd/2026-09-25-workflow-p3-audit-run-tree/task-7-focused-coverage.log:2`: the unit-only coverage command targets `app.services.workflow.db_run_recorder`, which that selection never imports, producing a `module-not-imported` warning. Remove that host target from the unit-only measurement and retain it in the PG measurement. This is validation-output noise, not a coverage or functional blocker: the separate PG coverage report covers all 19 changed host statements, and the combined recorded changed-line coverage is 105/106 (99.06%).

## Focused checks and evidence

- Read the supplied diff once in nonoverlapping segments 1–450, 451–860 and 861–1237; no regenerated diff or git command, and no suite rerun.
- Named risk: accidentally treating completed-loop re-entry as a fresh supported activation. Checked CONTRACT-v2 §4.9; external cycles re-entering a completed loop are explicitly rejected, so activation reuse beyond one logical loop is not a missing supported case. `docs/changelog/workflow-reimp/CONTRACT-v2.md:692`.
- Named risk: continuing cursor ticks losing the activation or changing collected business outputs. The `_cursor_step` hunk ends mid-function, so inspected its focused continuation at `app/workflow/nodes/loop_node.py:395`–`:434`; index/collected updates retain existing behavior and the outer wrapper reinserts the opaque activation after the step. No other changed-file implementation was separately reread.
- Named risk: the added SDK test could still bypass the actual async threadpool entry. Checked the unchanged runtime methods and chatgraph callback at `app/services/agents/runtime.py:974`, `app/services/agents/runtime.py:979`, and `app/services/agents/chatflow_graph.py:81`–`:100`; both modes reach the real `run_in_threadpool` bridge.
- Named risk: destructive PG fixture cleanup against an ambient database. Checked the unchanged shared fixture: it validates backend, host, port, database and user, then validates live database/user identity before any delete. `tests/integration/workflow/conftest.py:20`–`:39`.
- Inspected supplied final logs: combined PG/SDK suite **39 passed**; full unit gate **2702 passed / 274 deselected**; lint **all checks passed**; pyright **0 errors / 0 warnings / 0 informations**. Separate coverage logs show **77 unit** and **23 PG** passed. The unit coverage warning above is the only remaining observed validation noise. Earlier D202 failure is disclosed and superseded by the clean final lint log.
- No concrete unanswered execution risk warranted a new probe; reported suites were not rerun.

## Assessment

**Task quality: Approved.**

The implementation keeps loop lifetime, per-instance pairing, and host persistence ownership separate without widening public interfaces. Focused concurrency and failure regressions support the required behavior; the only finding is nonblocking coverage-command noise.

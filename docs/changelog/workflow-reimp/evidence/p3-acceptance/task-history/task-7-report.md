# Task 7 — TC-P3-08 loop / parallel / fan-out audit

Status: DONE; controller-owned independent review pending.
Base: `57a3d98`, branch `workflow-reimp`. Local commit: **`fcdf21f` — `feat(workflow): audit loop and parallel instances`**. Git commit actual exit 0; post-commit `git status --short` is empty. No push or merge.
Authority: current CONTRACT-v2 v2.4.0, spec-p3 TC-P3-08, task-7 brief, global constraints and dispatch context. Read the applicable AGENTS and closed Fix-01 LOOPCYCLE/SEND and P3 CALLBACK records. Applied the approved RDP implementation workflow and Superpowers implementer/TDD/verification instructions; no additional agent, public-interface change, or scope expansion.

## Private lifecycle design

- `LoopNode` stores a fresh opaque UUID in its existing private cursor channel on the first audited cursor tick. Serial continuation retains that tag across all ticks; terminal serial cursor or parallel finalize finishes exactly one logical DSL loop row. Synthetic body/finalize nodes do not create extra audit rows.
- `_LoopAudit` in existing private `_audit.py` is a separate run-local collector. Its locked pending set stores only `(loop_key, activation_id)` tags. A second tag set records loops whose dispatch actually hit the bound, preserving the warning if a later body invocation fails. No DB IDs enter graph state, VarPool, engine collector, NodeDeps or public ports.
- `_LOOP_ACTIVATION` is bound only around individual recorder start/finish calls. `DbRunRecorder` alone owns the locked `(run_id, node_key, activation_id) -> persisted_row_id` mapping. A finish pops one exact row ID before DB IO, so a failed update cannot retain a stale handle. Existing ordinary-node ContextVar tuple pairing remains unchanged, including overlapping same-key Send instances.
- Registry binds a new collector for every root or child run and drains unfinished logical loop rows failed while its run context is still bound, before `finish_run`. It then resets that collector along with the existing run/log scopes. Both tag sets are removed during finish, including best-effort recorder failures. Child task runs therefore cannot drain a parent's loop.
- Iteration metadata uses a compiler-owned **private** body-membership binding, `BaseNode._audit_loop_channel`, to read that invocation's detached cursor index. `_iteration_view` and Send `_run_instance` already populate the isolated cursor (`index + 1`). This avoids an inherited mutable `sys.iteration_index`, adds no public VarPool/catalog field, and leaves nonbody child entry nodes at `iteration_index=None`. This bounded choice was reported to and accepted by the controller.
- Serial decision reason and parallel truncation reason are captured at decision time in the private cursor. The sole warning shape is `{"warnings": ["loop_max_iterations_hit"]}`. Exact-bound foreach exhaustion has `{}`; while reaching its bound warns. `raise_on_max` closes the loop failed, and parallel raise still dispatches zero bodies. Failed bodies preserve a previously made parallel bound decision.
- No recorder signature, RunResult, registry public signature, business output, legacy log format, schema or retention policy changed. P8 dispatch numbering/max_cycles warning remain excluded.

## Tests and evidence

All commands ran in the repository root, after:

```sh
source .superpowers/sdd/2026-09-25-workflow-p3-audit-run-tree/test-env.sh
```

This sets `APP_ENV=test`, offline/no-sync uv flags, the approved cache, and only `WORKFLOW_TEST_DATABASE_URL` targeting `127.0.0.1:15449/workflow_fix01_test` as `workflow_test`. The reused PG fixture checks URL backend/host/port/database/user and live `current_database()` / `current_user` **before cleanup**. PG commands used formal escalation. No ambient DB/container/migration changes were made.

Every logged pytest/make command used `> LOG 2>&1`, immediately captured `code=$?`, displayed its log tail, and `exit $code`; returned command exits below are the actual pytest/make exits, not the tail exit. Log paths below are relative to this report's directory.

| Stage | Exact command (after environment source) | Actual exit / result | Log |
| --- | --- | --- | --- |
| Initial RED | `uv run pytest -m unit tests/unit/workflow/test_p3_loop_audit.py -q` | 1; 9 failed, expected missing logical loop finish/row and iteration metadata | `task-7-red-unit.log` |
| Initial PG RED | `uv run pytest -m integration tests/integration/workflow/test_loop_audit.py -q` | 1; 10 failed, each missing logical loop row | `task-7-red-pg.log` |
| First focused GREEN | `uv run pytest -m unit tests/unit/workflow/test_p3_loop_audit.py tests/unit/workflow/test_loop_parallel.py tests/unit/workflow/test_fanout.py -q` | 0; 72 passed; final expanded rerun below supersedes this log | final `task-7-green-unit.log` |
| First PG GREEN | `uv run pytest -m integration tests/integration/workflow/test_loop_audit.py -q` | 0; 10 passed; then expanded matrix 19 passed | `task-7-matrix-pg.log` holds 19-case expansion |
| Warning-path RED | `uv run pytest -m unit tests/unit/workflow/test_p3_loop_audit.py -q` | 1; 1 failed / 11 passed: parallel bound then body failure lost warning | `task-7-warning-red.log` |
| Final focused GREEN | `uv run pytest -m unit tests/unit/workflow/test_p3_loop_audit.py tests/unit/workflow/test_loop_parallel.py tests/unit/workflow/test_fanout.py -q` | 0; 77 passed | `task-7-green-unit.log` |
| Actual async chat SDK regression | `uv run pytest -m integration tests/integration/workflow/test_p3_langfuse_offline.py -k actual_async_chatgraph -q` | 0; 2 passed / 11 deselected | `task-7-chat-sdk.log` |
| Combined guarded PG/SDK regression | `uv run pytest -m integration tests/integration/workflow/test_loop_audit.py tests/integration/workflow/test_p3_langfuse_offline.py tests/integration/workflow/test_p3_registry_audit.py tests/integration/workflow/test_p3_chat_audit.py -q` | 0; 39 passed | `task-7-green-pg.log` |
| Full unit gate | `uv run pytest -m unit` | 0; 2702 passed / 274 deselected | `task-7-full-unit.log` |
| Lint gate | `make lint` | 0; All checks passed | `task-7-lint.log` |
| Typecheck gate | `make typecheck` | 0; 0 errors / 0 warnings / 0 informations | `task-7-typecheck.log` |
| Whitespace gate | `git diff --check` | 0; no output | tool exit evidence |

A final self-review test change introduced one blank line after a docstring; `make lint` caught D202 (actual exit 2, `task-7-lint-spacing-failure.log`). It was removed and `make lint` rerun successfully. No unresolved lint/type failures.

### Behavioral coverage

`test_p3_loop_audit.py` has 14 unit cases and `test_loop_audit.py` has 23 PG cases:

- Serial items and while; parallel items; max bound, exact bound, ordinary/zero-round while exit; empty parallel items; exact one loop row and 0-based body indices; loop outputs equal the business collected output.
- Cursor `raise_on_max`, body contract failure, and truncated parallel dispatch followed by body failure: loop and run both failed, exact bound warning retained, no phantom body dispatch on parallel raise.
- Deterministic same-key parallel overlap: Barrier(3) proves all starts overlap, Events force committed finishes `[2,1,0]`; assertions match each row's inputs, output, index, error/status, timestamps and unique ID, including a failed middle instance.
- Conditional serial and parallel body: each chosen member has exactly its actual instance rows, and skipped alternatives have no row for that round.
- Serial and parallel parent loop → task child whose **own loop reuses the same loop/body keys**, on success and failure. Each child has independent run/root lineage and body indices; child entry index stays `None`; the matching parent instance keeps its own index and `sub_run_id`. All started rows close and pending host maps empty.
- Three actual ordinary cycle turns with fan-out: each cycle member has three independent rows; each join starts only after both branches finish; downstream exit starts after final join. No dispatch precise iteration/max_cycles assertions.
- Recorder start/finish outages leave business outputs unchanged and clean host/engine handles; a later run pairs correctly. An audit update failure deliberately leaves its persisted row `running`, without pretending it finished.
- Two concurrent executions of the same compiled loop definition: both observe their own loop row running during bodies; each ends with exactly its own 4 rows, and all scopes/host pending handles reset.

### Combined-path Task 5 follow-up

Extended the existing genuine offline Langfuse SDK fixture and fake BaseChatModel. Two parametrized tests execute actual `build_chatflow_graph` through `WorkflowAppRuntime._run` and `_stream`, including the real async node → `run_in_threadpool` → host bridge → registry → child LLM path. Assert session, creator, kind, trigger, root/parent linkage; exact exported generation span ID, root trace ID and token usage; `actual-upstream-chat`, `chatflow`, and subworkflow ancestry; invocation scope cleanup. Python sockets are denied by the reused offline fixture. This closes the combined-path regression requested by the Task 5 reviewer; it makes no live Langfuse platform claim.

### Coverage measurement

Commands:

```sh
uv run pytest -m unit tests/unit/workflow/test_p3_loop_audit.py tests/unit/workflow/test_loop_parallel.py tests/unit/workflow/test_fanout.py --cov=app.workflow --cov=app.services.workflow.db_run_recorder --cov-report=json:.superpowers/sdd/2026-09-25-workflow-p3-audit-run-tree/task-7-unit-coverage.json -q
COVERAGE_FILE=.superpowers/sdd/2026-09-25-workflow-p3-audit-run-tree/.coverage-task7-pg uv run pytest -m integration tests/integration/workflow/test_loop_audit.py --cov=app.workflow --cov=app.services.workflow.db_run_recorder --cov-report=json:.superpowers/sdd/2026-09-25-workflow-p3-audit-run-tree/task-7-pg-coverage.json -q
```

Both actual exits 0 (77 unit / 23 PG). Logs: `task-7-focused-coverage.log`, `task-7-pg-coverage.log`. Union of executed statement lines from both coverage JSON files, intersected with added production statements from `git diff --unified=0 -- app`, gives **105 / 106 = 99.06%**. Per-file details: `task-7-diff-coverage.json`; only uncovered added statement is `_LoopAudit.finish` defensive already-removed activation return. The unit-only measurement warns that host recorder was not imported; it is imported and fully covers its changed statements in the separate PG measurement. This is a coverage-scope warning, not a skipped PG test or missing host evidence.

## Files and self-review

Production: existing `_audit.py`, `nodes/base.py`, `nodes/loop_node.py`, `graph_builder.py`, `registry.py`, and host `db_run_recorder.py`. Tests: new `tests/unit/workflow/test_p3_loop_audit.py`, new `tests/integration/workflow/test_loop_audit.py`, and extended existing `test_p3_langfuse_offline.py`.

Self-review inspected the whole production diff and test assertions. Corrected the warning-on-drain gap through another RED/GREEN cycle. Strengthened the finish-run ordering test to **capture a boolean and assert after execution**, since an assertion raised inside the recorder itself would be swallowed by the required best-effort boundary. Existing ordinary-node tuple pairing, callback probes, output gates, business outputs and public signatures remain intact. No unrelated file changes. Tests use existing real compiler/registry/DB interfaces; local probe synchronization is the only concurrency control.

Remaining boundaries: controller owns independent review and overall P3 acceptance; Task 8 retention remains separate. P8 dispatch precise counts/warnings, checkpoint resume entry wiring and live Langfuse visibility are not claimed. No known outstanding implementation concern within Task 7.

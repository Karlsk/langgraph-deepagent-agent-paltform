# Task 5 — cooperative subworkflow deadlines

Status: DONE_WITH_CONCERNS (existing broad-suite SQLite ResourceWarnings; independent review remains with controller).
Base: `e6b33d0b35e682491755be8e0985ed6d040f870b`, branch `workflow-reimp`. Production workspace initially clean. Final commit: `882882587a0b9a4c9391ad1822b5d7bf7e59eb35` (`feat(workflow): enforce cooperative subworkflow deadlines`).
Authority: approved CONTRACT-v2 v2.5.0 §4.7/4.9/4.11/4.12, spec-p4 §4.4 / TC-P4-03, task-5-brief and handoffs. Used rdp-imp, TDD and verification-before-completion; no subagents.

## Implementation and scope

- `rules.py`: private monotonic absolute deadline ContextVar and context manager. Nested scopes take min(ancestor, own deadline), equality expires, finally resets token even on error. No deadline means no root features.timeout.
- `registry.py`: deadline scope begins before selected child definition resolution/compilation. Graph return is checked before successful output projection and finish_run. Parent pin/options, immutable selected facts, run lineage and public signatures preserved.
- `nodes/base.py`: check after start audit immediately before business execution, after actual execute return, and before returning channel updates. Expired results are never delivered as successful graph/run output. Existing failed-node diagnostic outputs remain paired with error; no new audit status or port.
- `graph_builder.py`: private pre/post guards around loop cursor, Send wrapper and finalize; route calculation and returned Send publication checked. Runnable composition retains native config/checkpoint propagation. No graph nodes, budget entries, loop channels or state structures added.
- `nodes/loop_node.py`: **necessary approved scope extension**, one import plus checks immediately before/after the audited step. Compiler outer guards alone run after `_audited_step` could have recorded success. Effective RED proved serial cursor and parallel finalizer could aggregate after expiry and still finish their logical audit successfully. Controller authorized this minimal extension during Task5; signatures/loop semantics unchanged.
- New tests: `tests/unit/workflow/test_subworkflow_deadlines.py` (23 cases) and `tests/integration/workflow/test_p4_deadline_audit.py` (4 cases).
- No new dependency, DB ownership adjustment, real network/LLM unit call, timeout thread, hard kill, P6 cancellation or public interface change.

## Actual RED / GREEN sequence

1. Before production edits, new deadline unit file: **16 failed, 1 passed, 2 skipped**. Missing private scope APIs and missing behavior produced the failures; compilation/start/business-return/publication/loop/registry-return cases wrongly succeeded. Existing top-level features.timeout non-enforcement passed and was retained. Two non-existent serial Send/finalizer combinations were later removed from the parameter matrix rather than kept as skips.
2. PostgreSQL first attempt was sandbox-denied, **2 errors**, exact endpoint remained 127.0.0.1:15449. Normal escalation allowed the owned resource; authorized RED was **2 failed**: serial completed success after overdue return, parallel peer row incorrectly success. Before release, root/child/caller/blocked rows were running, blocked finished_at null; actual sync work was not falsely declared complete.
3. Minimal four-file implementation: **16 passed, 1 failed, 2 skipped**. The remaining resolution injection had advanced the clock during parent compilation's contract lookup, before the actual child call deadline began. Restricted injection to parent run already started, without changing production: **17 passed, 2 skipped**. It now specifically measures child resolution latency.
4. Removed irrelevant skipped combinations and added real-grandchild/parallel-sibling/queued-loop regression cases: **21 passed**. These extra regression cases were initially GREEN on the implementation; no pretense that each was RED and no existing implementation was deleted to manufacture failures. Lint/typecheck passed; PG relevant selection corrected after one mistaken path (`test_p3_loop_audit.py` does not exist under integration, exit 4), then **27 passed**. Complete intermediate-source unit: **2831 passed, 358 deselected, 370 warnings**.
5. Self-review added aggregation-before-audit RED: first injection caught serial only (**1 failed, 1 passed**); parallel initial injection expired at dispatcher, where the existing outer guard already worked. Refined parallel injection to actual finalization using pre-existing collected state: **2 failed**, both logical audits had error=None. Real PG equivalent: **2 failed**, persisted loop success contradicted expired aggregation.
6. Added three lines to loop audit template. Final focused deadline/P3-loop suite with ResourceWarning and PytestUnraisableExceptionWarning promoted to errors: **37 passed**. Final PG deadline/P3 registry/P3 loop: **29 passed**. Final project unit **2833 passed, 360 deselected, 372 warnings**, all required static gates green.

## Real synchronous completion and isolation evidence

The real compiled fan-out starts a blocked business sibling and an expiring peer. The peer returns with deadline failure while the blocked sibling remains inside execute. An Event emitted after peer finish-node audit lets the test assert the root future is unfinished and no run finish has happened; the blocked node remains running. A separate root concurrently succeeds. Only after release does the blocked worker return, fail its post-execute check, and allow child/root finish_run. No successor executes, output is empty, pre-expiry successful start node stays successful.

The PostgreSQL equivalent verifies persisted states, caller sub_run_id, child parent/root linkage, final failed run/node rows, and zero successor invocation. This confirms installed LangGraph synchronous executor behavior really waits for running work; therefore no additional completion tracker was introduced. A second real graph checks short and long sibling subflow scopes independently: short fails at 1 second, already-started long child succeeds under its own 100-second deadline. Real grandchild case proves inherited 5-second ancestor wins over grandchild's 100 seconds. Serial and parallel max_concurrency=1 loops run only their first business item before expiry; later scheduled instances never execute business. No global time function is patched and no sleep is used.

## Exact commands, exits and logs

All commands run from repository root with `source .superpowers/sdd/2026-09-26-workflow-p4-subworkflow-contract/environment.sh`. PG commands also source `database-environment.sh` without displaying it. Logs below live in this report's directory. Tests use the already installed .venv and offline uv configuration. PG fixtures validate configured endpoint plus live current_database/current_user before destructive fixture setup; only the existing dedicated resource was used. No container deletion or historical reset performed.

| Log | Exact test/check command after environment setup | Exit / result |
| --- | --- | --- |
| `task-5-unit-red.log` | `uv run pytest -m unit tests/unit/workflow/test_subworkflow_deadlines.py -q --tb=short` | pytest failed: 16 failed/1 passed/2 skipped; shell wrapper also exited 1 because zsh `status` is read-only; subsequent wrappers use task5_exit |
| `task-5-pg-red.log` | `uv run pytest -m integration tests/integration/workflow/test_p4_deadline_audit.py -q --tb=short` | 1; sandbox socket denial, 2 errors |
| `task-5-pg-red-authorized.log` | same PG command with authorized escalation | 1; 2 failed |
| `task-5-unit-green-1.log` | same focused unit command | 1; 1 failed/16 passed/2 skipped |
| `task-5-unit-green-2.log` | same focused unit command | 0; 17 passed/2 skipped |
| `task-5-unit-green-3.log` | same focused unit command | 0; 21 passed |
| `task-5-pg-green-1.log` | `uv run pytest -m integration tests/integration/workflow/test_p4_deadline_audit.py tests/integration/workflow/test_p3_registry_audit.py tests/integration/workflow/test_p3_loop_audit.py -q --tb=short` | 4; incorrect last filename, no tests run |
| `task-5-pg-green-2.log` | `uv run pytest -m integration tests/integration/workflow/test_p4_deadline_audit.py tests/integration/workflow/test_p3_registry_audit.py tests/integration/workflow/test_loop_audit.py -q --tb=short` | 0; 27 passed |
| `task-5-unit-all.log` | `uv run pytest -m unit --cov=app --cov-report=json:.superpowers/sdd/2026-09-26-workflow-p4-subworkflow-contract/task-5-coverage.json --cov-report=term -q --tb=short` | 0; 2831 passed, intermediate source |
| `task-5-lint-1.log`, `task-5-typecheck.log` | `make lint`; `make typecheck` | both 0, intermediate source |
| `task-5-loop-audit-red.log`, `task-5-loop-audit-red-2.log` | `uv run pytest -m unit tests/unit/workflow/test_subworkflow_deadlines.py -k expired_aggregation -q --tb=short` | 1; first 1 failed/1 passed, refined 2 failed |
| `task-5-loop-pg-red.log` | `uv run pytest -m integration tests/integration/workflow/test_p4_deadline_audit.py -k expired_loop -q --tb=short` | 1; 2 failed |
| `task-5-focused-final.log` | `COVERAGE_FILE=.superpowers/sdd/2026-09-26-workflow-p4-subworkflow-contract/.coverage.task5.focused uv run pytest -m unit tests/unit/workflow/test_subworkflow_deadlines.py tests/unit/workflow/test_p3_loop_audit.py --cov=app --cov-report= -W error::ResourceWarning -W error::pytest.PytestUnraisableExceptionWarning -q --tb=short` | 0; 37 passed |
| `task-5-pg-final.log` | same corrected three-file PG command | 0; 29 passed |
| `task-5-unit-final.log` | `uv run pytest -m unit --cov=app --cov-report=json:.superpowers/sdd/2026-09-26-workflow-p4-subworkflow-contract/task-5-coverage-final.json --cov-report=term -q --tb=short` | 0; 2833 passed, 360 deselected, 372 warnings; 73.27s |
| `task-5-lint-final.log` | `make lint` | 0; all checks passed |
| `task-5-typecheck-final.log` | `make typecheck` | 0; 0 errors/0 warnings/0 informations |
| `task-5-gates-final.log` | `.venv/bin/python .superpowers/sdd/2026-09-26-workflow-p4-subworkflow-contract/task-5-evidence.py` (DB env sourced for credential scan only) | 0; public AST signatures unchanged, dependency/legacy/value/yaml gates no matches, diff check clean, added coverage verified |

`ruff format` ran only on the seven task files (first formatting changed only two new tests; final three-file formatting left all unchanged). Reproducible signature/gate/coverage/credential script is `task-5-evidence.py`; exact rg invocations are stored in that script. Existing samples/secret red-line tests were included in full project unit run. No production source changed after final checks.

## Coverage / archive / self-review

- Final source coverage comes from **directory `--cov=app`**. Added executable statements: **51 / 51 = 100%**; see `task-5-added-coverage-final.json`. No claim that overall app coverage is new-work-only: global app total is 87% rounded.
- Coverage files for every changed production module exceed 80%; final JSON contains exact percentages. Source hashes for all seven task files: `task-5-source-sha256.json`. This ties final gate results to the exact source even before commit SHA is filled below.
- Disposable password and URL-encoded variants were scanned/redacted before PG logs were read or archived. Final all-log manifest: `task-5-redaction-manifest.txt`; all scans found zero credential matches. Secret env file was never printed, archived or committed.
- Public WorkflowRunner, NodeDeps, RunRecorder, registry/node/compiler signatures unchanged; no new ports or DSL fields. Final signature comparison includes loop_node extension. No engine-to-host dependency. Deadline only lives in ContextVar, never business payload/state/outputs. Existing selected-version/default-edge behavior retains full regression suite coverage.
- Scope limitation is contractual: synchronous never-returning work still prevents completion, external side effects cannot be rolled back, top-level features.timeout/P6 cancellation remain out of scope.
- **Concern retained:** full broad coverage suite reports 372 warnings, including pre-existing SQLite unclosed database ResourceWarnings (Task4 fix1 had 373). This does not attribute each warning individually or suppress them. Task5 focused source/loop suite is clean with ResourceWarning/PytestUnraisableExceptionWarning treated as errors, and the PG suite is warning-free. Unrelated Session occupancy work remains Task6/7.
- Independent controller review still required; this report is implementation/self-review evidence, not independent acceptance. No push/merge. Parent owns container cleanup and final whole-P4 acceptance.

## Committed source

Commit `882882587a0b9a4c9391ad1822b5d7bf7e59eb35` contains only the seven code/test files; commit exit 0, staged diff check exit 0. Post-commit source SHA256 comparison matches every final-tested file, and `git status --short` is empty. Report/logs remain in the task workspace for controller archival. No production edits occurred between final tests and commit.

## Task 5 fix round 1/5 — review Important I1

Status: implementation and final gates complete; limited independent re-review pending. Base `882882587a0b9a4c9391ad1822b5d7bf7e59eb35`. Fix commit: `154c662282256a92e53daa89c51c317e569fd2f3` (`fix(workflow): retain deadline through child return preparation`). This section supersedes the original final-source statement above; the earlier tests/hashes remain evidence for their explicitly identified source.

Read `task-5-review.md` in full and used receiving-code-review before implementation. I1 is confirmed: the scope reset occurred before selected result fields were copied into the three-key envelope, so copying could consume the remaining timeout and still publish success to the parent. This is a missing return boundary within approved TC-P4-03, not a new timeout or cancellation feature.

### Change and behavior

- Only production change is in `registry.py`: the existing failed-result handling, completion log and envelope return now remain inside the same `_deadline_scope`. Python evaluates the entire return dictionary, including deep copies, before context-manager exit performs its existing deadline check and token reset. A comment documents this order.
- No public signature, return envelope shape, recorder interface, audit status, tracker, budget, cursor or selected-version behavior changed. No child audit is retrospectively rewritten.
- Added one unit and one real-PG regression in the existing Task5 test files. Both inject clock advancement only during registry output-field copy. A parent successor has an actual business counter. Checks require failed parent run/caller, empty parent output, no successor execution, deadline token reset, and preserved successful child run/node/output. PG also checks persisted parent/child linkage and caller sub_run_id.
- Controller's untracked `docs/changelog/workflow-reimp/evidence/p4-implementation/task-5/` archive was left untouched and was not staged.

### RED → GREEN and exact final commands

All commands used existing offline environment via `source .superpowers/sdd/2026-09-26-workflow-p4-subworkflow-contract/environment.sh`; PG additionally sourced `database-environment.sh` without printing it and used authorized escalation for the same guarded dedicated 15449 resource. No installation, reset, container cleanup or real network/LLM unit call.

| Log | Exact command after setup | Exit and result |
| --- | --- | --- |
| `task-5-fix1-unit-red.log` | `uv run pytest -m unit tests/unit/workflow/test_subworkflow_deadlines.py -k envelope -q --tb=short` | 1; **1 failed, 23 deselected**; actual parent success contradicted required failed |
| `task-5-fix1-pg-red.log` | `uv run pytest -m integration tests/integration/workflow/test_p4_deadline_audit.py -k envelope -q --tb=short` | 1; **1 failed, 4 deselected**, same bug through real recorder/database |
| `task-5-fix1-focused.log` | `COVERAGE_FILE=.superpowers/sdd/2026-09-26-workflow-p4-subworkflow-contract/.coverage.task5.fix1.focused uv run pytest -m unit tests/unit/workflow/test_subworkflow_deadlines.py tests/unit/workflow/test_p3_loop_audit.py --cov=app --cov-report= -W error::ResourceWarning -W error::pytest.PytestUnraisableExceptionWarning -q --tb=short` | 0; **38 passed**, no resource warnings |
| `task-5-fix1-pg.log` | `uv run pytest -m integration tests/integration/workflow/test_p4_deadline_audit.py tests/integration/workflow/test_p3_registry_audit.py tests/integration/workflow/test_loop_audit.py -q --tb=short` | 0; **30 passed**, 2.59s |
| `task-5-fix1-unit.log` | `uv run pytest -m unit --cov=app --cov-report=json:.superpowers/sdd/2026-09-26-workflow-p4-subworkflow-contract/task-5-fix1-coverage.json --cov-report=term -q --tb=short` | 0; **2834 passed, 361 deselected, 361 warnings**, 74.10s |
| `task-5-fix1-lint.log` | `make lint` | 0; all checks passed |
| `task-5-fix1-typecheck.log` | `make typecheck` | 0; 0 errors, 0 warnings, 0 informations |
| `task-5-fix1-gates.log` | `.venv/bin/python .superpowers/sdd/2026-09-26-workflow-p4-subworkflow-contract/task-5-fix1-evidence.py` | 0; public signatures unchanged, relevant rg gates zero hits, diff check clean, coverage and source fingerprints recorded |

`uv run ruff format app/workflow/registry.py tests/unit/workflow/test_subworkflow_deadlines.py tests/integration/workflow/test_p4_deadline_audit.py` formatted only the added unit assertion; two files unchanged. No implementation was removed to manufacture RED. Both new assertions failed on 8828825 before the production scope adjustment.

### Coverage, source and concerns

- Final coverage remains directory `--cov=app`. Registry file coverage **99.34%**; all **5/5 executable statements appearing on added/reindented diff lines** are covered (**100%**). This is a scope-only production edit, so the diff count includes existing statements moved into the scope; it is not a claim of five new behaviors. See `task-5-fix1-added-coverage.json` and full `task-5-fix1-coverage.json`.
- `task-5-fix1-source-sha256.json` fingerprints all seven Task5 files on the final fixed source; only registry and the two deadline test files changed in this round. `task-5-fix1-evidence.py` is the reproducible AST/gate/coverage/hash script against 8828825.
- Both RED logs and all final fix logs scanned for configured disposable password plus URL-encoded variants before archival. `task-5-fix1-redaction-manifest.txt` records zero matches; no secret env content printed or archived.
- Full suite retains **361 warnings**, including broad-suite SQLite ResourceWarnings; warnings were not individually attributed or globally suppressed. The focused deadline/P3 loop suite promotes both ResourceWarning and PytestUnraisableExceptionWarning to errors and is green; PG is warning-free. This is the same bounded warning concern from the earlier report, not a newly asserted clean whole-project resource lifecycle.
- I1 behavior is now covered with actual failed parent/previously successful child audit. Independent limited re-review belongs to controller. No push/merge or unrelated source/archive changes.

Fix1 committed-source verification: commit/staged diff-check exit 0; SHA256 fingerprints match all seven final-tested Task5 files after commit. Tracked worktree clean; only the controller-owned untracked Task5 evidence archive remains. Commit metadata saved as `task-5-fix1-commit.log`.

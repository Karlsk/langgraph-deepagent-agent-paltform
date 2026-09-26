# P4 Task 4 implementation report

Status: DONE_WITH_CONCERNS (existing broad-suite SQLite ResourceWarnings); implementation, final verification and commit complete. Independent review belongs to the controller.

## Scope and source

- Approved Task 4 brief and global/fixture/database handoffs in this directory; CONTRACT-v2 v2.5.0 §§4.7–4.12, 4.14, 4.17 and TC-P4-03/04. Existing EXP closure checked in api-exploration-1x.md. No Task 5 deadlines, new public endpoints, P5 output validator, reset maintenance commands, push or merge.
- Baseline: `3031ad6d4c9b36ab171e102968437616b5be96fe`; working tree clean on dispatch. Task 3 save normalization, transactional references, startup rebuild and historical validation views retained unchanged.
- Final source commit: 2e847813ce9c26b85eac3ce3e4a568bc7489a864.
- Used rdp-imp, Superpowers TDD and verification-before-completion; no subagents spawned.

## Implementation and files

- `app/workflow/registry.py`: `_registered_versions` preserves explicitly loaded facts independently of successful compilation. Invocation-local `_selected_versions(..., root=...)` deep-copies and validates tuple identities, isolates registries and restores contexts on exit. Direct execution snapshots loaded facts once, so publication or same-version replacement cannot alter active runs. `_ACTIVE_DEFINITION` supplies actual parent node pin; missing/mismatched pins and missing versions fail before child execution. Kind/cycle/root-counted depth reuse pure rules. Child return filters/copies only declared fields. Successful host snapshot compilations are reusable without publishing historical children as current definitions; lookup never treats cache as a snapshot source.
- Isolated compile view synchronizes subworkflow node outputs from the selected child snapshot, including complete nested FieldDef attributes. BaseNode's existing central gate checks the view. Original definition and audit YAML remain unchanged. Cache reuse requires both original definition equality and matching selected child output contracts. This private engineering choice was confirmed by controller; frozen public signatures unchanged.
- `app/services/agents/workflow_bridge.py`: current root still comes from three-table DB truth with original locking/refresh semantics; `_load_pinned_versions` materializes the complete `(id, version)` closure using hash/identity-verified immutable snapshots. All reads finish before registry invocation. No Session/database closure enters node workers. Historical root replay can use retained child snapshots after current deletion/recreation; current deleted-ID entry still raises WorkflowNotFoundError. Corrupt snapshots fail without YAML/cache fallback. Startup Task 3 projection rebuild retained.
- `app/workflow/cli.py`: loads both directories, rejects conflicting same-ID/same-version bodies, then registers facts in two phases; versions remain distinct and file order cannot overwrite a required old fact. Direct registration's existing reversible replacement behavior remains. Import moved to module level with module attribute access so existing tmp-path fixture isolation remains valid.
- `app/workflow/nodes/subworkflow_node.py`: documentation updated to describe selected historical compile contracts; execution still uses the frozen three-argument injected runner and unchanged BaseNode gate.
- New `tests/unit/workflow/test_version_pinning.py`, `tests/integration/workflow/test_version_pinning.py`; extended unit bridge/nesting tests, Fix-01 persistence and P3 loop/tracing fixtures; tracked `tests/fixtures/workflow/fix01/task_parent_loop.yaml` explicitly pins version 1. P3 coherent legacy seeding preserved, and its original audit assertions retained. Deliberately invalid/config-default validation fixtures remain deliberate invalid inputs.

## TDD evidence

All logs below are in this report's directory. Commands source `environment.sh`; PostgreSQL commands also source `database-environment.sh` without printing either credential values or connection URLs. `uv` therefore uses the supplied offline environment. Each pytest command uses `--tb=short`.

| Log | Exact pytest suffix after `uv run pytest` | Exit and finding |
|---|---|---|
| task-4-red.log | `-m unit tests/unit/workflow/test_version_pinning.py -q --tb=short` | 1: 8 intended assertion failures: old pin became latest, serial/parallel same-ID pins both chose latest, missing pin executed child, stale historical output type was applied, active publication redirected child, CLI old version overwritten, duplicate conflict accepted. An initial list-field fixture was too permissive and was replaced by a strict int-field historical declaration before this final RED. |
| task-4-host-red.log | `-m integration tests/integration/workflow/test_version_pinning.py -k 'cold_host or corrupt_snapshot' -q --tb=short` | 1: sandbox socket permission errors; not behavioral RED. Approved escalation kept the same isolated endpoint. |
| task-4-host-red-approved.log | same | 1: intermediate private-context rename broke the not-yet-adapted host; not counted as behavioral RED. |
| task-4-host-red-baseline.log | same | 1: 2 genuine baseline failures: fresh host registry returned new instead of old; corrupt snapshot did not fail. Chronology: core registry implementation had already been edited when this host baseline probe ran. Original HEAD registry was temporarily restored from git-show for this controlled probe, then the edited registry was restored in `finally`. This verifies the original host defect; it is not a claim that all host tests preceded every implementation change. No implementation was deleted to manufacture failure. |
| task-4-contract-red.log | `-m unit tests/unit/workflow/test_version_pinning.py -k full_contract -q --tb=short` | 0: 1 existing GREEN regression, despite filename; full nested contract/deep-copy/cache isolation did not require a second production change. |
| task-4-cache-red.log | `-m unit tests/unit/agents/test_workflow_bridge.py -k caches_successful -q --tb=short` | 1: successful host child snapshot was compiled twice. Fixed cache publication while retaining separate facts. |
| task-4-context-red.log | `-m unit tests/unit/workflow/test_version_pinning.py -k 'active_parent or serialization_failure' -q --tb=short` | 1: missing active parent raised zip ValueError, and failed snapshot serialization leaked `_ACTIVE_DEFINITION`. Fixed empty call-path construction and moved token installation immediately before paired try/finally. |
| task-4-context-green.log | `-m unit tests/unit/workflow/test_version_pinning.py tests/unit/agents/test_workflow_bridge.py -q --tb=short` | 0: 28 passed after both context fixes. |

Intermediate whole workflow unit regression: `task-4-regression-first.log`, exit 1, 49 failed/1807 passed. Failures were unadapted private selection names/pins, old recorder fixtures, and CLI's early-bound user-directory function importing real sample definitions instead of monkeypatched temporary fixtures. Fixed module attribute lookup, explicit fixture pins and tuple selection tests; no user config files changed. Follow-up targeted registry/recorder/bridge/CLI/version tests: 59 passed, exit 0.

Intermediate PostgreSQL focused run: `task-4-pg-focused.log`, exit 1, 60 passed/4 failed; all four failures were `test_task_subworkflow_owns_its_loop_and_resets_parent_iteration` combinations missing explicit version in directly registered P3 fixture. Added version 1 without changing audit assertions. No production guard relaxed.

## Verification

All command exits below are 0. Final production file SHA-256 identities and added executable-line coverage are in `task-4-changed-coverage.json`.

```text
uv run pytest -m unit --cov=app --cov-report=json:.superpowers/sdd/2026-09-26-workflow-p4-subworkflow-contract/task-4-coverage-final.json --cov-report=term -q --tb=short
2806 passed, 356 deselected, 342 warnings in 97.58s
```

Log: `task-4-unit-final.log`. Earlier complete pre-context-fix run: `task-4-unit.log`, 2802 passed/356 deselected/365 warnings, exit 0; superseded for final source by the command above. `--cov=app` avoids premature named-module imports.

```text
uv run pytest -m integration tests/integration/workflow -q --tb=short
297 passed in 109.52s
```

Log: `task-4-integration.log`. Complete workflow integration ran after host/cache/fixture changes, before the two final edge-only ContextVar fixes. Final-source relevant regression then ran:

```text
uv run pytest -m integration tests/integration/workflow/test_version_pinning.py tests/integration/workflow/test_loop_audit.py -q --tb=short
27 passed in 4.30s
```

Log: `task-4-pg-final-targeted.log`. Same guarded isolated PG endpoint throughout. Full integration includes historical snapshots, Fix-01 persistence, reference services, save contract, P3 audit and offline Langfuse SDK tests; no real LLM/external exporter calls.

```text
COVERAGE_FILE=.superpowers/sdd/2026-09-26-workflow-p4-subworkflow-contract/.coverage.task4.focused uv run pytest -m unit tests/unit/workflow/test_version_pinning.py tests/unit/agents/test_workflow_bridge.py tests/unit/workflow/test_registry_nesting.py tests/unit/workflow/test_registry_recorder.py tests/unit/workflow/test_cli.py --cov=app --cov-report= -W error::ResourceWarning -W error::pytest.PytestUnraisableExceptionWarning -q --tb=short
69 passed in 8.18s
make lint                  # All checks passed!
make typecheck             # 0 errors, 0 warnings, 0 informations
git diff --check           # empty output
```

Logs: `task-4-warning-focused.log`, `task-4-lint-final.log`, `task-4-typecheck-final.log`. First lint attempt (`task-4-lint-first.log`) exited 2 for 11 missing new-test docstrings; corrected. Earlier typecheck (`task-4-typecheck-first.log`) already passed.

Coverage: final unit-only added/changed executable lines versus baseline **116/118 = 98.31%**. Registry **286/288 = 99.31%**, CLI **88/92 = 95.65%**, subworkflow node **51/51 = 100%**, host bridge **79/80 = 98.75%**. Two changed uncovered lines are defensive missing-caller rejection and host closure duplicate-key skip; integration also exercises graph closure behavior but is not included in these reported unit coverage numbers. Coverage JSON: `task-4-coverage-final.json`; whole-app aggregate 87% is informational, not the Task 4 threshold. These are statement measurements, not an assertion of exhaustive interleaving coverage.


## Self-review and constraints

- Public WorkflowRunner, registry, NodeDeps and recorder signatures unchanged; `_selected_definitions` removed with all internal callers adapted.
- Same-ID different versions tested both serially and via native parallel fan-out channels; recorder version and YAML correspond to actually selected child versions.
- Active run tests update parent pin, publish new child and replace same-version fact while blocked; old run stays old, next run uses new. Scoped selection nesting, exceptional exit, registry identity and concurrent invocations tested.
- Missing pin/target, runtime chat kind and explicit private-version override refuse execution; existing cycle/depth and independent parent/child loop budget/audit tests remain.
- Runtime historical stale output declarations now see exact selected child contract, without rewriting stored history; central gate rejects missing/wrong-type child outputs. No pool/system/internal state added to results.
- Current root and descendants are detached Pydantic definitions; no DB callbacks in `_run_nested` or node code. `Session` ownership unchanged (a caller-owned session is never closed/rolled back just for execution). Business invocation runs outside definition locks.
- Added same-version duplicate conflict handling is restricted to CLI load collections; public registry replacement remains reversible and atomic. Registry latest lookup remains distinct from historical selection.
- Cache lookup compares definition plus effective subworkflow contracts. Facts are retained independently of compiled graphs. Failed compilation never populates cache; deletion clears registered facts and compile entries even for host-only snapshot cache entries.
- Cost: direct runs copy all loaded facts, and resolution constructs a private compilation view before cache comparison. This intentionally favors isolation; no performance speedup is claimed.

## Concerns and handoff

- Broad coverage still exposes SQLite ResourceWarnings in existing unit fixtures, consistent with Task 3's baseline-reproduced class. This report does not attribute every warning individually. Task 4 focused coverage with ResourceWarning and PytestUnraisableExceptionWarning treated as errors is clean. No global suppression or unrelated fixture edits.
- Deadline enforcement belongs to Task 5. Parent may add the deadline token beside `_ACTIVE_DEFINITION` using the same paired try/finally discipline; derive caller timeout from that immutable definition. New host `_load_pinned_versions` is reusable for internally selected historical roots; no new replay endpoint added.
- No known remaining Task 4 behavior defect. Independent review and final P4 acceptance still required; this report does not close all P4 tasks.
- Database container remains provisioned for controller cleanup. No resources created, switched or removed. Only fixture-guarded `127.0.0.1:15449/workflow_fix01_test` as `workflow_test` was used; fixture verified live database/user before resets. Full integration's existing history-reset tests were explicitly confirmed by controller as permitted isolated regression, not maintenance execution.
- Credential archival scan: task-4-redaction-manifest.json: 29 task artifacts scanned, zero configured password/URL-encoded matches. Final report and commit evidence included; no line-changing redaction needed.

## Fix round 1 — independent review I1 (default-route immutability)

Base: `2e847813ce9c26b85eac3ce3e4a568bc7489a864`. Fix commit: 6bcccc64bfbc44eaded8ad30df823b6c28b5756c. Scope is only Important I1 from `task-4-review.md`; the nonblocking host read-transaction observation is unchanged and belongs to controller/Task 7 performance review. No Session ownership/transaction edits and no public signatures changed.

### Reproduction and fix

Read the full independent review and receiving-code-review skill, then checked the implementation: ID-scoped `_default_edges` was read during `_resolve`, and cached entries compared only definition and child-output contracts. Before editing production code, added the review's two concrete route regressions to `tests/unit/workflow/test_version_pinning.py`:

- `test_old_version_cold_compile_keeps_its_default_route`: register child@1 route a→b, select old scope, publish child@2 route a→c, clear only compilation cache. The selected child@1 ran a,c,finish instead of a,b,finish. Also verifies old-version cold compilation outside a preexisting scope after repair, and current v2 still takes c.
- `test_active_parent_keeps_default_route_across_same_version_refresh`: parent start_run publishes the same child@1 body with route a→c using public `register_workflow`; the already-selected child's first run wrongly takes c. After repair the active run takes b and the next new run takes c, retaining reversible refresh behavior.

`task-4-fix1-red.log`: **2 failed, 17 deselected**, exit 1, failures are actual execution-log route assertions. `task-4-fix1-green.log`: identical command, **2 passed, 17 deselected**, exit 0.

```text
uv run pytest -m unit tests/unit/workflow/test_version_pinning.py -k 'default_route' -q --tb=short
```

Production changes are confined to `app/workflow/registry.py`:

1. `_registered_default_edges[(id, version)]` stores detached effective options beside registered definitions. `_default_edges[id]` remains only an inheritance default for new registrations, never an execution lookup. A known version retains its options when refreshed without an explicit replacement; explicit `default_edges` still replaces them. Failed eager compilation publishes neither definition nor options; existing atomic-registration failure regression remains green. Deletion removes per-version options.
2. `_selected_versions(definitions, *, root)` keeps its exact signature, but its private ContextVar tuple now includes copied versioned options. Definition/option capture happens under `_meta_lock`. Options from a different registered same-version body are not attached to supplied detached facts.
3. Direct execution uses ExitStack to enter that scope **inside the same lock acquisition that selects the root and registered facts**, then releases the lock before invoking business code. There is no old-definition/new-options interval between two lock blocks. Context exit, nesting and exceptional exit restore both definitions and options together.
4. Compile cache entries include effective options, and reuse checks those options as part of identity. Cold compilation uses invocation-selected options. An active old scope cannot overwrite the current option set's cached graph when its registered options have since changed.

Additional regressions were added after the two required REDs and stayed GREEN: an event-coordinated competing publisher at selection entry asserts coherent original output/route followed by refreshed output/route; a nested selection exception restores the outer old route and later new runs use the refreshed route. Caller mutation of the original default-edge dictionary is isolated. These test actual route/output behavior, not merely cache fields or version metadata.

### Final verification and coverage

Commands source `environment.sh`; PG additionally sources `database-environment.sh` without printing secrets. Exact scoped endpoint and fixture identity guard unchanged.

| Evidence | Command | Exit / result |
|---|---|---|
| task-4-fix1-focused.log | `uv run pytest -m unit tests/unit/workflow/test_version_pinning.py tests/unit/workflow/test_registry.py tests/unit/workflow/test_registry_nesting.py tests/unit/workflow/test_registry_recorder.py tests/unit/agents/test_workflow_bridge.py tests/unit/workflow/test_cli.py -q --tb=short` | 0; **112 passed**, 2.76s |
| task-4-fix1-unit.log | `uv run pytest -m unit --cov=app --cov-report=json:.superpowers/sdd/2026-09-26-workflow-p4-subworkflow-contract/task-4-fix1-coverage.json --cov-report=term -q --tb=short` | 0; **2810 passed, 356 deselected, 373 warnings**, 98.66s |
| task-4-fix1-pg.log | `uv run pytest -m integration tests/integration/workflow/test_version_pinning.py tests/integration/workflow/test_loop_audit.py -q --tb=short` | 0; **27 passed**, 5.60s, approved isolated PG escalation |
| task-4-fix1-lint.log | `make lint` | 0; all checks passed |
| task-4-fix1-typecheck.log | `make typecheck` | 0; 0 errors, 0 warnings, 0 informations |
| whitespace check | `git diff --check` | 0; empty output |

Complete workflow PG suite was not redundantly rerun for this registry-only fix; earlier 297-run evidence remains temporally identified above. All final-source unit, static checks and relevant PG tests passed. Existing broad-coverage SQLite warnings remain a recorded limitation; no blanket attribution or suppression introduced.

`task-4-fix1-changed-coverage.json` records exact source hash and added executable lines versus 2e847813: **31/31 = 100%**; final registry module **298/300 = 99.33%**. Remaining two uncovered lines are unchanged defensive branches. No claim of exhaustive scheduling/interleaving coverage.

### Fix self-review and delivery

- Audited all `_default_edges` reads: only registration inheritance uses the ID-scoped map; execution and cache identity use version/scope options.
- Both definition and option publication occur after successful build under the same lock; capture is also atomic. No business invocation executes while holding `_meta_lock`.
- New tuple member is private; `_resolve` still returns the original two-value public/private caller shape, and node lookup/stat queries retain BuildResult at index 1. No other consumers unpack the raw compile cache tuple.
- Old scoped compiles cannot replace a current different-option cache entry; subsequent public same-version refresh/new runs remain observable and reversible.
- Only registry source and Task 4 version-pinning tests are committed. Controller-owned untracked archival directory is untouched. No subagents, push, merge, new DB resources or maintenance reset commands.
- Credential scan for fix artifacts/report: `task-4-fix1-redaction-manifest.json`; zero matches verified before delivery. Commit evidence: `task-4-fix1-commit.log`.
- I1 implementation and regression work complete; limited independent re-review remains with controller. Broad-suite SQLite warnings and the unrelated Session/connection occupancy observation remain nonblocking recorded concerns.


## Fix round 2 — Task 6 bounded-pool audit starvation

Base: `68026b6649a3004a0c4a7f5537c3051f4a24aeb7`. Commit recorded below. This supersedes the earlier nonblocking connection-occupancy observation: Task 6 reproduced missing audit rows with a bounded pool, so controller authorized this focused bridge repair. Task 6 paused edits and PG checks during this work.

### Effective RED and root cause

Before changing production, reran Task 6's real PG acceptance test and captured `task-4-fix2-pool-red.log`: **1 failed**, exit 1 (2.43s). Business execution succeeded with the pinned historical output, but querying the root audit row failed; captured `workflow_recorder_failed` start_run/finish_run events reported pool TimeoutError. The shared recorder/host engine has pool_size=1 and max_overflow=0. `_refresh_current_definition` released its own read scope, then `_load_pinned_versions` started a fresh implicit Session transaction which retained that connection during execution, starving recorder writes.

Before production edits, the new unit scope regression also failed effectively: `task-4-fix2-lock-red.log`, **1 failed, 13 deselected**, exit 1 (2.70s), because refresh ran outside the asserted outer scope. Neither RED was generated by removing production behavior.

### Implementation and ownership boundaries

Only `app/services/agents/workflow_bridge.py` changed in production. `_execute_current_workflow_details` encloses current refresh and complete pinned-snapshot materialization in the existing root `_workflow_lock`. The nested same-root refresh reuses this scope. Its owned read transaction and connection are released before selection execution, tracing, recorder callbacks, or business nodes. The shared guard already rejects pending writes, assigned write transactions, explicit Session transactions, and active borrowed Connection transactions without ending them; this fix preserves those guards instead of adding unconditional Session rollback or close. Borrowed external connection ownership remains with its caller. Public signatures, registry semantics, deadline behavior and store implementation are unchanged.

Own test changes are restricted to existing bridge unit tests and Task 4 PG version-pinning tests. They cover lock-held refresh/snapshot reads and unlocked actual PythonNode invocation; pending/flushed/Core caller writes remaining committable; explicit and external transactions remaining active after refusal; clean implicit reads ending with restored bind; and corrupt snapshot exceptions clearing owned scope. The Task 6 bounded-pool test verifies real root/child audit linkage and pinned output with one available connection.

### Final verification

All commands sourced `environment.sh`; PG commands additionally sourced `database-environment.sh` without printing credentials. Only the already-owned guarded `127.0.0.1:15449/workflow_fix01_test` resource was used, with no concurrent PG checks, maintenance reset commands, guard changes or resource changes.

| Evidence | Exact command | Exit / result |
|---|---|---|
| task-4-fix2-pool-red.log | `uv run pytest -m integration tests/integration/workflow/test_p4_contract_acceptance.py::test_host_pin_and_real_audit_share_bounded_pool -q --tb=short` | 1; **1 failed**, 2.43s, before production fix |
| task-4-fix2-lock-red.log | `uv run pytest -m unit tests/unit/agents/test_workflow_bridge.py -k finishes_under_lock -q --tb=short` | 1; **1 failed, 13 deselected**, 2.70s, before production fix |
| task-4-fix2-bridge.log | `uv run pytest -m unit tests/unit/agents/test_workflow_bridge.py -q --tb=short` | 0; **14 passed**, 2.10s |
| task-4-fix2-pool-green.log | `uv run pytest -m integration tests/integration/workflow/test_p4_contract_acceptance.py::test_host_pin_and_real_audit_share_bounded_pool -q --tb=short` | 0; **1 passed**, 2.89s |
| task-4-fix2-pg.log | `uv run pytest -m integration tests/integration/workflow/test_version_pinning.py tests/integration/workflow/test_fix01_persistence.py tests/integration/workflow/test_p4_contract_acceptance.py::test_host_pin_and_real_audit_share_bounded_pool -q --tb=short` | 0; **36 passed**, 5.13s |
| task-4-fix2-unit.log | `uv run pytest -m unit --cov=app --cov-report=json:.superpowers/sdd/2026-09-26-workflow-p4-subworkflow-contract/task-4-fix2-coverage.json --cov-report=term -q --tb=short` | 0; **2835 passed, 368 deselected, 372 warnings**, 99.28s |
| task-4-fix2-lint.log | `make lint` | 0; all checks passed |
| task-4-fix2-typecheck.log | `make typecheck` | 0; 0 errors, 0 warnings, 0 informations |
| whitespace check | `git diff --check` | 0; empty output |

No unnecessary complete PG suite rerun. Existing broad unit SQLite ResourceWarnings remain disclosed; no suppression or blanket individual attribution. Final production source SHA-256: `4fe3a9ca4e1bf466495382d60a0bece36d11c92aafa0d45230550ba4da9c20dc`. `task-4-fix2-changed-coverage.json` records **5/5 changed executable lines covered**, bridge module **80/81 = 98.77%**.

Task 6-owned `tests/integration/workflow/test_p4_contract_acceptance.py` remains untracked and unmodified, explicitly excluded from this commit. Tested SHA-256: `4c3fb6f1abf409c6be1e8123a7a9d68af27e65fc3ce717b6a48ba98438382448`. Controller resumes its broader acceptance after independent review.

### Self-review and remaining concerns

- Root lock covers both current-definition and historical snapshot loading; business invocation begins after release. No database callback is introduced into node threads.
- No unconditional cleanup of caller-owned write or explicit transactions; real PG regressions prove ownership survives refused host selection.
- Missing/corrupt snapshot exit unwinds the same existing scope. Only adapter-owned resources are released; borrowed external connections remain caller-owned.
- This repair changes no frozen interfaces and does not expand deadline or registry work. Only three own code/test files are committed; report/logs remain controller evidence.
- Remaining concern is the previously recorded broad SQLite warning class. Independent review and Task 6 acceptance remain controller responsibilities. No known remaining defect in this focused fix.
- Credential scan and delivery evidence: `task-4-fix2-redaction-manifest.json` and `task-4-fix2-commit.log`.

Fix round 2 commit: `0ad32cf58fb1180ad503f7f277643258bb91c239`. Post-commit source hashes unchanged; working tree has only the untracked Task 6 acceptance test. Final credential scan: 12 artifacts, zero matches, no redaction needed.

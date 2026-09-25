### Spec Compliance

- ✅ **Spec compliant for Task 3.** No missing, extra, or misunderstood Task 3 production behavior found in `c94d836..e6c6a1a`. The review package contains one atomic commit, `e6c6a1a`; API writer removal and adapter injection are in that same diff (`app/workflow/api.py:573`, `app/main.py:196`).
- ✅ Frozen public registry signature remains `execute_workflow(workflow_id, payload, *, version=None, run_ctx=None) -> RunResult` (`app/workflow/registry.py:232`), consistent with `docs/changelog/workflow-reimp/CONTRACT-v2.md:758`. The unchanged port methods remain void and match the binding brief (`app/workflow/ports.py:55`). `_run_nested` retains the existing three-key envelope (`app/workflow/registry.py:393`). No new public graph contract or engine-to-host import is introduced by the changed engine imports (`app/workflow/_audit.py:8`, `app/workflow/nodes/base.py:23`, `app/workflow/registry.py:40`).
- ✅ Root identity is created before initial-state construction, normalized inputs are deeply detached after validation, and only state run/trace IDs are overwritten (`app/workflow/registry.py:254`, `app/workflow/registry.py:266`). Initial-input rejection returns failed without reaching either run recorder call; ordinary execution failures close an already-started run (`app/workflow/registry.py:304`, `tests/unit/workflow/test_registry_recorder.py:126`).
- ✅ Every ordinary BaseNode invocation wraps execution and output validation with paired recorder calls, with private metadata reset in `finally` (`app/workflow/nodes/base.py:94`). The current task correctly leaves logical LoopNode activation to Task 7; unchanged subworkflow-node code needs no edit because linkage is established by the registry before calling the child (`app/workflow/registry.py:378`).
- ✅ Selected version and complete definition YAML derive from the exact resolved definition, without host-store import/refetch (`app/workflow/registry.py:505`). The same selected root is returned through the bridge for API metadata (`app/services/agents/workflow_bridge.py:117`, `app/workflow/api.py:599`). The barrier test proves overlapping runs retain the original full snapshot through registry replacement (`tests/unit/workflow/test_registry_concurrency.py:18`).
- ✅ Existing registration/resolve locks protect metadata only (`app/workflow/registry.py:181`, `app/workflow/registry.py:465`); graph invocation remains outside them (`app/workflow/registry.py:280`). CLI/no-recorder branches remain valid (`app/workflow/registry.py:273`, `app/workflow/nodes/base.py:102`).
- ✅ Requested test areas are exercised by new recorder/concurrency modules, existing nesting/graph-builder suites, API tests, and real database integration. The brief's “as required by actual wiring” does not require touching `subworkflow_node.py` or adding redundant tests in the existing nesting/graph-builder files: the new tests drive those real paths (`tests/unit/workflow/test_registry_recorder.py:135`, `tests/integration/workflow/test_p3_registry_audit.py:18`).

### Strengths

- Real LangGraph/PG tests prove root and child rows, failed-child linkage, child payload identity, and closed node rows; they are not merely mocked callback assertions (`tests/integration/workflow/test_p3_registry_audit.py:18`). The adapter consumes immutable context-local tuples and updates by persisted primary key, opening a fresh Session per action (`app/services/workflow/db_run_recorder.py:204`, `app/services/workflow/db_run_recorder.py:265`, `app/services/workflow/db_run_recorder.py:287`). Start and finish now execute in the same worker wrapper (`app/workflow/nodes/base.py:110`, `app/workflow/nodes/base.py:130`).
- Best-effort failure handling applies to all four port calls; the safe logging helper retains source locations while preventing the host processor/stdlib fallback from recovering SQL payloads from the active original exception (`app/workflow/_audit.py:23`, `app/workflow/_audit.py:43`). Tests cover all four injected failures and a real host logging pipeline canary (`tests/unit/workflow/test_registry_recorder.py:87`, `tests/unit/workflow/test_registry_recorder.py:172`).
- Child lineage is assigned before `execute_workflow`, including missing-child exceptions and failed child results (`app/workflow/registry.py:378`, `tests/unit/workflow/test_registry_recorder.py:135`). Legacy parent logs remain available without prefixed child flattening (`tests/unit/workflow/test_registry_recorder.py:169`).
- The API replacement test patches the obsolete writer to raise, executes the actual API, and verifies exactly one completed recorder-owned row with creator, trace, and snapshot (`tests/unit/workflow/test_api.py:2063`). The composition root captures a Session factory, not a request Session (`app/main.py:198`).

### Issues

#### Critical (Must Fix)

- None found.

#### Important (Should Fix)

- None found within Task 3.

#### Minor (Nice to Have)

- **M1 — unresolved auxiliary test failure, provenance unknown.** `.superpowers/sdd/2026-09-25-workflow-p3-audit-run-tree/task-3-workflow-coverage.log:191` records `KeyError: 'pydantic.root_model'` during the startup test's runtime import of `app.main` (`tests/unit/workflow/test_server_bootstrap.py:94`); the command finishes with `1 failed, 1693 passed` at log line 209. This is a test-execution import failure, not a collection failure (1694 tests were collected). Its stack does not establish a defect in the new recorder, and the required final unit run plus isolated startup test pass, so it is not a demonstrated Task 3 blocker. It nevertheless prevents calling all attempted validation pristine. Retain it for final acceptance/targeted import-state diagnosis if it recurs; do not label it pre-existing or report the coverage command as passed. The implementation report is honest and explicit about this limitation (`task-3-report.md:64`). The 99% measured coverage is usable as measured coverage, not as evidence of a green auxiliary suite.

### Tests and bounded dependency checks

- Read the 1292-line review package exactly once in three sequential, nonoverlapping parts. No git commands, suite reruns, or code probes were run. Only this report file was written.
- Checked existing adapter pairing/session ownership because the new wrapper depends on invocation-local row state: `app/services/workflow/db_run_recorder.py:198` through `:323`. No shared mutable row stack or broadcast update found.
- Filled diff-context gaps in registry construction, registration, `_run_nested`, and resolution to verify shared recorder injection, lock boundaries, lineage, and snapshot pinning (`app/workflow/registry.py:130`, `:319`, `:452`). These unchanged function portions were absent/cut off in the supplied hunks; no broad source crawl was performed.
- Checked frozen port definitions and the current v2 contract for signature compatibility (`app/workflow/ports.py:52`, `docs/changelog/workflow-reimp/CONTRACT-v2.md:729`). Checked the existing startup test and a focused workflow-test search for module-cache manipulation to assess M1; this did not establish its cause. Checked LoopNode/graph-builder call sites solely to locate the explicit Task 7 boundary (`app/workflow/nodes/loop_node.py:214`, `app/workflow/graph_builder.py:549`).
- Inspected recorded RED evidence: targeted 12 failures/215 passes (`task-3-red.log:913`), corrected default/snapshot-metadata RED 2 failures (`task-3-corrected-red.log:171`), PG RED 2 failures with zero node rows (`task-3-pg-red.log:223`), and host logging canary RED (`task-3-log-boundary-red.log:38`). These failures correspond to the new behavioral assertions; the invalid first default fixture was disclosed and subsequently corrected.
- Inspected final recorded results: targeted **230 passed** (`task-3-green.log:5`), PG **2 passed** (`task-3-pg-green.log:2`), full unit **2644 passed, 236 deselected** (`task-3-full-unit.log:137`), lint **All checks passed** (`task-3-lint.log:2`), typecheck **0 errors, 0 warnings** (`task-3-typecheck.log:2`), isolated startup **1 passed** (`task-3-bootstrap-isolated.log:2`). No warning summary or failure is present in the final required-suite evidence examined. These are inspected implementer runs, not reviewer reruns.

### Unresolved cross-task checks

- ⚠️ **Task 4, intentionally upcoming:** chat/session identity is not implemented or proven by this diff. The bridge now accepts `run_ctx` (`app/services/agents/workflow_bridge.py:139`); Task 4 must construct actual detached chat inputs and session/creator identity and prove persistence through that entry. API identity completion does not imply chat completion.
- ⚠️ **Task 5, intentionally upcoming:** real Langfuse SDK callback binding, trace/span/token enrichment, version fallback and callback-token cleanup remain unverified. This diff supplies private run/node contexts and tests direct metadata enrichment (`tests/unit/workflow/test_registry_recorder.py:195`), not SDK acceptance. Task 5 must verify real callback timing and metadata availability in actual node workers; `_RUN_CONTEXT` is deliberately reset before `finish_run` (`app/workflow/registry.py:289`).
- ⚠️ **Task 7, intentionally upcoming:** logical loop activation across cursor ticks, iteration metadata, exact warning shape, and real Send/fan-out overlap for repeated `(run_id, node_key)` still require Task 7/final acceptance. The wrapper plus immutable adapter stack supports ordinary per-invocation pairing, and PG tests prove nested workers, but those two PG tests do not prove repeated-key fan-out or cross-tick logical-loop closure (`tests/integration/workflow/test_p3_registry_audit.py:18`, `app/workflow/nodes/loop_node.py:214`). Preserve run-local activation handles and keep compile-only barriers unaudited.

### Assessment

**Task quality: Approved.**

**Reasoning:** The implementation meets the bounded Task 3 requirements with real worker/database evidence, atomic writer replacement, safe recorder failure isolation, and preserved interfaces. M1 is an honestly disclosed unresolved auxiliary validation issue; Tasks 4/5/7 remain explicit future acceptance obligations, not completed claims.

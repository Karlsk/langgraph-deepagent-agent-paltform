# P6-03 Task 0 implementation report

Status: **DONE_WITH_CONCERNS / READY_FOR_REVIEW**. EXP-P6-03 remains **OPEN**. Only Task 0 exploration was implemented. The controller owns independent SPEC/QUALITY review and eventual CLOSED status; none of TC-P6-03-01..06 is accepted by this report.

Baseline: `workflow-reimp@f7765fdc3596b72d45d38ce7370f485efa5b5628`. Source/installed dependency fingerprints are in `installed-dependencies-02.log`. `git diff baseline -- app agent-web/src uv.lock agent-web/package.json agent-web/package-lock.json` is empty. No product edits, dependency installation, real LLM/network, app.main/lifespan imports, service/DB startup, retained DB/public row writes or prior scratch/resource cleanup occurred.

## Built

- `tests/unit/workflow/test_snippet_exploration.py`: 16 actual installed-Pydantic/formal-ref tests. Seven node-type cases prove absent versus explicit-null/falsy/nested declaration defaults, unknown config retention and JSON wire reparsing without changing ordinary model_dump. Empty-target component parsing uses the actual frozen model field annotations/FieldInfo before real-node assembly; ordinary empty-definition rejection remains intact. The one-pass test-local path recipe covers internal nodes, an external binding into a conflicting original target key, parent/child full bindings, escapes, nested/duplicate refs, formal runtime positions and static/default/label preservation. Malformed shape/empty segments use the original extract/parse exceptions. The original rewrite helper remains unchanged and is asserted as a different negative control.
- `agent-web/tests/components/workflow-snippet-selection-exploration.spec.ts`: three genuine mounted VueFlow DOM tests for Control multi-click selection, Shift pointer box selection and d3 mouse drag/layout projection. Browser geometry only is supplied by a Happy DOM fixture. No VueFlow selection/position event is manually emitted. Selection is derived with a watch of getSelectedNodes, separate from configuration focus and an unsaved textarea draft. Existing applyV2Graph proves temporary selected/dimensions do not enter DSL.
- New per-round `/private/tmp/p6-03-env.sh`, Python/Node offline guards, exact isolated-worker bootstrap, refusal smoke sources and provenance runner, with public safe copies under `evidence/p6-03/exp/`. The original archived P6-01B shell/guard templates supplied mandatory values. Earlier wrappers were preserved. P6_ALLOW_PG=0 applies to all backend runs. Credential-bearing private environment files were not read or copied in Task 0.
- `p6-03-exploration.md` and an OPEN/READY_FOR_REVIEW append to `api-exploration-1x.md`. CONTRACT-v2, p6-progress, approvals and controller-owned records are untouched.

## Actual commands and results

Every backend command is preceded by `source /private/tmp/p6-03-env.sh`; every frontend command runs in agent-web with the same local guard preload. Exact argv/cwd, true exit code, source snapshots/SHA-256 and raw stdout/stderr are in corresponding `.command.json`/`.log` artifacts.

| Accepted command / evidence label | Result |
| --- | --- |
| `P6_ALLOW_PG=0 uv run python /private/tmp/p6-03-guard-smoke.py` / guard-smoke-final | exit 0; 17 refusal/inherited-worker checks, no outward I/O |
| `node /private/tmp/p6-03-frontend-smoke.cjs` / frontend-guard-smoke-final | exit 0; 14 refusal/inheritance checks, including shell injection, alternate launcher/command, missing Node/Python preload and actual guarded Node→Python child |
| `P6_ALLOW_PG=0 uv run pytest tests/unit/workflow/test_snippet_exploration.py -m unit -v` / probe-backend-01 | exit 0; 16 passed; exact probe snapshot retained |
| `P6_ALLOW_PG=0 uv run pytest -m unit` / final-unit | exit 0; 3621 passed, 442 deselected, 4 warnings; all 3605 unchanged existing cases plus 16 new cases |
| `P6_ALLOW_PG=0 make lint` / baseline-lint | exit 0; all checks passed |
| `P6_ALLOW_PG=0 make typecheck` / baseline-typecheck-02 | exit 0; 0 errors, 0 warnings |
| `npm test -- tests/components/workflow-snippet-selection-exploration.spec.ts --maxWorkers=2` / probe-frontend-05 | exit 0; 3 passed; final fixture shape was subsequently checked in full/coverage runs |
| `npm test -- --maxWorkers=2` / frontend-full-final | exit 0; 971 passed in 94 files, including all 968 unchanged existing cases plus 3 new cases |
| `npm run type-check -- --force` / frontend-type-force-02 | exit 0; forced full TypeScript check, including tests |
| `npm run build` / frontend-build-02 | exit 0; vue-tsc plus Vite production bundle |
| focused Python probe with coverage / backend-probe-coverage | exit 0; 138/139 statements, 99.28%; uncovered scalar return in local recursive recipe |
| focused installed Vitest V8 coverage / frontend-probe-coverage | exit 0; three tests pass, but test modules are excluded by installed coverage provider, resulting report `{}`; no frontend line-coverage percentage is asserted |

Task 0 adds test-only exploration, with no changed production executable-line denominator. The empty frontend coverage measurement cannot prove a numeric threshold for the test source. Product per-file ≥80% changed-line gates remain required in later TC cards; this report does not substitute test counts or backend coverage for frontend product coverage.

## Preserved failed attempts and diagnosis

These are exploratory/environment failures, never manufactured product RED:

- `baseline-unit`: exit 1, 21 failed / 3584 passed / 442 deselected. All failures were the new subprocess guard refusing existing sandbox `_spawn`'s exact `[sys.executable, '-I', sandbox_worker.py]`, whose minimal PATH environment intentionally ignores inherited sitecustomize. Investigation read the original worker's imports/builtins and frozen spawn path. No product sandbox or old test was altered. The narrow verification-only Popen adapter validates exact argv/environment/source SHA and launches a fixed source-hashed audit bootstrap, which runs the unchanged worker via runpy. Every isolated child executes actual DNS/socket/subprocess refusal assertions before worker startup; extra argv, isolated arbitrary `-c`, altered environment and socket imports are rejected. The original failing case passed in baseline-sandbox-recheck, then full unit passed.
- `probe-frontend-01`: exit 1 before Vitest; the first Node child guard denied npm's fixed local shell script. Only exact Vitest/vue-tsc/Vite script forms were admitted, with injection/alternate-command refusal probes. No general shell allowance.
- `probe-frontend-02`: exit 1, three failures: reading getSelectedNodes in nodesChange saw the prior selection (before default apply), the probe named a nonexistent adapter export, and default drag threshold starts its baseline at the first move. The installed source confirmed the sequencing. The local recipe now watches derived selection, uses existing applyV2Graph and explicitly sets zero threshold for the drag case while retaining normal threshold for click cases.
- `probe-frontend-03`: exit 1, one failed click assertion after globally using zero drag threshold; the installed onSelectNode guard explains why. The final recipe keeps default click threshold and changes it only for the drag test.
- `probe-frontend-04`: exit 1, one assertion included initialization dimension events. Final measurement setup clears only those already-completed initialization events before any user gesture; all user selection changes still must be select events.
- `baseline-typecheck`: exit 2, 349 missing-import errors/13 warnings. The Node guard denied pyright's local Python sys.path query. Only the installed project interpreter with preserved Python bootstrap and no isolated flags was allowed. Node→Python DNS refusal smoke passed, then make typecheck had zero errors/warnings.
- `installed-dependencies`: exit 1 because platform.platform implicitly spawns uname, denied by the guard. Replaced only that reporting call with os.uname; no process allowance was widened; installed-dependencies-02 passed.
- `frontend-type-force` / `frontend-build`: exit 2 because the test fixture's ResizeObserverEntry omitted three typed size properties. The final test supplies all properties, then forced typecheck/build and full frontend pass.

## Provenance, warnings and limitations

Accepted final guard/baseline/probe runs snapshot wrapper, guards, worker bootstrap, smoke, runner and test sources before execution, with SHA-256 per manifest. All referenced source snapshot hashes were checked against retained bytes. The unchanged worker fingerprint is `ab38ea71b9e258ac162ef2fa10c254d847f72ba78aef014439cac11d2a5e17ba`; installed VueFlow implementation is `af9f5185ec82dccb1d1625b691e0ee0f8038dc04dfbcb889b77ad7684ec3f0ec`. Installed versions: Pydantic 2.11.1, VueFlow 1.48.2, Vue 3.5.41, Vitest 3.2.7, Happy DOM 20.11.2; the complete version/hash set is archived.

First-attempt provenance limitation: the first runner version snapshotted test sources but omitted per-command guard/smoke/wrapper/runner snapshots. The initial network/Node guard bytes were preserved separately before their first edit (`network-guard-attempt-01.py.txt`, `frontend-guard-attempt-01.cjs.txt`), and earlier smoke ancestry is the archived P6-02 task-4 guard-smoke-full template plus the original creation command. The initial `guard-smoke` command's exact smoke file was subsequently overwritten and no contemporaneous durable first-run snapshot tied to that command remains. Its raw log/command/exit are retained, but exact first-smoke-source provenance cannot be asserted. `guard-smoke-02` likewise predates the expanded runner; its then-current source was retained separately before later edits. Final accepted smoke and suites have complete contemporaneous manifests. No reconstruction is represented as a contemporaneous source snapshot.

The first full backend baseline has complete unchanged-product provenance from the baseline git commit, but its guard provenance is the retained initial variant rather than a contemporaneous per-command source manifest. The accepted full rerun uses the complete final manifest. Frontend baseline means all unchanged existing files exercised by the final full run, not a separate pristine checkout; existing source is unchanged relative to baseline.

Existing warnings remain explicit: four create_react_agent LangGraph deprecations, Node localstorage-file warning, existing VueFlow container/CSS warnings and stubbed el-pagination/router-view component warnings. The new mounted tests share the existing Happy DOM VueFlow CSS warning; geometry is supplied, CSS rendering is not asserted. Earlier probe-only invalid-prop/deprecated-useVueFlow warnings disappeared after using the installed default Shift binding/id API. Production bundle retains two existing @vueuse PURE-comment warnings and >500 kB chunk warning. No warning is claimed resolved outside the new probe setup.

These probes prove dependency/local recipe feasibility, not browser pixel-perfect interaction, product API/transaction read-only behavior, namespace/type/topology validity or eventual copy/paste product acceptance. No PG/real integration suite is appropriate for Task 0. Formal ref parser acceptance is not namespace proof. Isolated-worker auditing is verification instrumentation with exact fixed worker/source constraints, not a general security guarantee for arbitrary native programs.

## Self-review

Checked approved Task 0/global constraints against each probe; real installed types/helpers/VueFlow were used, no product helper or frozen signature changed, old helper negative-control result remains different, empty full-definition rejection remains intact, selection does not mutate source DSL/configuration draft, only layout changes after real drag. Inspected owned staged source/doc diff and ran `git diff --cached --check` excluding raw `.log` artifacts (exit 0). The full staged whitespace check emits diagnostic trailing-space/blank-EOF warnings from verbatim tool logs; those raw bytes are preserved rather than normalized. `diff-check-source` records the exact exclusion and exit; no product/lock/manifest/approval/status file changes. Explicit staging is limited to the two probes, exploration record/index and exp evidence directory. No controller evidence or private wrapper is staged. Product implementation and EXP CLOSED stay with controller after independent review.

Implementation commit is the commit containing this report; its hash is returned to the controller after explicit staging/commit. No push/merge/deploy/reset.

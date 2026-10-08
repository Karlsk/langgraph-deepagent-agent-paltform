# P6-03 Task 0 implementation report

Status: **DONE_WITH_CONCERNS / READY_FOR_REVIEW**. EXP-P6-03 remains **OPEN**. Only Task 0 exploration was implemented. The controller owns independent SPEC/QUALITY review and eventual CLOSED status; none of TC-P6-03-01..06 is accepted by this report.

Baseline: `workflow-reimp@f7765fdc3596b72d45d38ce7370f485efa5b5628`. Source/installed dependency fingerprints are in `installed-dependencies-02.log`. `git diff baseline -- app agent-web/src uv.lock agent-web/package.json agent-web/package-lock.json` is empty. No product edits, dependency installation, application/service/DB startup, retained DB/public row writes or prior scratch/resource cleanup were initiated. Commands were intended as local-only, with no real LLM or outward network requests intended. Independent reviews showed the historical guard was incomplete, so its observations cannot prove categorical historical zero network I/O; see fix round 1 below.

## Built

- `tests/unit/workflow/test_snippet_exploration.py`: 16 actual installed-Pydantic/formal-ref tests. Seven node-type cases prove absent versus explicit-null/falsy/nested declaration defaults, unknown config retention and JSON wire reparsing without changing ordinary model_dump. Empty-target component parsing uses the actual frozen model field annotations/FieldInfo before real-node assembly; ordinary empty-definition rejection remains intact. The one-pass test-local path recipe covers internal nodes, an external binding into a conflicting original target key, parent/child full bindings, escapes, nested/duplicate refs, formal runtime positions and static/default/label preservation. Malformed shape/empty segments use the original extract/parse exceptions. The original rewrite helper remains unchanged and is asserted as a different negative control.
- `agent-web/tests/components/workflow-snippet-selection-exploration.spec.ts`: three genuine mounted VueFlow DOM tests for Control multi-click selection, Shift pointer box selection and d3 mouse drag/layout projection. Browser geometry only is supplied by a Happy DOM fixture. No VueFlow selection/position event is manually emitted. Selection is derived with a watch of getSelectedNodes, separate from configuration focus and an unsaved textarea draft. Existing applyV2Graph proves temporary selected/dimensions do not enter DSL.
- New per-round `/private/tmp/p6-03-env.sh`, Python/Node offline guards, exact isolated-worker bootstrap, refusal smoke sources and provenance runner, with public safe copies under `evidence/p6-03/exp/`. The original archived P6-01B shell/guard templates supplied mandatory values. Earlier wrappers were preserved. P6_ALLOW_PG=0 applies to all backend runs. Credential-bearing private environment files were not read or copied in Task 0.
- `p6-03-exploration.md` and an OPEN/READY_FOR_REVIEW append to `api-exploration-1x.md`. CONTRACT-v2, p6-progress, approvals and controller-owned records are untouched.

## Original commands and results (historical guard superseded in fix round 1)

Every backend command is preceded by `source /private/tmp/p6-03-env.sh`; every frontend command runs in agent-web with the same local guard preload. Exact argv/cwd, true exit code, source snapshots/SHA-256 and raw stdout/stderr are in corresponding `.command.json`/`.log` artifacts.

| Accepted command / evidence label | Result |
| --- | --- |
| `P6_ALLOW_PG=0 uv run python /private/tmp/p6-03-guard-smoke.py` / guard-smoke-final | exit 0; 17 listed refusal/inherited-worker checks; historical boundary later shown incomplete |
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
- `probe-frontend-01`: exit 1 before Vitest; the first Node child guard denied npm's fixed local shell script. Only exact Vitest/vue-tsc/Vite script forms were admitted, with injection/alternate-command refusal probes. Independent review subsequently proved options.shell and launcher/environment gaps in that historical guard; fixed launch validation below replaces those rules.
- `probe-frontend-02`: exit 1, three failures: reading getSelectedNodes in nodesChange saw the prior selection (before default apply), the probe named a nonexistent adapter export, and default drag threshold starts its baseline at the first move. The installed source confirmed the sequencing. The local recipe now watches derived selection, uses existing applyV2Graph and explicitly sets zero threshold for the drag case while retaining normal threshold for click cases.
- `probe-frontend-03`: exit 1, one failed click assertion after globally using zero drag threshold; the installed onSelectNode guard explains why. The final recipe keeps default click threshold and changes it only for the drag test.
- `probe-frontend-04`: exit 1, one assertion included initialization dimension events. Final measurement setup clears only those already-completed initialization events before any user gesture; all user selection changes still must be select events.
- `baseline-typecheck`: exit 2, 349 missing-import errors/13 warnings. The Node guard denied pyright's local Python sys.path query. The original attempt intended to admit local interpreter queries; independent review subsequently proved combined-flag and interpreter-identity gaps, addressed by the fixed launch forms below. Node→Python DNS refusal smoke passed, then make typecheck had zero errors/warnings.
- `installed-dependencies`: exit 1 because platform.platform implicitly spawns uname, denied by the guard. Replaced only that reporting call with os.uname; no process allowance was widened; installed-dependencies-02 passed.
- `frontend-type-force` / `frontend-build`: exit 2 because the test fixture's ResizeObserverEntry omitted three typed size properties. The final test supplies all properties, then forced typecheck/build and full frontend pass.

## Provenance, warnings and limitations

Accepted final guard/baseline/probe runs snapshot wrapper, guards, worker bootstrap, smoke, runner and test sources before execution, with SHA-256 per manifest. All referenced source snapshot hashes were checked against retained bytes. The unchanged worker fingerprint is `ab38ea71b9e258ac162ef2fa10c254d847f72ba78aef014439cac11d2a5e17ba`; installed VueFlow implementation is `af9f5185ec82dccb1d1625b691e0ee0f8038dc04dfbcb889b77ad7684ec3f0ec`. Installed versions: Pydantic 2.11.1, VueFlow 1.48.2, Vue 3.5.41, Vitest 3.2.7, Happy DOM 20.11.2; the complete version/hash set is archived.

First-attempt provenance limitation: the first runner version snapshotted test sources but omitted per-command guard/smoke/wrapper/runner snapshots. The initial network/Node guard bytes were preserved separately before their first edit (`network-guard-attempt-01.py.txt`, `frontend-guard-attempt-01.cjs.txt`), and earlier smoke ancestry is the archived P6-02 task-4 guard-smoke-full template plus the original creation command. The initial `guard-smoke` command's exact smoke file was subsequently overwritten and no contemporaneous durable first-run snapshot tied to that command remains. Its raw log/command/exit are retained, but exact first-smoke-source provenance cannot be asserted. `guard-smoke-02` likewise predates the expanded runner; its then-current source was retained separately before later edits. Final accepted smoke and suites have complete contemporaneous manifests. No reconstruction is represented as a contemporaneous source snapshot.

The first full backend baseline has complete unchanged-product provenance from the baseline git commit, but its guard provenance is the retained initial variant rather than a contemporaneous per-command source manifest. The accepted full rerun uses the complete final manifest. Frontend baseline means all unchanged existing files exercised by the final full run, not a separate pristine checkout; existing source is unchanged relative to baseline.

Existing warnings remain explicit: four create_react_agent LangGraph deprecations, Node localstorage-file warning, existing VueFlow container/CSS warnings and stubbed el-pagination/router-view component warnings. The new mounted tests share the existing Happy DOM VueFlow CSS warning; geometry is supplied, CSS rendering is not asserted. Earlier probe-only invalid-prop/deprecated-useVueFlow warnings disappeared after using the installed default Shift binding/id API. Production bundle retains two existing @vueuse PURE-comment warnings, mixed static/dynamic import warnings for src/api/auth.ts and src/router/index.ts, and the >500 kB chunk warning. No warning is claimed resolved outside the new probe setup.

These probes prove dependency/local recipe feasibility, not browser pixel-perfect interaction, product API/transaction read-only behavior, namespace/type/topology validity or eventual copy/paste product acceptance. No PG/real integration suite is appropriate for Task 0. Formal ref parser acceptance is not namespace proof. Isolated-worker auditing is verification instrumentation with exact fixed worker/source constraints, not a general security guarantee for arbitrary native programs.

## Self-review

Checked approved Task 0/global constraints against each probe; real installed types/helpers/VueFlow were used, no product helper or frozen signature changed, old helper negative-control result remains different, empty full-definition rejection remains intact, selection does not mutate source DSL/configuration draft, only layout changes after real drag. Inspected owned staged source/doc diff and ran `git diff --cached --check` excluding raw `.log` artifacts (exit 0). The full staged whitespace check emits diagnostic trailing-space/blank-EOF warnings from verbatim tool logs; those raw bytes are preserved rather than normalized. `diff-check-source` records the exact exclusion and exit; no product/lock/manifest/approval/status file changes. Explicit staging is limited to the two probes, exploration record/index and exp evidence directory. No controller evidence or private wrapper is staged. Product implementation and EXP CLOSED stay with controller after independent review.

Implementation commit is the commit containing this report; its hash is returned to the controller after explicit staging/commit. No push/merge/deploy/reset.

## Fix round 1 — review Important I1/I2/I3

Baseline: `7a09a63ac3f684fd5cfec9cf699c190fe613b688`. Status: **DONE_WITH_CONCERNS / READY_FOR_REVIEW**, EXP **OPEN**. Both complete review reports were read. This round changes only the test-only guard/bootstrap/smokes/runner evidence and exploration records. The two dependency recipe tests, product code, old tests, frozen signatures, manifests/locks, controller and review records are unchanged.

- **I1, combined Python options:** admission is an exact installed interpreter path plus source SHA and the sole ordinary `-c` form, with immutable bootstrap/loader environment values. No interpreter flag blacklist is used. `-ES`, `-IS`, separate options and alternate interpreter paths are refused in Python→Python and Node→Python tests. Node's exact `python`/`python3` aliases are rewritten to the trusted absolute installed interpreter, never resolved by PATH. Pyright's ordinary local `-c` query retains the guard. The separate original hashed worker exception still requires exact argv/minimal environment and a source-hashed isolated bootstrap; the bootstrap now installs a secondary pre-I/O sentinel, asserts primary refusal inside each child and executes the unchanged original worker via runpy.
- **I2, Node launch boundary:** every ordinary child-process wrapper rejects truthy `options.shell` and alternate argv0. Native esbuild admission requires exact installed binary identity and the one actual service argv. Node/interpreter launches require exact identities and fixed forms plus preserved Python/Node bootstrap controls. The npm shell exception validates the exact script argv, lifecycle script/event/package path, cwd and bootstrap/loader environment, checks installed shell/Node/tool sources, then rewrites the fixed command to absolute trusted tools. No arbitrary shell option or alternate command is admitted. Regression refusals cover shell options, command injection, basename impostors, altered/missing bootstrap and environment. The exact Vitest fork entry/source and observed execPath/conditions remain separate from ordinary launch admission.
- **I3, ordinary DNS/transport:** Python audits getaddrinfo/gethostbyname (including gethostbyname_ex)/gethostbyaddr/getnameinfo and connect/connect_ex/sendto/sendmsg, and wraps send/sendall before native entry. IP transports are refused; local AF_UNIX socketpair/asyncio mechanisms are retained and actually exercised. Native psycopg module/class, psycopg2 native connect and pool connection-class refusals remain. Node enumerates exported DNS functions/promises and both Resolver prototype chains, plus TCP/TLS/HTTP/fetch/datagram/send entries. The only localhost lookup is a static Vite comparison fixture. Local pipes/stdio remain for tooling.

Refusal regressions do not make an unguarded native request on failure: Python installs a later audit sentinel and asserts that the primary guard produced the expected refusal first; send and driver replacements are checked before calls. Node verifies guard replacement markers before invoking every listed DNS/transport function. Missing replacements fail without invoking the native entry. Harmless child-bootstrap probes inspect loaded guards only; they do not initiate DNS/UDP/LLM. These results establish the listed ordinary primitives and launch forms in this local verification harness, not a guarantee against arbitrary native exploit code.

### Fresh actual results

All commands source `/private/tmp/p6-03-env.sh`, use `P6_ALLOW_PG=0`, and use existing installed dependencies/local cache. Actual argv/cwd/exit and raw logs are in `fix-round-1/`; repeated source bytes are content-addressed snapshots captured before each run. Each final run below has the same ten source hashes and zero source changes during execution.

| Run label | Actual result |
| --- | --- |
| fix1-guard-python-02 | exit 0; 37 listed refusal/inheritance/local-mechanism observations |
| fix1-guard-node-02 | exit 0; 113 listed observations (callback Resolver labels repeat in the log), static replacement checks and refusal/inheritance assertions |
| fix1-focused-backend-02 | exit 0; 16 passed |
| fix1-focused-frontend-03 | exit 0; 3 passed |
| fix1-full-backend-01 | exit 0; 3621 passed, 442 deselected, 4 warnings, 286.68s |
| fix1-full-frontend-01 | exit 0; 971 passed in 94 files, 124.20s |
| fix1-lint-01 | exit 0; all checks passed |
| fix1-typecheck-01 | exit 0; 0 errors, 0 warnings, 0 informations |
| fix1-frontend-type-01 | exit 0; forced vue-tsc check |
| fix1-frontend-build-01 | exit 0; vue-tsc and Vite build, 7.80s bundle stage |
| fix1-evidence-audit-01 | exit 0; 150 retained source references checked, final ten hashes equal across accepted checks, no source changes |

Preserved new harness failures: `fix1-focused-frontend-01` and `-02` both exit 1 before collecting tests. The draft exact fork argv wrongly included a `module` condition. A still-refused diagnostic run archived actual installed worker path, empty args, exact execPath, `--conditions node --conditions development`, and only a boolean environment comparison. Installed Vitest source corroborates that argv. The final rule matches only that observed list; `-03` and full frontend pass. No product result was replaced or manufactured. Earlier `fix1-focused-backend-01` passed before this Node-only condition correction; `-02` repeats it with final sources. Initial smokes `-01` also precede that compatibility correction and are superseded by `-02`.

### Final source identities and scope audit

| Source | SHA-256 |
| --- | --- |
| `/private/tmp/p6-03-env.sh` | `3da487d688362a505197a8e98da103cbf8e369627eb06f428fa8b514fde43b14` |
| `/private/tmp/p6-03-guard/sitecustomize.py` | `b0a714517c12716a4b3af53041a8f748c459d8a3a4580112ee31666f3aa651b6` |
| `/private/tmp/p6-03-guard/frontend-guard.cjs` | `519094889eabe896f694810dc43fce8cae300626a47cd5eb63159cac99769a32` |
| `/private/tmp/p6-03-guard/trusted-launches.json` | `84de635f92f380b9982be72fd2006a4da961f5c3c543475a7494fe213e7c2ade` |
| `/private/tmp/p6-03-guard/sandbox-bootstrap.py` | `96c21689a396a5207c4a8c358604185ee173eadb183b1544f07b7db39a309c96` |
| `/private/tmp/p6-03-guard-smoke.py` | `3b156ca3f52b1dec7d0a702f13d183d8684d83c273c51ba892e5355f38d199e4` |
| `/private/tmp/p6-03-frontend-smoke.cjs` | `611c3ba5651f75965fd746f04702d17f26872718172f8d155c38d777a4461d59` |
| `/private/tmp/p6-03-run-command.py` | `e9d8625cd94971d496fc13830040a3c14be87f3fb6b9fdcb42e5ca332e9f4a8e` |
| `tests/unit/workflow/test_snippet_exploration.py` | `3d7b1942732360a55e23434a5b46219c6861e0d4b0fca4c46d8eb711f7d48fba` |
| `agent-web/tests/components/workflow-snippet-selection-exploration.spec.ts` | `50fc6a267164cc19d517f448231bf00d7f30199adf9a822122ed289c59d1858f` |

Installed executable and entry-source identities are retained in `fix-round-1/trusted-launches.json` and every command manifest. The unchanged original worker SHA remains `ab38ea71b9e258ac162ef2fa10c254d847f72ba78aef014439cac11d2a5e17ba`. Final fullrun manifests record final guards, both actual probes, runner and bootstrap. Source changes occurred only between explicitly labeled compatibility attempts, never during a command. The local evidence audit verifies retained hashes and equal final source maps; its exact inline audit code is present in its actual argv manifest. Replay instructions are in `fix-round-1/README.md`.

Self-review checked exact interpreter/source identities, no combined option admission, all arbitrary shell options rejected, fixed npm argv/env/installed sources, pyright bootstrap inheritance, ordinary DNS/Resolver/send coverage, pre-I/O refusal or static-marker safeguards, real isolated worker execution, and unchanged recipe/product sources. All imports in Python harnesses are at module top. No packages/services/DB/real LLM requests or private environment files were intentionally invoked; all observed refusal probes were bounded before their listed native I/O. There is no newly claimed general network-security guarantee.

Historical limitations are retained: old raw logs/manifests/source snapshots are unchanged; the first smoke's contemporaneous source is permanently unavailable, and old guard observations cannot prove categorical historical zero network I/O. Current report/exploration wording corrects the unsupported historical claim. The fresh complete source chain supports current recipes and guarded checks without reconstructing the first run.

Minor findings remain scoped as limitations: four existing LangGraph deprecations; Node localstorage-file warning; existing VueFlow container/CSS and el-pagination/router-view stub warnings; new mounted probe CSS warning means geometry/event feasibility only, not real browser CSS/pixels. The fresh build contains both @vueuse PURE-comment warnings, mixed dynamic/static imports of `src/api/auth.ts` and `src/router/index.ts` (no movement into a separate chunk), and the >500 kB bundle warning. No warning is claimed resolved. The original frontend test-source coverage report remains `{}` because the provider excludes test modules; no numeric frontend test-source or product changed-line coverage is invented. No expansion into product acceptance, real PG/integration, browser rendering, or warning cleanup was made.

This fix report is appended to the workspace report and archived here. Independent controller-owned re-review and any CLOSED synchronization remain outstanding. Commit uses only owned exploration/index/report/fix evidence; no controller or review files are staged.

Fix-round scope/whitespace verification: `fix1-product-scope-audit-01` exit 0 (empty diff across app, old and new tests, agent-web/src, locks/manifests versus 7a09a63a); `fix1-doc-whitespace-01` and `fix1-staged-whitespace-01` exit 0. The staged check explicitly excludes raw `.log` bytes, whose original whitespace is preserved. `fix1-staged-scope-01` records the owned file list before adding only these final check logs/manifests. Both workspace and durable reports are identical.

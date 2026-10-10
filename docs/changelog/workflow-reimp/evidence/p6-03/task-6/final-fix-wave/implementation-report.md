# P6-03 consolidated final fix wave — I1

**State: implementation and required gates complete, source frozen UNCOMMITTED/UNSTAGED for root ONE scoped review. Overall P6-03 acceptance, scoped review, documentation closure and commit authorization remain root-owned and pending.**

Repository `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent`; branch `workflow-reimp`; repair base/current HEAD `dd88d088db79b435a0a602b5bc59fc6f0c630ae9`. Index empty; six tracked amendments only. Coverage baseline `f7765fdc3596b72d45d38ce7370f485efa5b5628`.

## Requirement and causal repair

I1: “The binding picker advertises paths that can never be read from the pasted use location.” The old ordinary `copy` in an existing `loop_definition()` target was offered `nodes.body_a.outputs.value`; actual binding remained rejected by REF_LOOP_SCOPE. That is an impossible scope choice, separate from legitimate unwired global predecessors. The original reviewer probe and its exit-zero bug characterization remain unchanged and are not counted as RED.

Backend now accumulates original external-path identities from actual rebuilt _RefSite locators during existing import validation. The new private cursor-owner calculation reuses _RefScope body ownership and the unchanged formal _check_sys_ref phase/pre-body rule; while-body iteration_item is excluded by the existing import semantic rule. A full external path is eligible only if EVERY rebuilt use can read its current cursor. One catalog collection remains: globals stay available with pending-wiring diagnostics, copied nodes and existing foreign-body outputs/meta are excluded, and cursor metadata names real copied owners only. There are no per-dependency graph copies, runtime clients, invented entry/edges or weaker hard rejection.

The existing dialog derives each requirement’s use owner/phase from the actual pasted nodes/edges and returned rebuilt uses/key_mapping. It filters the unified list for that requirement, handles the formal non-strict check_before_first boolean spellings (including string false), and groups identical cursor path values into one option with all relevant copied-loop labels. Server DTO/public fields/path syntax are unchanged; frontend filtering grants no backend authority.

Twelve current scenarios cover ordinary, body, retained after-node edge condition, loop boundary, pre-body true, pre-body string false, loop items before execution, while body, one full path used in body and outside, separate body/outside paths, multiple occurrences of the same complete path, and multiple copied loops. Incoming uses deliberately point at node999; actual responses rebuild the real positions. Backend asserts impossible binding rejection and legal cursor/global pending-wiring behavior; mounted options consume actual ASGI-produced complete responses rather than a fabricated fixed DTO.

## Exact amended files

- `app/workflow/validation.py` — Private use-site accumulation/cursor eligibility and unified catalog scope filter; existing formal checks remain intact. SHA-256 `05f34346608525580193de49baee11b0d8e7acfc2d29e9ded6b27d4ed0572622`.
- `agent-web/src/views/workflow/WorkflowSnippetDialog.vue` — Per-requirement actual ownership/phase filtering, copied key map retention and duplicate cursor option grouping. SHA-256 `df186dca8d5a499b5bfc69aa63155fb1fb0f88485e6c2a52a4a9372996eb8166`.
- `tests/unit/workflow/test_snippet_prepare.py` — Exact I1 rejection/global contrast plus real positions/all-use/current-cursor cases and non-authoritative metadata. SHA-256 `27f46e69e6b4615adc8ab7cf35a2e409be5fe5a8170f0986935d4367626ee8bd`.
- `tests/integration/workflow/test_snippet_product_paths.py` — One native actual-ASGI regression producing twelve current scope scenarios with explicit no-fact readonly phases. SHA-256 `604870687cf544a9e4050cb49b5d8bbb1e8cce29008c1d484f3bb2032aeec09d`.
- `agent-web/tests/components/workflow-snippet-dialog.spec.ts` — Twelve mounted actual-response option assertions in existing component suite. SHA-256 `2657e0ac072462d8ae4faa58442cd297eef3246dd6cb8365bea317623f475bbe`.
- `agent-web/tests/fixtures/workflow-snippet.json` — Regenerated only by actual backend P6_WRITE_GOLDENS=1 generation: affected live loop envelope plus twelve eligibility cases; old snapshots retained. SHA-256 `27d6aa0b2bcb67eee490fcd3fc39a51850048a3a000f6dc797acdc6cbde2056a`.

No shared DSL/catalog/topology/value resolver/model, composable, runtime node/registry/graph builder, host service/API, dependency manifest or lock file was changed in this repair. Existing absence/null/static/config/default, formal execution/audit and golden consumer assertions remain.

## Genuine RED, attempts and GREEN

| Record | Actual outcome | Interpretation |
| --- | --- | --- |
| [red-backend](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/red-backend.command.json) / [raw](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/red-backend.log) | exit 1; 6.637069s; changed inputs: none | 11 desired-behavior failures, 73 deselected, old product; exact I1 and all-use contrasts. Genuine product RED. |
| [red-asgi-generation](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/red-asgi-generation.command.json) / [raw](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/red-asgi-generation.log) | exit 1; 4.574995s; changed inputs: none | One setup ERROR: sandbox denied Docker inspect UNIX socket. No generation/product assertion ran; harness error, not RED. No container start/retry of the previously refused start probe. |
| [red-asgi-generation-approved](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/red-asgi-generation-approved.command.json) / [raw](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/red-asgi-generation-approved.log) | exit 1; 6.986922s; changed inputs: /Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/tests/fixtures/workflow-snippet.json | One genuine desired-candidate failure after actual ASGI response generation. Escalation allowed only retained identity inspect plus exact owned UUID fixture. One expected current-golden byte change; not product-source drift. |
| [red-mounted](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/red-mounted.command.json) / [raw](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/red-mounted.log) | exit 1; 1.594913s; changed inputs: none | 11 desired option failures / 3 passing existing controls against actual old-backend ASGI envelopes. Genuine mounted RED. |
| [green-backend](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/green-backend.command.json) / [raw](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/green-backend.log) | exit 0; 5.562944s; changed inputs: none | 84 passing prepare regressions on minimal repair, before the added string-false contrast; final full unit separately covers the final 85-case module. |
| [green-asgi-generation](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/green-asgi-generation.command.json) / [raw](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/green-asgi-generation.log) | exit 0; 22.051625s; changed inputs: /Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web/tests/fixtures/workflow-snippet.json | 6 passing actual ASGI/product tests, one React advisory. Twelve scope scenarios and affected existing golden regenerated by backend mode. One expected current-golden change. |
| [green-mounted](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/green-mounted.command.json) / [raw](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/green-mounted.log) | exit 0; 2.485252s; changed inputs: none | 15 mounted passes including all twelve actual current response scenarios. |
| [focused-lint](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/focused-lint.command.json) / [raw](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/focused-lint.log) | exit 0; 1.913199s; changed inputs: none | PASS before source freeze; no code formatting/maintenance expansion. |

Every failed attempt remains byte-exact. Initial POST-EXECUTION report synthesis also failed an over-strong audit equality: the observer legitimately records SET as well as SELECT samples. The corrected synthesis matches SELECT-associated sample indices exactly and validates every sample against its SQL connection; no observer/product/gate source was changed, and no native suite was rerun. All three failed report command/raw/source snapshots remain retained as reporting-audit errors, not native product failures: the second attempt omitted the separately labeled snapshot writer-contrast artifact from its inventory; the final synthesis includes it separately from readonly phases. The third attempt caught one newly added EOF blank in the owned test source; that exact source-style FAIL is retained, only the blank EOF was trimmed, and all nine same-source gates were repeated in this NEW final-source-2 directory. Prior successful nine-gate logs/maps/coverage/performance/observations remain the original prior snapshot and are not relabeled current. Generation writes are intentional only in the named current fixture; original reviewer probe, historical goldens/reports/raw outputs and previous failed coverage/whitespace/loader evidence were not overwritten. Original Task6 characterization product RED NOT_OBTAINED under Ruling19 remains historical; this distinct I1 repair has genuine RED.

## Nine final same-source gates

Equal prelaunch **613-input** maps, identity **`5f1033d683617cf352cfcd85d8800d8c35f25b4bb3695d98573bad19ec5f73a3`**, all command exits0 and zero drift. Each archived source matches both its recorded hash and current bytes. Runtime/gate helper bytes, both immutable wrappers/guards/trusted launcher files, product/tests/config/golden, dependency manifests/locks, inventory and auditor were captured before execution. The private DSN environment is hashed without retaining its contents. [Full gate index](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/final-same-source-gates.json) includes each command/log SHA-256. Report synthesis is new POST-EXECUTION metadata tooling, executed only after the sweep; its final reporter source bytes were already captured among this replacement snapshot inputs.

| Gate | Exit / seconds | Source drift | Actual summary |
| --- | --- | --- | --- |
| [final-be-lint](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/final-be-lint.command.json) / [raw](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/final-be-lint.log) | 0 / 0.917643 | 0 | ruff whole repository PASS |
| [final-be-type](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/final-be-type.command.json) / [raw](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/final-be-type.log) | 0 / 54.804658 | 0 | pyright PASS |
| [final-be-unit-coverage](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/final-be-unit-coverage.command.json) / [raw](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/final-be-unit-coverage.log) | 0 / 406.139530 | 0 | 3986 passed, 458 deselected,311 warnings; strict markers and whole app coverage |
| [final-be-compile](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/final-be-compile.command.json) / [raw](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/final-be-compile.log) | 0 / 0.836710 | 0 | compileall -q app PASS |
| [final-fe-full-coverage](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/final-fe-full-coverage.command.json) / [raw](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/final-fe-full-coverage.log) | 0 / 32.352133 | 0 | 99 files /1124 passed; actual V8 JSON/text counters |
| [final-fe-type](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/final-fe-type.command.json) / [raw](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/final-fe-type.log) | 0 / 8.045165 | 0 | vue-tsc -b --force PASS |
| [final-fe-build](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/final-fe-build.command.json) / [raw](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/final-fe-build.log) | 0 / 9.868822 | 0 | npm build PASS; exact advisory inventory retained |
| [final-pg-product-coverage](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/final-pg-product-coverage.command.json) / [raw](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/final-pg-product-coverage.log) | 0 / 27.536125 | 0 | 16 native tests /1 React advisory; normal exact golden comparisons, appended coverage |
| [final-coverage-compatibility-ast](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/final-coverage-compatibility-ast.command.json) / [raw](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/final-coverage-compatibility-ast.log) | 0 / 0.900254 | 0 | all19 current changed product-file coverage gates and15 compatibility/dependency AST checks PASS |

Full argv/cwd (no shell normalization or shortened substitute):

**final-be-lint** — cwd `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent`
```text
bash /private/tmp/p6-03-env.sh make lint
```
Command SHA-256 `71149fffc1feafd5d1d92bb0bf72534c016e32ac5d7f8c30ce14af30fecee5b7`; raw SHA-256 `d4407b9ac6db35ff6419b5907cf940b68df96b00a09243b4eb7736ac177442cc`.

**final-be-type** — cwd `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent`
```text
bash /private/tmp/p6-03-env.sh make typecheck
```
Command SHA-256 `242a28a10524ed5bd5b1eaa7ec0fb85b8c06274f63a1110e8cb890df46c6fd1b`; raw SHA-256 `68199189f2d18e859b61b95710dde85ea799dfdf611fd4932de9c8338064b512`.

**final-be-unit-coverage** — cwd `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent`
```text
bash /private/tmp/p6-03-env.sh env COVERAGE_FILE=/private/tmp/p6-03-final-fix-v2-final.coverage uv run python /private/tmp/p6-03-final-fix-pytest-v2.py -m unit --strict-markers --cov=app --cov-config=/private/tmp/p6-03-task6-coverage.ini --cov-report=json:docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/backend-final-unit-coverage.json --tb=line
```
Command SHA-256 `d851b6891c20cca2db91a16d4c1fd0aeb49e0f5ce81698b366d7b12377f532ba`; raw SHA-256 `d50d0d44bb4416764c3c1e9fcdc59a20150ea5d125fdafd816fd6db96ba86639`.

**final-be-compile** — cwd `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent`
```text
bash /private/tmp/p6-03-env.sh uv run python -m compileall -q app
```
Command SHA-256 `9b4309c41e32fcc48e4eed49b628c3330f251690ba41dafba123e27867dc8a94`; raw SHA-256 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`.

**final-fe-full-coverage** — cwd `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web`
```text
bash /private/tmp/p6-03-env.sh /opt/homebrew/bin/node node_modules/vitest/vitest.mjs run --maxWorkers=2 --coverage --coverage.provider=v8 --coverage.reporter=json --coverage.reporter=text --coverage.reportsDirectory=/private/tmp/p6-03-final-fix-v2-fe-coverage
```
Command SHA-256 `8a6c35078642f6e5c53d04c8a8f74199cbe79c42b446eaf2cf14b7b616e4dc47`; raw SHA-256 `76bc155471ac1604361bd6eb5f3f44659159bc73478d2b76c69f623d70d3a51f`.

**final-fe-type** — cwd `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web`
```text
bash /private/tmp/p6-03-env.sh npm run type-check -- --force
```
Command SHA-256 `ac5720c97cf6321164b89e3cab71f4555fc653dd62979aaf56ab438965692428`; raw SHA-256 `6767c11e54b592c78cb505e2231579ee1e6f897385801b77c6660eb28c78d5c4`.

**final-fe-build** — cwd `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/agent-web`
```text
bash /private/tmp/p6-03-env.sh npm run build
```
Command SHA-256 `ec26de90dfa0ffe6c21cb28fc399953cd0229824dd28cda82eb2e62ac01d1e1d`; raw SHA-256 `c58e73bd0f904d56dffd84b61935b23ec076246d8c9713f5b3e306b0d93dbb82`.

**final-pg-product-coverage** — cwd `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent`
```text
bash /private/tmp/p6-03-task6-env.sh env COVERAGE_FILE=/private/tmp/p6-03-final-fix-v2-final.coverage uv run python /private/tmp/p6-03-final-fix-pytest-v2.py tests/integration/workflow/test_snippet_pg_contract.py tests/integration/workflow/test_snippet_product_paths.py -m integration --strict-markers -v --tb=line --cov=app --cov-append --cov-config=/private/tmp/p6-03-task6-coverage.ini --cov-report=json:docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/backend-final-coverage.json
```
Command SHA-256 `5821cca1326b10c24410ea69e91b7d2580f52681a8e1dfddb31604587f583a72`; raw SHA-256 `f1c8a0330983dd52bdae536097d8a00daac21688bc541ba71c4a1d1bb22c95b8`.

**final-coverage-compatibility-ast** — cwd `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent`
```text
bash /private/tmp/p6-03-env.sh uv run python /private/tmp/p6-03-final-fix-audit-v2.py
```
Command SHA-256 `7fb10b3bad53b6c0aeee2d622b18ecc8eb1260065f92fb167c1c287b4fc241e6`; raw SHA-256 `62cc3cf2e1980874ea664a4d5165ae464fee260ec16272f6123a3768788c869b`.

Successful complete checks were run once on this CURRENT replacement snapshot. The preceding snapshot passed all nine gates but had the additional source-whitespace failure; the one EOF style correction justifies this replacement sweep, and its original evidence remains immutable. Focused causal tests and backend generation preceded the freeze; the final native sweep compares goldens without generation. There is no frontend lint script, no invented frontend lint claim and no broad extra successful rerun.

## Whole-baseline product coverage and compatibility

Coverage uses actual current Git U0 added/new lines from the full initial baseline intersected with raw Python executed+missing lines and V8 statementMap start-line counters (maximum hit count per mapped line). Tests, removed lines, comments and unmapped type-only text are excluded. Unit coverage execution is verified included in the final appended native measurement with equal executable sets. This is measured changed executable LINE coverage, not full-file/branch completeness. [Exact counters, source hashes and missing lines](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/whole-scope-product-coverage.json); [actual baseline/current/diff inventory](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/git-source-inventory.json); [dependency/compatibility AST checks](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/compatibility-dependency-ast.json).

| File | Covered / changed executable | % | Missing lines |
| --- | --- | --- | --- |
| `app/core/config.py` | 15/15 | 100.0 | [] |
| `app/schemas/workflow_snippet.py` | 36/36 | 100.0 | [] |
| `app/services/workflow/node_admission.py` | 101/107 | 94.39 | [225, 280, 281, 323, 324, 341] |
| `app/services/workflow/snippet.py` | 164/173 | 94.8 | [114, 139, 155, 157, 205, 236, 262, 275, 281] |
| `app/workflow/api.py` | 142/149 | 95.3 | [1734, 1783, 1828, 1831, 1858, 1889, 1890] |
| `app/workflow/snippet.py` | 324/329 | 98.48 | [139, 219, 265, 266, 267] |
| `app/workflow/snippet_models.py` | 132/132 | 100.0 | [] |
| `app/workflow/topology.py` | 7/7 | 100.0 | [] |
| `app/workflow/validation.py` | 375/398 | 94.22 | [1394, 1432, 2273, 2274, 2289, 2292, 2319, 2328, 2333, 2334, 2350, 2400, 2410, 2411, 2416, 2419, 2566, 2669, 2670, 2714, 2724, 2725, 2732] |
| `app/workflow/value_resolver.py` | 21/21 | 100.0 | [] |
| **backend total** | **1317/1367** | **96.34%** | |
| `agent-web/src/api/workflow.ts` | 18/18 | 100.0 | [] |
| `agent-web/src/composables/useWorkflowDesignerV2.ts` | 42/42 | 100.0 | [] |
| `agent-web/src/composables/useWorkflowSnippet.ts` | 93/94 | 98.94 | [92] |
| `agent-web/src/utils/request.ts` | 5/5 | 100.0 | [] |
| `agent-web/src/views/workflow/WorkflowDesignerView.vue` | 48/48 | 100.0 | [] |
| `agent-web/src/views/workflow/WorkflowSnippetDialog.vue` | 96/96 | 100.0 | [] |
| `agent-web/src/views/workflow/canvas/WorkflowCanvas.vue` | 12/12 | 100.0 | [] |
| `agent-web/src/workflow/v2Graph.ts` | 2/2 | 100.0 | [] |
| `agent-web/src/workflow/v2Snippet.ts` | 42/42 | 100.0 | [] |
| **frontend total** | **358/359** | **99.72%** | |

All19 nonzero changed product files satisfy≥80%; zero denominators: none. Original percentages are not reused as current proof. Formal Phase, existing public signatures and legacy rewrite helper AST remain unchanged; [repair-base byte checks](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/repair-base-immutable-interfaces.json) additionally bind the unchanged DSL/catalog/snippet public model fields/path parser/composable/dependency manifests to repair HEAD. Source-only whitespace check PASS for the six current amendments; historical whole-evidence whitespace FAIL remains FAIL. Root separately owns its broader frozen-declaration/4352-member evidence audit and final acceptance.

## Exact final native and formal evidence

The pre-native file/hash census was recorded after generation and full-unit performance; all those prior files still match. New final native files are enumerated in [final-phase-index.json](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/final-phase-index.json): **27 phases,25 normal PASS and2 intentionally wrong reader observer FAIL contrasts inside passing tests;52 requests,32 fact-bearing (including the2 negative contrasts),20 explicit no-fact;16 newly owned schemas/public records;3 formal chains;one separately recorded snapshot writer contrast**. Actual SELECT/sample connection+SQL-index sets agree after selecting samples associated with SELECT; additional SET-associated samples remain recorded and checked; normal facts are repeatable-read/on, all no-fact SQL/sample lists are empty. The12 added candidate phases make no fact reads. All16 public content/structure fingerprints agree before/before-owned-drop/after-owned-drop; only each test’s new UUID schema is dropped. The preserved fixture fingerprint-failure cleanup gap M8 remains untested/unfixed.

The unchanged dedicated guard permits only exact retained 127.0.0.1:15449/workflow_fix01_test/workflow_test identity and only these two integration modules. The original offline P6_ALLOW_PG=0 wrapper and dedicated guard/wrapper are byte-immutable. No old schema/data/container cleanup, Docker start/reset, remote network/model/tracing, app.main/lifespan/runtime service, dependency install, push/merge/deploy/worktree/thread/reset was performed. Formal owned-schema execution remains deliberately separated from snippet readonly phases.

Existing three actual chains still cover ordinary LLM/React, ordered HTTP loop output, and pinned child parent/root/subrun/version/audit links with installed SDK/offline callbacks. This does not prove remote trace ingestion or real model/tool reliability. The prior native endpoint/outcome limitations remain: native adverse export and export exception were not separately measured; prepare adverse/refused/snapshot cases and successful export facts remain the approved feature evidence. No impossible Cartesian outcome matrix is claimed.

## Current performance and warnings

Current full-unit raw pytest summary reports **483.80 seconds**; its unchanged runner command record reports **406.13952974999995 seconds** using time.monotonic. Both distinct original clock readings are preserved; no normalization or cause attribution is made. The preceding snapshot's 319 warning summary and its raw timing remain historical. The frozen prelaunch reporter retained that prior summary in its initial synthesis; this post-execution sealing tool corrects only current generated warning metadata/report to the actual 311 summary (307 literal ResourceWarning emissions plus four React warning tests), with its own source bytes archived before execution. Product/test/gate/helper bytes used by the nine gates remain unchanged. [Sealing provenance](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/post-execution-seal-prelaunch.json).

| Sample | Nodes / edges / independent paths | Single / concurrent requests | Aggregate single / concurrent seconds | Python tracemalloc peak bytes | Catalog calls |
| --- | --- | --- | --- | --- | --- |
| [ordinary](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/observations/performance-ordinary.json) | 3/3/1 | 5/10, workers4 | 0.714318957994692 / 1.1136792909965152 | 9249141 | 16 |
| [loop](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/observations/performance-loop.json) | 5/4/0 | 5/10, workers4 | 0.7149066669953754 / 1.6731095830036793 | 6907018 | 16 |
| [many_paths](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/observations/performance-many_paths.json) | 1/0/128 | 3/6, workers4 | 9.271514708001632 / 12.41336395899998 | 5046181 | 10 |

Each sample includes repeat paste; catalog count is once per request (single+concurrent+repeat), not once per dependency. These are local fixed-batch aggregate durations and Python allocation peaks, not latency percentiles, process RSS or production SLOs. Capacity refusal regressions ran in the full unit sweep.

Current [warning inventory](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/final-source-2/warning-inventory.json): backend307 SQLite ResourceWarning emissions plus4 React warning tests (311 summary), native1 React advisory; FE15 localStorage,23 el-pagination,4 router-view,5 Vue Flow,0 el-dialog emissions; build2 PURE annotation,2 mixed-import,1 large-chunk advisories. Warning occurrence/context does not prove allocation origin. Old2831 el-dialog/early-loader warnings remain historical outputs; no warning-free or unrelated cleanup claim.

## Findings retained and boundaries

**I1 implementation repaired and causal/current tests green; closure awaits root’s ONE scoped review. C0: no Critical established. M1–M8 remain explicitly retained nonblocking suggestions, not silently closed:**

| Item | Retained limitation |
| --- | --- |
| M1 | Guard smoke expected inventory remains coupled to guard constants. |
| M2 | No new permanent core/ordinary schema and generation-order isolation regression. |
| M3 | No additional direct output-provider/selected-Python source-export branch tests. |
| M4 | Product Shift-box selected/exported immediate assertion remains absent. |
| M5 | Native dialog-close and composable apply-callback failure behavior need direct assertions; dialog line coverage does not close that gap. |
| M6 | Revision/second-projection sensitivity and wording remain unchanged. |
| M7 | Existing mounted formal golden adapter still selects ready by nonempty bindings; new candidate-only adapter does not close this exact binding assertion suggestion. |
| M8 | Public fingerprint read failure can bypass owned fixture cleanup; fixture unchanged and only success cleanup measured. |

All controller rulings1–19/global constraints were preserved, including debug§4.16 erratum, browser conservative numeric subset, cold host registration limitation, tiny fixed error envelope, malformed-token behavior, previous evidence whitespace failure and original characterization/observer provenance distinctions. No genuine contract conflict or new load-bearing breakage was found. Root navigation/status/DoD/acceptance/review/cleanup remain outside implementer ownership.

## Ownership and handoff

Commit-eligible only the six explicit current amendments above plus NEW `docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/` files. `W/final-fix-report.md` is the temporary workspace copy; durable `implementation-report.md` is byte-identical. New `/private/tmp/p6-03-final-fix-*` helpers are owned temporary evidence tooling whose source bytes are archived; private environment contents and original wrappers/guards are not commit candidates. [Owned file manifest](/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent/docs/changelog/workflow-reimp/evidence/p6-03/task-6/final-fix-wave/owned-file-manifest.json) lists all durable files/source archives and current amendments with bytes/SHA-256; it excludes its own recursive hash and explicitly records that exclusion. The root will independently freeze/check the candidate and create the exact initial→fix diff for its single scoped review.

**No commit made or index mutation performed.** Await explicit root scoped review and owned commit authorization; do not infer merge/push/deploy authority from green gates.

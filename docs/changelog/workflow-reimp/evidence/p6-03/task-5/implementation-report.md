# TC-P6-03-05 Task5 implementation candidate

Status: **DONE_WITH_CONCERNS — frozen, uncommitted, ready for independent SPEC/QUALITY review**. Step7 reviews and explicit controller-authorized commit remain pending. P6-03 overall and Task6 acceptance are not complete. No staging, commit, backend product change, dependency/tooling change, migration, new node/runtime behavior or PostgreSQL work occurred.

Canonical report location is `docs/changelog/workflow-reimp/evidence/p6-03/task-5/implementation-report.md`; the workspace report is a byte-identical mirror. Resolve relative evidence links from this canonical location.

## Frozen scope and identity

Implemented the approved brief/spec/design/plan on `workflow-reimp`, unchanged HEAD/BASE `97929fb1748d74350fa48e0b1899b4bc0fe695c3`. [Source freeze](source-freeze-final-2.json) contains exact baseline/final SHA-256 and content-addressed bytes for all fourteen owned source files: nine product files, four required test suites and one shared test fixture. Final source identity is `05c72b4104767dbcf9c3392b947ddf4811fd145f762a98a41507668069dc4504`. [Complete source diff](final-product-and-tests.diff) includes tracked and untracked files; [final gate integrity](final-gates-integrity.json) verifies each of nine final command snapshots matches every owned source SHA, exits0, zero drift, unchanged HEAD and no tracked diff in backend/dependencies/Task0–4 evidence.

Created `v2Snippet.ts`, `useWorkflowSnippet.ts`, and `WorkflowSnippetDialog.vue`; changed API, designer, view, canvas and the narrow necessary `v2Graph.ts` layout lookup. Shared Node/Edge/Field DTOs and all frozen public signatures are reused exactly. Added request-layer optional private `isCurrent` and `authReplayMessage` seams solely for snippet stale-session suppression and accurate expired-auth wording; existing debug fallback wording, callers and replay behavior remain. Root-owned controller/status documents are excluded from ownership and must not be staged by this worker.

## Behavior and requirement mapping

| Approved requirement | Implementation and actual evidence |
|---|---|
| Real multi-selection independent of config focus; END excluded; selection not dirty | Canvas uses the initialized actual VueFlow store, emits selection separately and exposes real viewport projection. `workflow-snippet-real-flow.spec.ts` exercises Control selection, Shift box selection and actual DOM/d3 drag; only drag updates layout. |
| Copy current editable synchronized draft, without unrelated semantic preflight gate | View preserves existing form/JSON/key/meta/graph-conflict/save/load/action/edge locks. Existing backend diagnostics do not themselves gate copy. Raw current DTO/selection are captured; no full validation request is added. Tests cover locks, raw payload and selection-only export. |
| Source input-before-change must invalidate immediately | Captured source input/change closes and aborts the snippet panel. A transient DOM-element set gates snippet readiness until normal change or disconnected-form lifecycle; synchronous definition updates remove the current committed input. It stores no form values and excludes snippet/debug controls. Node/meta/FieldDef staged text survives; normal change commits it, disconnected forms are pruned and native input/select/checkbox controls recover. Stable issue props and a plain meta visibility wrapper prevent incidental child renders from erasing staged text. |
| Copy expansion, omitted edges, dependencies and warnings; explicit clipboard only | Dialog displays original/expanded selections, loop expansion, omitted edges and pin notices. Export never writes clipboard. Explicit Copy JSON writes once; refusal retains selectable JSON and manual-copy message. |
| Manual paste, explicit full-path bindings including same-name candidates | Local raw reader accepts only user text, rejects invalid/duplicate-key/Unicode/unsupported numeric JSON before normalization. Binding values are JSON arrays of full paths, initially empty. Missing bindings keep apply disabled; changing bindings invalidates old prepared data and requires another prepare. Preview shows key mapping, patch, remaining dependencies, blocking/draft issues and warnings. |
| Draft/layout/selection/permission/input/route/session/close/unmount stale guards before shared Axios side effects | Scope generation, captured raw stamp and actual AbortSignal guard success/error. Actual authStorage token is compared by request `isCurrent` before success/error/delayed422 effects; predicate exceptions fail closed. Real Axios adapter tests cover 200/422/401 after ten invalidators, direct token changes, delayed422, current-vs-stale401 and no refresh/auth/router writes. No server hash is treated as cross-language equality proof. |
| Atomic append, exact current preview at most once | Designer clones a complete isolated next document, computes fallback/final projection and final clone before catalog/revision/definition/nodes/edges/baseline/dirty assignments. Projection exception deep-compares all original editor state unchanged. The composable consumes before callback, so double apply adds once. Existing globals, kind/status/version/entry/old nodes/edges remain; no entry/connection is fabricated. |
| Real viewport anchor, relative group translation, missing coordinates and extra layout attrs | Actual panned/zoomed viewport tests verify anchor150/125; standard viewport center400/300. Missing axes use existing projection fallback and one group translation. Own-property lookup supports valid `constructor` keys for missing map, missing own record and own record, preserving extra attrs/static unknown config. |
| Existing task overlays and normal debug lifecycle | Actual mounted old completed/live run IDs and execution instances stay unchanged on append. Existing P6-02 definition invalidation aborts active debug prepare, clears stale prepared/results while keeping panel open; no injected execution/result or duplicate debug runtime. |
| In-memory temporary state, disposal and no automatic execute | Close/unmount clears inputs/results and aborts. View mounts dialog only when visible; close/reopen removes its local binding metadata and ignores old callbacks. No snippet history/storage/URL/global mutation or automatic save/validate/execute is introduced. |

The four required suites contain96 final tests:26 pure/designer/JSON,42 actual Axios/composable,3 dialog and25 mounted actual VueFlow/view tests. Two existing real-flow suites are also exercised by the instrumented run. Adapter and Element Plus UI stubs are local; VueFlow, Axios interceptors, shared request layer, signals, designer and debug lifecycle are actual production code. Tests use no real network/LLM; PostgreSQL is disabled.

## Final gates on exactly the frozen source

Every command sources the unchanged `/private/tmp/p6-03-env.sh` first (`P6_ALLOW_PG=0`, original Node/Python guards, offline/no-sync dependencies). Archive-only stdlib `/usr/bin/python3 -I` orchestrates guarded child commands; each label has before-launch SHA/content-addressed source snapshot, exact argv/cwd/trusted launcher hashes, exit and post-run drift. [Runner source](runner.py.txt), [coverage audit source](coverage-audit.py.txt), raw logs and paired `.command.json` are retained.

| Gate | Actual outcome / log |
|---|---|
| Required focused four-suite trusted Node equivalent | 4files/96PASS, exit0; [final-focused-7](final-focused-7.log) |
| `npm test -- --maxWorkers=2` | 98files/1067PASS, exit0,25.31s; [final-fe-full-4](final-fe-full-4.log) |
| `./node_modules/.bin/vue-tsc -b --force` | exit0; [final-fe-type-4](final-fe-type-4.log) |
| `npm run build` | exit0; [final-fe-build-3](final-fe-build-3.log) |
| Actual Vitest V8, four required plus two existing real-flow suites | 6files/99PASS, exit0; [coverage-final-2](coverage-final-2.log) |
| Changed product executable-line audit | exit0,316/31899.37%; [coverage-audit-final-2](coverage-audit-final-2.log) |
| `uv run pytest -m unit` | 3950PASS/442deselected/4 inherited warnings,136.99s,exit0; [final-be-unit-3](final-be-unit-3.log) |
| `make lint` | All checks passed,exit0; [final-be-lint-2](final-be-lint-2.log) |
| `make typecheck` | 0errors/0warnings/0informations,exit0; [final-be-type](final-be-type.log) |

All nine final commands have zero source drift. There is no frontend lint script and none is claimed. Earlier passing snapshots were rerun only after a real source correction: staged input preservation, closed-panel disposal/noise and valid-key layout fallback. Their original bytes remain available; they are not substituted for final-source gates.

## Product-only changed executable coverage

[Exact current V8 JSON](final-coverage-3/coverage-final.json) SHA-256 `4f3ebd0caa8eefedc1d6f61f4c9debfe952054bf1957e63906f03283dd261830`; [audit](final-coverage-3/coverage-audit.json) and raw per-file BASE diffs in the same directory. Method: BASE-to-working-tree added/new source lines intersect actual V8/Istanbul `statementMap.start.line`; multiple statements on one source line use maximum observed hit count. Count each changed executable source line once. Tests, removed lines, type/comment-only unmapped lines are excluded. This is line/statement evidence, not branch coverage, full-file coverage or whole-project percentages.

| Product file under agent-web/src | Covered/changed executable | Coverage | Actual missing lines |
|---|---:|---:|---|
| `api/workflow.ts` | 13/13 | 100.00% | none |
| `composables/useWorkflowDesignerV2.ts` | 42/42 | 100.00% | none |
| `composables/useWorkflowSnippet.ts` | 93/94 | 98.94% | 92 |
| `utils/request.ts` | 5/5 | 100.00% | none |
| `views/workflow/WorkflowDesignerView.vue` | 48/48 | 100.00% | none |
| `views/workflow/WorkflowSnippetDialog.vue` | 59/60 | 98.33% | 14 |
| `views/workflow/canvas/WorkflowCanvas.vue` | 12/12 | 100.00% | none |
| `workflow/v2Snippet.ts` | 42/42 | 100.00% | none |
| `workflow/v2Graph.ts` | 2/2 | 100.00% | none |
| **Total** | **316/318** | **99.37%** | **2** |

Total and every nonzero product file exceed80%. Actual misses are the composable's local apply-failure catch at92 and dialog's Element Plus close-update handler at14; they are disclosed, not fabricated as covered. No backend product lines changed, so no backend changed-line denominator is invented. Earlier eight-file314/316 and initial290/292 audits are historical snapshots only.

## TDD/provenance history retained honestly

There are47 command metadata archives,46 completed plus one incomplete launcher attempt. The incomplete `red-npm-launch` was blocked by the guarded outer Python before child launch; its separate outer failure file and incomplete metadata remain. `red-npm-actual` records the exact requested focused npm launch refused by the unchanged Node guard; neither is behavioral RED. Parent approved the guard-equivalent trusted Node execution. `red-focused` is genuine12FAIL/1PASS across4files (missing modules and real UI behavior), followed by preserved13FAIL/55PASS GREEN attempt and68PASS recovery.

Self-review failures distinguish the capture graph-conflict seam, fixture `document` shadowing, typed-handler compilation, real VueFlow initialization/auto-pan test setup, and corrected actual DOM drag. No guards/dependencies were relaxed. The actual Axios number probe shows9007199254740993 becoming9007199254740992; its outer missing-psycopg startup warning is a provenance limitation, not a product behavioral failure.

`staged-input-red-3` is genuine4FAIL/18PASS with no unhandled errors. Earlier two attempts also had the four behavioral failures plus a fake chat-App fixture mismatch, retained separately. The first repair then correctly invalidated but reset staged name text; stable issue props fixed that actual regression. A later test ASI error and real meta visibility re-render regression are individually archived. `closed-panel-red` is1FAIL/24PASS before conditional mount. Its prior full FE log contains2,831 newly introduced unresolved el-dialog warnings; final current full FE has zero such warnings.

`constructor-red` initially passed because its target had no nodes layout map. I prematurely applied two proposed lookup lines before noticing exit0; that edit/run remains archived, and I restored only those own edits. Corrected plain `ui_layout.nodes={}` then produced genuine2FAIL/23PASS in `constructor-red-2` before restoring the minimal correction. The initial passing contrast is retained as a final regression. This process error is disclosed and is not retroactively called RED.

## Rulings carried forward and limits

All **fifteen exact root rulings and wrong-assumption costs**, in original order, are durable in [controller-rulings-task5-layout.md](../controller/controller-rulings-task5-layout.md). Earlier nine/eleven/twelve/thirteen/fourteen snapshots remain unchanged. Carry-forward decisions/costs are exhaustive:

1. Root owns EXP closure; wrong ownership falsely closes the gate.
2. Original offline wrapper/PG-disabled Task0 probes; wrong isolation assumptions require the relevant probe again.
3. Lossless SHA-deduplicated Task0 review package retains unique sections/raw package; omission requires reopened review.
4. Pure validation avoids runtime registration imports; Task4 original static config admission owns host proof. Wrong assumption admits malformed selected config.
5. Private default-off source proof uses only real snippet component edges; wrong proof falsely certifies disconnected/conditional producers.
6. Frozen uncommitted review package before explicit commit; byte mismatch rejects/reopens review.
7. Normal cold host initialization may self-register; request operations after initialization do not. Wrong bootstrap claim obscures registry changes.
8. Whole ordinary response is bounded, oversized response replaced by fixed sanitized174-byte413, independently<256 but possibly above tiny configured limits. Wrong universal-cap claim misleads consumers.
9. Missing/empty/nonBearer401 is snippet-only; supplied credentials retain original malformed422/expired-or-bad-signature401/nonadmin403. Wrong normalization claim misstates shared auth.
10. Private actual-token predicate and AbortSignal suppress stale Axios side effects; wrong predicate may refuse valid response or leak stale prompts/auth effects.
11. Browser rejects unsupported unsafe integral/nonfinite raw numeric results, duplicate keys and invalid Unicode before normalization. Wrong parsing can silently round or unnecessarily refuse fragments; no BigInt encoding or backend guarantee weakening.
12. Preserve task overlays while applying normal debug invalidation. Wrong lifecycle retains actionable stale debug or clears/misattributes old runs.
13. Input/change invalidation plus private pending-element readiness preserves staged source forms. Wrong implementation strands controls, resets source text or leaks old responses.
14. Mount only visible dialog, retaining disposal/abort/clear. Wrong disposal retains metadata, erases current input or revives callbacks.
15. Own-property layout lookup for valid constructor key and necessary projection. Wrong lookup rejects/mispositions legitimate keys or loses own layout data; premature edit correction stays visible.

Browser limitation: backend arbitrary JSON integers remain accepted by backend, but the frontend refuses numeric tokens whose JavaScript result is nonfinite or an unsafe integer (including signed/decimal/exponent spellings). The UI explains refusal to avoid numeric loss. This is not support for every finite backend JSON number; existing canonical JavaScript draft semantics remain unchanged. Pending @change-only source text conservatively waits for its normal change or disconnected form; no duplicated values are inferred or persisted.

Remaining warnings: exactly four inherited backend React deprecations remain deferred, plus existing frontend unresolved el-pagination/router-view and Node localStorage test-harness warnings and Vite chunk-size advisory. No claim that these are fixed. Task4 host bootstrap/static-admission/auth/fixed-control-envelope limits remain intact, including malformed supplied-token422 and the174-byte response fallback possibly exceeding configured limit1.

Task6 still owns true backend-generated frontend golden, real PostgreSQL repeatable-read/READ ONLY/caller/concurrency/all-table preservation proofs, three frontend-to-formal-run paths, capacity/performance observations, full branch review and seven-dimension acceptance. SQLite/fake adapters/observed test durations do not certify those guarantees or production SLO/RSS/platform behavior. Root owns independent review, acceptance/status documents and integration. Candidate remains frozen and uncommitted pending that gate.

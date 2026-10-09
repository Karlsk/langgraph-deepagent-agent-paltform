# Task5 fix round 1 — frozen review candidate

Status: **DONE_WITH_CONCERNS**, uncommitted and unstaged, awaiting two fresh scoped independent reviews. This supplement repairs only Important I1 from both first reviews. The original [implementation report](../implementation-report.md), original report mirror and all original archives remain byte immutable. Relative evidence links in this byte-identical workspace/durable report resolve from the canonical `docs/changelog/workflow-reimp/evidence/p6-03/task-5/fix-round-1/` copy.

## Result and requirement mapping

Raw snippet JSON parser exceptions now retain the actual merged Axios request config. An abort or actual stored-token change between parser failure and the response rejection interceptor therefore reaches the existing stale check before any global notification/auth/router effect. Current malformed responses still expose their actionable parser message. Ordinary configless request errors retain the existing `请求失败` notification.

Only `agent-web/src/api/workflow.ts` changed in production this round: the private snippet transformer uses its Axios `this` config and wraps parser failures with `AxiosError.from(reason, AxiosError.ERR_BAD_RESPONSE, this)`. Frozen export/prepare signatures, DTOs, `AbortSignal`, captured-token predicate, `allowAuthReplay:false` and current expired-auth wording remain intact. Shared request/parser/auth modules are unchanged from the initial candidate. The exact two-file repair is [repair.diff](repair.diff).

Both reviews' I1 targets spec §5, CONTRACT §4.18 and brief Steps1/4. The actual production parser and actual Axios request/interceptor pipeline are exercised by `tests/composables/use-workflow-snippet.spec.ts`: four raw failures (unsafe integer, duplicate key, invalid escaped Unicode and JSON syntax) × five currentness timings × both frozen helpers. The test adapter returns raw data; its wrapper only records parsing order and calls the actual transformer. Nested microtasks demonstrate `parse → invalidate → rejected`. Assertions cover exact dispatched config/signal retention, token currency, no stale message/refresh/reset/router writes, immutable definition and current-error visibility. An ordinary-request control confirms generic errors remain visible. The pre-existing unsafe-wire composable assertion additionally requires the actionable numeric error and unchanged draft.

## Genuine RED and final-source verification

[RED log](red-parser-race.log) and [exact command/source record](red-parser-race.command.json): **16FAIL/67PASS**, exit1, no source drift. The16 failures are both after-transform invalidations × four parser failures × both helpers. Current, already-stale and ordinary-request controls passed. The13 other original source files, including every product file, remained initial bytes before this run; only the new regression test differed. After the product repair, that test also tightened the existing current unsafe-wire assertion. Preserved RED test bytes and final test bytes are independently content-addressed. No launcher/setup failure or unhandled error is classified as RED here. The earlier reviewers' exit0 probe remains an observational defect reproduction, not a product PASS.

Every final command below ran on the same14 source hashes, exited0 and recorded empty during-run drift. FE cwd is `agent-web`; BE cwd is repository root. Exact argv, cwd, before-launch snapshots and trusted-binary hashes are in each paired `.command.json`; actual output is in the corresponding `.log`.

| Archive label | Actual command/result |
|---|---|
| `green-focused` | Trusted Node Vitest required four suites, `--maxWorkers=2`: **4files/137PASS** |
| `final-fe-full` | `npm test -- --maxWorkers=2`: **98files/1108PASS** |
| `final-fe-type` | `./node_modules/.bin/vue-tsc -b --force`: PASS |
| `final-fe-build` | `npm run build`: PASS |
| `coverage-final` | Trusted Node Vitest four required plus unchanged designer/canvas real-flow suites, actual V8: **6files/140PASS** |
| `coverage-audit` | Archive-only stdlib auditor: both changed-product gates PASS |
| `final-be-unit` | `uv run pytest -m unit`: **3950PASS/442deselected/4 inherited warnings**,147.99s |
| `final-be-lint` | `make lint`: all checks passed |
| `final-be-type` | `make typecheck`: **0errors/0warnings/0informations** |

These are nine final commands plus one genuine RED. No passed same-source suite was duplicated. There is no frontend lint script and none is claimed. [Final gates integrity](final-gates-integrity.json) verifies all final hashes and archived snapshots, unchanged original evidence, unchanged HEAD, empty index, empty backend/dependency/tooling diff and `git diff --check` exit0. Two archive-only census assertions were corrected after inspecting RED hashes: RED intentionally contains the newly added test, and the final test contains one subsequently strengthened existing assertion. Those census assertions are not behavioral test failures; no source or gate was rerun to resolve them.

Before every FE/BE command the unchanged `/private/tmp/p6-03-env.sh` was sourced: `P6_ALLOW_PG=0`, offline/no-sync uv settings, original Python guards and original `NODE_OPTIONS` guard retained. Focused trusted Node execution is the previously approved guard-equivalent launcher. No install, network, LLM, PostgreSQL, runtime startup or guard relaxation occurred. The outer `/usr/bin/python3 -I` runner/auditor performs only approved stdlib archive orchestration/analysis, distinct from guarded product execution. [Runner](runner.py.txt) SHA256 `b61b3202da4f83dfe57b87c793ceb1b6e5b45145405ea2e4698d4365e1b64dc6`; [coverage auditor](coverage-auditor.py.txt) SHA256 `7ab8ae470ec3e85b5a677bfebbf64da9605c7c69c3602be1d2a9124bea6f3229`. Before the auditor existed, earlier command records honestly record its absence. Original launch failures/probes remain unchanged in the initial archive.

## Product-only actual V8 coverage

The final [raw V8/Istanbul JSON](coverage/coverage-final.json) SHA256 is `2ff4d43524f1af8ef0a0990e7015e7fe15e4bb6f0f278bd5c5a226f9f7ae80a3`. The [cumulative audit](coverage/coverage-audit.json) intersects actual statementMap source start lines with Git Task5 BASE→current added/new lines; [repair audit](coverage/repair-coverage-audit.json) uses the immutable initial-candidate source bytes→current diff. Multiple statement entries on one executable source line use maximum hits. Tests, removed lines, comments/types without mapped executable statements and full-file percentages are excluded. This is changed executable line/statement-start coverage, not branch coverage. Actual diff hunks, baseline bytes, line sets, hit-derived missing lines and current source hashes are archived beside those audits.

| Product file under `agent-web/src/` | Cumulative covered/changed | Percent | Missing source lines | Repair covered/changed |
|---|---:|---:|---|---:|
| `api/workflow.ts` |18/18|100%|none|6/6|
| `composables/useWorkflowDesignerV2.ts` |42/42|100%|none|0/0|
| `composables/useWorkflowSnippet.ts` |93/94|98.94%|92|0/0|
| `utils/request.ts` |5/5|100%|none|0/0|
| `views/workflow/WorkflowDesignerView.vue` |48/48|100%|none|0/0|
| `views/workflow/WorkflowSnippetDialog.vue` |59/60|98.33%|14|0/0|
| `views/workflow/canvas/WorkflowCanvas.vue` |12/12|100%|none|0/0|
| `workflow/v2Snippet.ts` |42/42|100%|none|0/0|
| `workflow/v2Graph.ts` |2/2|100%|none|0/0|
| **Total** |**321/323**|**99.38%**|**2**|**6/6,100%**|

Both totals and every nonzero changed product file exceed80%; zero repair denominators have no invented percentage. The two cumulative misses are the composable apply-failure catch at92 and dialog native close-update handler at14, retained for final evidence triage. No backend product changed-line denominator exists. Parent independently recomputed both audits against actual Git BASE and preserved initial source, confirmed the same results/current14 hashes, and archived its separate controller audit; it is root-owned and excluded from this owned census.

## Source, ownership and immutable history

Task5 BASE/current HEAD: `97929fb1748d74350fa48e0b1899b4bc0fe695c3`. Initial source identity: `05c72b4104767dbcf9c3392b947ddf4811fd145f762a98a41507668069dc4504`. New final source identity: **`8811785aa5b5d8cd17b3df259fada556a912280b2af8d05c6239a85e77b6db95`**. [Before source/evidence](before-source.json) and [final source freeze](source-freeze.json) contain exact before/after bytes and baseline hashes. Only API workflow and the composable test changed from the initial14 files; the other12 are byte unchanged.

All767 original Task5 report/evidence files still match their pre-repair hashes, including the original workspace/durable report SHA256 `f1d359f318d13877cf68e1afec6a3892b29f1dd17856d882f9d5f999c1e5e97a`. No Task0–4 archive was rewritten. New [owned-files.json](owned-files.json) is the complete current candidate path/hash census, with its own manifest excluded from its identity to avoid self-reference, exact commit-eligible paths and explicit root-owned exclusions. Workspace report mirrors are review attachments, not commit targets. Original owned manifest remains immutable. No staging/commit was performed.

## Rulings, concerns and remaining work

All **sixteen exact rulings and wrong-assumption costs** remain authoritative in the root-owned [controller-rulings-task5-review.md](../../controller/controller-rulings-task5-review.md), alongside unchanged earlier snapshots. The original report preserves implementation behavior/history and rulings1–15. Ruling16 permits actual legacy behavior coverage through the required new suites plus unchanged legacy real-flow execution; it neither permits cosmetic legacy edits nor waives actual behavior gaps. The historical ruling12 citation §4.17 is a clerical error: inherited debug draft invalidation is CONTRACT **§4.16** (text line1251, heading1119); §4.17 starts1264. Historical reports/snapshots are not rewritten. Successful snippet append retains normal debug invalidation and existing task overlays; it does not inject runs/results or preserve actionable stale debug preparations.

The Important I1 has an implemented, genuine RED/GREEN repair; independent re-review remains pending. Explicitly deferred minor evidence gaps from the first reviews remain open for mandatory final whole-branch triage: SPEC M2 needs selected-set/copied-key assertions after actual Shift box selection; SPEC M3 needs direct native dialog-close/apply-failure presentation evidence; QUALITY M2 needs precise revision and second/final projection atomicity assertions (the existing test directly mocks the first projection and its title overstates observed revision). No finding is silently closed or downgraded.

Browser numeric limitations remain: backend arbitrary JSON integers are unchanged, while frontend manual paste/raw snippet responses fail closed for unsupported unsafe integral tokens or nonfinite results, including signed/decimal/exponent spellings. User-facing refusal avoids silent numeric loss; finite backend JSON is not universally representable in JavaScript. Duplicate keys and invalid Unicode are rejected before normalization. Existing canonical JS draft semantics are retained. Staged @change-only input still waits conservatively for its normal commit/disconnected form, without duplicated values or source-form reset.

Exactly four inherited backend React deprecation warnings remain. Full FE contains23 unresolved el-pagination,4 router-view and15 Node localStorage warnings; zero newly introduced el-dialog resolution warnings. The Vite chunk-size advisory remains. Task4 host bootstrap/static admission/auth behavior/fixed174-byte control-envelope limits are unchanged: supplied malformed tokens may retain422, and the fixed fallback can exceed tiny configured caps. These are disclosed inherited limits, not repaired claims.

Task6 still owns backend-generated frontend golden, real PostgreSQL transaction/caller/concurrency/all-table preservation proofs, three formal frontend-run paths, capacity/performance observations, final whole-branch review and seven-dimension acceptance. Fake adapters/SQLite/test duration do not prove those guarantees. Root owns all review/status/integration decisions; this candidate remains frozen pending the two fresh scoped gates.

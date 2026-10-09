# TC-P6-03-06 fix round1 — I1 observer supplement

Status: **DONE_WITH_CONCERNS — frozen, uncommitted and unstaged; ready for controller-owned scoped SPEC/QUALITY reviews**. The shared Important I1 verification-harness defect is repaired with actual RED→GREEN evidence and corrected phase records. No product defect or product-source repair is claimed. Controller scoped review, whole-branch review, acceptance/status/DoD/navigation, commits and temporary cleanup remain **NOT_RUN by this worker**.

This durable supplement and `.superpowers/sdd/2026-10-08-workflow-p6-03-snippet-copy-paste/task-6-fix1-report.md` are byte-identical. Original implementation report, mirror, manifest and every old archive retain their original bytes. Resolve relative links from this durable location. This supplement **supersedes the original phase-isolation certification and the first fix coverage attempt**; those old PASS claims do not become trustworthy per-request proof retroactively.

## Review finding and exact scope

Read both complete [SPEC review](../../reviews/task-6-spec-review.md) and [QUALITY review](../../reviews/task-6-quality-review.md), with the unchanged brief/global constraints/highest CONTRACT and complete eighteen rulings/§4.16 erratum. SPEC I1: “Phase transaction proof can pass using a preceding request and suppress contrary isolation observations.” QUALITY I1: “transaction observer can certify an unobserved or wrong phase.” Both describe the same causal defect: a shared history retained a good earlier export; observer discarded contrary isolation and sampled only SET READ ONLY; later prepare/no-SQL phases could borrow that history. Neither established a product transaction defect.

Only three actual source files changed from the initial candidate: `p6_snippet_pg_fixtures.py`, `test_snippet_pg_contract.py`, `test_snippet_product_paths.py`. Other four Task6 source/config/golden files are byte-unchanged. No runtime/service/frontend product source, dependency, contract, node behavior or golden normalization changed. Minor findings remain controller-owned final triage; this fix does not broaden the per-card loop to bindings, adverse-export matrix or unrelated fixture lifecycle/build work.

Initial root candidate identity: `cdc715d375d6d267660db77060a3c9139a8fae172f63e35b034dd7a2d5dd98e5`; initial worker source identity: `2e28758ee6b60af186ec973d05e38d530984250ac0a535cfb27d02fc4d247d60`. [Initial-to-fix source diff](initial-to-fix-source.diff) and [fix source freeze](fix-source-freeze.json) bind exact old/current bytes for all seven source files. Current source identity: `aca712f1648277338c8110f2117157778021e6197da2276555675fa4919cd7c2`. [Original archive integrity](initial-archive-integrity.json) confirms the861 old manifest entries differ only at those three amended source paths, with original manifest bytes unchanged; root's862-file identity includes that manifest. `candidate-owned-manifest.json` supplies the complete current source/test/report/evidence census, including old retained history, excluding only this new self-referential manifest and root-owned controller/review/status artifacts.

## Observer repair and causal assertions

`readonly_phase` opens a new phase with a before digest, scoped request records and separate auxiliary observations. Each `request` has a phase-unique name and explicit facts requirement; ContextVars bind the actual synchronous/ASGI work to that request. Concurrent workers receive the phase explicitly, and a lock assigns distinct stable connection IDs. No shared effective-transaction history remains.

Every actual service SELECT and SET is bound to phase/request/connection/SQL index. The after-cursor probe records native SHOW isolation/read-only values **regardless of their value**, with probe role and attempted SHOW verbs. SELECT sampling catches omitted SET READ ONLY. A failed probe retains an incomplete sample and propagates failure; missing state cannot certify RR/RO. Each expected fact-bearing request requires its own fresh SELECT samples, matched by connection/index, and every observed state must be repeatable-read/on. A no-fact request requires both SQL and transaction samples to be empty. Earlier exports, other requests or digest queries cannot satisfy that assertion.

Own verification digest SQL is attributed `observer_digest` in a separate auxiliary list and never contributes service samples. The snapshot test explicitly attributes its second connection to `contrast_writer`; this distinct phase permits only that declared contrast writer and retains before/after content hashes. Its following zero-write phase again compares equal digests and requires fresh next-export/old-pin-prepare observations. SQL remains verb/table only; no parameters/rows/DSN are retained. Later formal audit-write phases remain separate from snippet read-only proof.

The facts matrix is literal and causal, chosen from the fixed request paths, not dynamically weakened when observations are absent:

| Measured path | Fresh facts-reader requirement |
|---|---|
| Caller pending/dirty provider source | Export and prepare individually require RR/on. |
| Snapshot first/next/old pin | First export, next export and old-pin prepare each require RR/on; explicit writer is separate. |
| Native success/rejected999/deleted pin | Each measured prepare requires RR/on. |
| Native pure ordinary missing-binding path | Ordinary future-plugin export and its early missing-binding prepare each require empty SQL/samples. |
| Native connect-refused503 | Measured prepare fails before reader starts and requires empty SQL/samples; prior setup/export is outside this phase. |
| Concurrent native child calls | Eight exports plus eight prepares each require their own RR/on observations, with sixteen distinct request names. |
| ASGI unknown-plugin wire and loop | Each export/initial-prepare/bound-prepare has no required asset fact read and is explicitly empty. |
| ASGI ordinary/child | Export, initial missing-binding prepare and bound prepare each require RR/on: these host paths read provider or child facts even before returning not-ready. |

[Final phase index](final-phase-index.json) binds **15 phase artifacts, 40 requests, 32 fact-bearing requests (including two deliberate negative counterexamples), 8 explicitly empty requests**, and15public schema records. Thirteen normal phase artifacts PASS; two intentionally faulty observer counterexample artifacts FAIL and are expected by passing tests. Each persisted sample links its precise request/connection/index; the index is independently checked against actual SELECT/sample sets. No empty exception/missing phase inherits an earlier RR/on sample.

## Genuine verification-harness RED→GREEN and retained failures

[observer-red-actual](observer-red-actual.log), exit1: both `test_observer_rejects_bad_prepare_after_good_export[wrong-isolation]` and `[missing-readonly]` fail “DID NOT RAISE”. Each executes a native good export, then a real prepare using a temporary faulty reader (READ COMMITTED/on or repeatable-read/off). The old observer incorrectly certifies it. This is **genuine verification-harness RED**, not product RED. The service reader is only temporarily substituted in the test; no product file is edited, faulty readers perform reads only, and the owned schema/counts remain unchanged.

With repaired observer the same two tests PASS by requiring the phase assertion to reject, asserting exact contrary state set and persisted statusFAIL. [observer-green-corrected](observer-green-corrected.log), exit0:15PASS/3warnings. The initial [observer-green](observer-green.log) was13PASS/2FAIL: I wrongly annotated the ASGI ordinary/child initial missing-binding requests as no-facts, and the fresh observer correctly rejected their observed reads. Correcting the literal matrix to facts-required strengthened the proof; golden/result assertions were unchanged.

Other retained harness failures are not RED: [observer-red](observer-red.log) exit1 could not import the /tmp artifact plugin through pytest's path; a guarded Python entry loads it explicitly. [focused-lint](focused-lint.log) exit2 found blind `Exception` catching; changed to finally-retention with propagation, so incomplete/failed probes fail closed. No failure log or source snapshot was rewritten.

The first attempted final unit gate passed3974tests but its early-import artifact plugin loaded workflow modules before pytest-cov start. [Raw coverage diagnosis](early-loader-coverage-failure.json) proves five product paths below80%: config9/15=60%, schema3/36=8.33%, admission84/107=78.50%, host service136/173=78.61%, snippet models59/132=44.70%. That coverage is **FAIL**, not final evidence. An intermediate diagnostic incorrectly expected config0/15; its assertion failed and the corrected actual counts/limitation are retained. The V2 plugin redirects already-collected `sys.modules` entries without early application imports; coverage and normal collection lifecycle are restored. Its new final-observations directory preserves earlier attempted performance/phase artifacts. This causal loader source correction justified the second final snapshot sweep; no suite was repeated after the passing final set.

## Required final gates on one current snapshot

[Nine final same-source gates](final-same-source-gates.json) bind `602` pre-run source/config/guard/entry/plugin/auditor inputs to SHA-256 `3c49e983d20080e19d74ec67465d6f937860494c076e439a53706631848de37b`. Every command exits0, records zero drift, and matches current bytes. Exact argv/cwd/source snapshots/private-env hash/trusted-launcher hashes/raw output are in each paired command/log file. The actual audit script is now included in these pre-run maps. Artifact-index/rewire helpers are retained separately with explicitly post-execution timing in [postexecution retention](postexecution-harness-retention.json).

| Final gate | Actual outcome |
|---|---|
| [BE unit coverage](final2-be-unit-coverage.log) | 3974PASS/457deselected/319warnings,227.77s,exit0. |
| [Native PG/product coverage](final-pg-product-coverage.log) | 15PASS/1React advisory,20.17s,exit0; unchanged backend golden compared exactly. |
| [FE full V8 coverage](final2-fe-full-coverage.log) | 99files/1112PASS,exit0. |
| [BE lint](final2-be-lint.log), [type](final2-be-type.log), [compileall](final2-be-compile.log) | All exit0; type zero errors/warnings. |
| [Forced FE type](final2-fe-type.log), [build](final2-fe-build.log) | Both exit0. |
| [Coverage/compatibility/dependency AST](final-coverage-compatibility-ast.log) | Exit0; fifteen interface/helper/Phase/model/dependency checks pass. |

[Actual final BE JSON](backend-final-coverage.json), [FE JSON](frontend-final-coverage.json), [whole-baseline audit](whole-scope-product-coverage.json): from `f7765fdc3596b72d45d38ce7370f485efa5b5628`, BE1298/1349=96.22%, FE322/323=99.69%; all nineteen actual changed product files and every nonzero denominator≥80%. Full per-file denominators, source hashes and missing lines are retained. The audit consumes the old immutable Git inventory only after matching every current product SHA; product bytes are unchanged. Actual final raw coverage replaces the failed early-loader measurement, not historical card coverage. Compilation/unit/functional/compatibility/coverage/backward/performance evidence therefore uses the current same-source gate set; controller seven-dimensional acceptance judgment remains pending.

## Actual final observations, warnings and unchanged boundaries

All15fresh schemas check exact retained identity/public fingerprints before creation, own search_path/FKs and unreachable public alembic table, then dispose/drop only the generated owned schema. Every public content/table-set and canonical relation/column/type/nullability/default/constraint/index structure fingerprint is unchanged before setup/before owned drop/after owned cleanup. Original guards and dedicated exact local PG/Docker-inspect restrictions remain byte-identical. No private-env contents/DSN, public/old-schema mutation, container start/reset, external LLM/HTTP/tracing transport, dependency install or cleanup expansion occurs. Original auto-review rejection/source/NOT_EXECUTED summary limitation is preserved, not retried or rewritten.

Final unit warning inventory: `{'ResourceWarning': 315, 'LangGraphDeprecatedSinceV10': 4}`; all319 are accounted for in [actual inventory](final2-be-unit-coverage-warning-inventory.json). Final PG emits one inherited React deprecation. First fix unit warning inventory was `{'PytestAssertRewriteWarning': 2, 'ResourceWarning': 319, 'LangGraphDeprecatedSinceV10': 4}` (325total); corrected affected GREEN had two new anyio/langsmith PytestAssertRewriteWarnings plus one React advisory. Those new warnings are retained and disclosed; the V2 loader resolves the underlying premature imports rather than adding warning filters. Final emission/test attribution is still not allocation-origin proof, and no warning-free or inherited-four-only claim is made. FE final literal warning occurrences `{'--localstorage-file': 15, 'Failed to resolve component: el-pagination': 23, 'Failed to resolve component: router-view': 4, 'Failed to resolve component: el-dialog': 0, '[Vue Flow]': 5}`; Vite `{'PURE': 2, 'mixed_imports': 2, 'large_chunk': 1}`. No broad unrelated warning/fixture/build repair is included.

Current final performance observations are tied to the actual artifacts below, with exact measured values; no literal from the stale original paragraph is used as current measurement. Fixed many_paths has128independent paths; workers4; each sample adds one repeated-paste request; catalog collection remains once per prepare. Timing/tracemalloc are observations, not RSS/SLO guarantees.

| Sample | Nodes/edges | Single/concurrent requests | Single/concurrent seconds | Tracemalloc peak bytes |
|---|---:|---:|---:|---:|
| ordinary | 3/3 | 5/10 | 0.19595558400033042/0.3485278330044821 | 10445569 |
| loop | 5/4 | 5/10 | 0.5302878750080708/0.3599261250055861 | 6833037 |
| many_paths | 1/0 | 3/6 | 1.110811750011635/1.7954918750037905 | 4692528 |

The three actual ASGI formal chains still validate/PUT/tasks with fake capabilities and real offline SDK/audit links; mounted VueFlow/Axios golden consumer remains unchanged and covered by final full FE. Its manual wiring uses actual JSON editor, validate/save UI, then direct actual Axios task helper; no clicked task-run UI or live ASGI-from-Vitest claim is introduced. Golden absence/null/nested/static/config assertions and only two task run-id/duration normalization rules remain unchanged.

Original disclosed browser numeric subset, nullable React audit span, tiny fixed413 envelope, cold host import lifecycle, inherited malformed-Bearer422, §4.16 debug invalidation and offline-only tracing scope remain. Original genuine Task6 **product RED remains NOT_OBTAINED**; this fix provides observer RED only. Initial reports/Minor findings remain immutable and controller final-triage owned. No root review/acceptance/commit/cleanup gate is self-approved or conditional PASS.

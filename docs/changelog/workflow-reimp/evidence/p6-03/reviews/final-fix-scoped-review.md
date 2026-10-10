# P6-03 ONE final-wave scoped re-review

**Spec-compliance verdict: PASS for the scoped I1 repair. Code-quality verdict: APPROVED for the actual repair diff, with the eight previously deferred nonblocking suggestions retained. I1: ADDRESSED. New Critical: 0; new Important: 0; new actionable Minor: 0.**

This closes the independent review of the single consolidated repair wave only. It does not declare overall P6-03 acceptance, documentation/DoD/navigation completion, integration readiness, or commit authorization. Those remain controller-owned. No suite was rerun, no service/client or database operation was executed, and no product/test/evidence source was patched by this reviewer. The only write is this report. No nested reviewer, staging, commit, cleanup or branch operation occurred.

## Scope, authority and identity

Repository: `/Users/gaorenjie/Documents/Coding/Company/pml-langgraph-agent`; branch `workflow-reimp`. BASE and HEAD both `dd88d088db79b435a0a602b5bc59fc6f0c630ae9`; index empty. Six tracked amendments are the exact validation, dialog, backend unit test, native product test, mounted test and generated golden files identified in the repair report. I inspected their full actual diff and relevant surrounding formal rules/callers. Generated golden changes were inspected structurally against old/current JSON and their producer/consumer, rather than treating thousands of repeated envelope lines as independent implementation.

`W/` below means `.superpowers/sdd/2026-10-08-workflow-p6-03-snippet-copy-paste/`; `E/` means `docs/changelog/workflow-reimp/evidence/p6-03/`; `F/` means `E/task-6/final-fix-wave/`; `F2/` means `F/final-source-2/`.

Binding inputs read: complete `W/final-fix-scoped-review-brief.md`, `W/final-fix-brief.md` including I1 verbatim, `W/global-constraints.md`, approved spec §3.3/§4.3/§5/§8, CONTRACT-v2 §4.18 and relevant frozen dependency/ref/Phase/catalog declarations, all eighteen retained controller rulings plus Ruling19, previous `E/reviews/final-code-review.md` and `E/controller/final-review-disposition.md`, complete `W/final-fix-report.md`, candidate JSON and scoped package. The subagent-specific stop in using-superpowers applies; this is a dispatched review task, not a new implementation workflow.

I independently checked every one of the **1515** candidate members against its recorded byte length and SHA-256: **zero mismatches**. Candidate identity is `177003af0bd6ab35f142ee6611311ca141b8e82e63e3b5fc51f4561c4819b829`; scoped package SHA-256 is `fd86e2d7159deaad881259d5fdf9b6c2ba6674f0077f4915286e76654cd965d2`. I read the controller integrity record recording 4346 protected prior files; that is the prior 4352-member whole-review set minus the six authorized current amendments, not a claim that every prior file remains the current product snapshot.

## Original findings disposition

| Original item | Status | File:line evidence and disposition |
|---|---|---|
| C0 — no Critical established | Retained; no repair required | Original `E/reviews/final-code-review.md:34`; no new Critical established in this diff. |
| **I1 — picker advertises unreadable paths** | **ADDRESSED** | Actual external sites accumulated at `app/workflow/validation.py:2666`; all-use cursor check at `:2494`; unified list scope filter at `:2749`. Dialog actual-use/phase/owner filter and grouping at `agent-web/src/views/workflow/WorkflowSnippetDialog.vue:15`, with filtered options at `:87`. Exact impossible binding and legitimate global contrast at `tests/unit/workflow/test_snippet_prepare.py:830`; all-use/phase/copied-owner contrasts at `:843`; actual-ASGI producer at `tests/integration/workflow/test_snippet_product_paths.py:289`; mounted received-option assertions at `agent-web/tests/components/workflow-snippet-dialog.spec.ts:58`. |
| M1 — independent guard inventory | **NOT ADDRESSED**, explicitly deferred | Original archived smoke `E/exp/fix-round-1/sources/3b156ca3f52b1dec7d0a702f13d183d8684d83c273c51ba892e5355f38d199e4.txt:16` and `:19`; unchanged by six-file repair. No new escape established. |
| M2 — permanent schema/order isolation regression | **NOT ADDRESSED**, explicitly deferred | `tests/unit/workflow/test_snippet_models.py:211` and `app/workflow/snippet_models.py:63`; unchanged. Immutable-interface evidence is not the requested permanent behavioral test. |
| M3 — direct source-adapter export branches | **NOT ADDRESSED**, explicitly deferred | `app/workflow/validation.py:2273`, `:2319`, `:2328`; untouched source entry branches remain among raw missing lines. New prepare tests do not close export-specific coverage. |
| M4 — immediate Shift selection/export assertion | **NOT ADDRESSED**, explicitly deferred | `agent-web/tests/views/workflow-snippet-real-flow.spec.ts:62`; unchanged. New picker assertions do not assert Shift selection. |
| M5 — native close/apply-callback failure assertions | **NOT ADDRESSED**, explicitly deferred | Native close handler is now `agent-web/src/views/workflow/WorkflowSnippetDialog.vue:50` after inserted code; callback catch remains `agent-web/src/composables/useWorkflowSnippet.ts:92`. New dialog 96/96 changed-line coverage does not prove these precise behaviors. |
| M6 — observable revision/second-projection proof | **NOT ADDRESSED**, explicitly deferred | `agent-web/tests/workflow/v2-snippet.spec.ts:66`; unchanged. Repair does not change application/projection construction. |
| M7 — exact golden-adapter bindings assertion | **NOT ADDRESSED**, explicitly deferred | `agent-web/tests/views/workflow-snippet-cross-path.spec.ts:45`; unchanged. New missing-candidate adapter does not close the old ready-envelope selection assertion gap. |
| M8 — fingerprint-failure fixture cleanup | **NOT ADDRESSED**, explicitly deferred | `tests/integration/workflow/p6_snippet_pg_fixtures.py:224` and `:229`; unchanged. Successful public/owned cleanup observations do not establish the failure path. |

M1–M8 retain the previous report's nonblocking severity and controller disposition; they are not eight new repair defects or silently closed findings. Older resolved findings retain their original closure and historical raw limitations. This scoped review did not reopen untouched code as a new broad review.

## I1 causal and semantic assessment

Backend eligibility is based on the candidate's real `_RefSite` locators, after actual requirement rebuilding and one-pass redirect identity tracking. The newly accumulated map retains the original complete external path even where several originals converge at one actual value site. Accumulation happens before the missing-binding skip, so a missing target contributes its real use location without acquiring validation authority. Incoming `dependencies[].uses` is not consumed as permission.

`_snippet_cursor_owners` checks every actual use for each complete external path before adding any owner for that path. It reuses `_RefScope.body_of`, `site.late`, the unchanged `_check_sys_ref` pre-body rule and the existing while-body iteration_item restriction. Its union across *independently eligible paths* supports the single unified DTO list; it does not imply every list entry is eligible for every requirement. The dialog performs that per-requirement intersection. Formal hard rejection remains in the unchanged `_check_ref_site`/visibility/sys checks; no REF_LOOP_SCOPE downgrade was added.

The backend list excludes existing body outputs/meta regardless of displayed metadata, excludes copied node outputs, and offers generated cursor rows only for actual copied owners with at least one all-use-eligible full path. Global paths remain available with the pre-existing pending-wiring caveat. It calls `_snippet_variables(candidate, scope)` once at `validation.py:2752`, adds no graph copy per dependency, public fields, path owner segment, runtime client or registry action.

The dialog retains the returned key map with catalog/requirements while binding edits invalidate preview, and clears it on pasted-text change/close. It resolves nodes and retained edge-condition sources from rebuilt response uses, computes body versus late loop phase, handles the formal non-strict true spellings and string `false`, and refuses iteration_item when any use is in a while loop. Each identical full target path becomes one option, with the applicable copied-owner labels joined. This resolves the old duplicate option identity without changing frozen path syntax. Backend binding validation remains authoritative.

The inspected actual DTOs and assertions provide these contrasts:

| Actual use scenario | Current cursor result |
|---|---|
| ordinary node outside loops | neither cursor; old target body output absent |
| copied body node | copied loop index and item available |
| retained body edge condition | both available at after-node phase |
| exit_when boundary | both available after body |
| check_before_first=true boundary | neither available |
| check_before_first="false" boundary | both available |
| loop items before execution | neither available |
| while body | index available; item absent |
| same full path in body and outside | neither available for that path |
| separate body/outside full paths | cursor offered only on the body requirement in mounted picker |
| repeated object/template occurrences | all actual use locations retained; legitimate cursor stays available |
| same full path in two copied loops | one path option with both copied owners; index/item legal at each use |

The ordinary regression also submits the rejected old body path and asserts `REF_LOOP_SCOPE`/no patch, then submits a legitimate global predecessor and asserts ready plus `REF_SIBLING_INVISIBLE` draft diagnostic. Thus the repair does not equate scope impossibility with pending wiring, or hide all loop cursors as a shortcut.

## Evidence independently inspected

I read raw backend/mounted RED and GREEN, generation commands/raw outputs and their source maps; checked old validation/dialog snapshots against repair HEAD and new snapshots against current bytes. Backend RED has 11 desired-behavior failures/73 deselected with old product; mounted RED has 11 desired-option failures and 3 existing controls against the actual old ASGI-generated fixture. The old fixture SHA `6788ae60994bc65434d9d7c0fd874330ddb582fcebcc85d60a8e62672845e61c` is the approved generation drift and the following mounted RED's archived input. This is causal product RED, unlike the preserved prior exit-zero bug probe.

The unapproved first generation attempt stopped at Docker-inspect socket setup and is correctly labeled harness ERROR. The approved generation attempt produced old DTOs then failed the desired candidate assertion. GREEN generation ran actual routing/prepare with `P6_WRITE_GOLDENS=1`; its single intended fixture drift is the current SHA `27d6aa0b2bcb67eee490fcd3fc39a51850048a3a000f6dc797acdc6cbde2056a`. The unchanged `golden()` at product test `:142` generates from received ASGI data in generation mode and compares complete JSON objects in normal mode. Only root golden keys `loop` and new `eligibility` differ from repair HEAD. Current mounted GREEN is 15 passes, including twelve scenarios. Backend focused GREEN is the earlier 84-test module; current final whole-unit run includes the subsequently added string-false contrast. These snapshots are not conflated.

I independently checked all nine F2 command/raw hashes, full argv/cwd/exit/drift, **613** archived/current source inputs in each command, and equality of all nine maps. Zero hash/current/archive mismatches and zero drift. Input-map identity is `5f1033d683617cf352cfcd85d8800d8c35f25b4bb3695d98573bad19ec5f73a3`. The earlier **607-input** attempt remains prior chronology; the EOF-only correction justified the replacement sweep. No old successful suite was relabeled current.

| Current gate | Observed retained result |
|---|---|
| backend lint / pyright / compileall | each exit 0; actual raw output inspected |
| full unit + strict markers + coverage | exit 0; 3986 passed, 458 deselected, **311 warnings** |
| full FE Vitest + raw V8 | exit 0; 99 files, 1124 passes; dialog 15 passes |
| forced FE type / build | each exit 0; build advisory output retained |
| dedicated PG/product + appended coverage | exit 0; 16 tests, one React advisory; normal exact golden comparison |
| coverage/compatibility/dependency AST | exit 0; 19 changed product files and 15 checks |

I inspected the archived runner and collection plugin: product modules are routed only if already in `sys.modules` at collection; the plugin does not early-import application code before coverage. Post-execution synthesis/sealing remains labeled metadata work. The current raw unit summary's **483.80s** and command record's **406.13952974999995s** remain distinct original readings; I do not normalize either or infer a cause. The current warning summary is 311, not the earlier 319; the separate reporter sealing provenance is explicit and does not retroactively change executed gate inputs.

I independently recomputed all whole-baseline changed executable product rows from actual Git U0 added lines and current raw Python executed/missing and V8 statement-start/max-hit counters. **Backend 1317/1367 = 96.34%; frontend 358/359 = 99.72%; all 19 rows match exactly and every nonzero row exceeds 80%; no zero denominator.** Validation is 375/398; dialog is 96/96. This checks measured changed-line coverage, not all branches or deferred assertions. The new repair logic lies in measured executable lines; missing old branch evidence remains visible.

I read F2 phase index and its actual raw observations and independently checked all 27 raw phase hashes/object correlation: 52 requests, 32 fact-bearing, 20 explicit no-fact, 109 samples. Each SELECT has matching connection/SQL-index samples; samples also legitimately include SET and each sample points to its matching connection. Normal PASS phase samples are repeatable-read/on. All twelve candidate phases have empty SQL/sample lists, unchanged before/after digests and PASS. The two deliberately wrong-reader FAIL phases are observer contrasts inside passing tests, not current product gate failure; the snapshot writer contrast remains separately labeled. All 16 raw public records have equal content and structure before/before-owned-drop/after-owned-drop and only-owned-schema-drop true. Three raw formal-chain artifacts and current native test assertions retain later intentional execution/audit separation. No native/database execution occurred during this review.

The immutable-interface record and actual six-file diff preserve shared DSL/catalog/snippet DTOs, topology, path parser/legacy rewrite helper, composable, dependency manifests/locks, Phase and exception models. The root's broader integrity/public-declaration/coverage audit was read as corroboration, not substituted for actual repair inspection. Fixed-batch performance observations retain one catalog call per request; many-path 3 single + 6 concurrent + repeat gives 10 calls, not one per dependency.

## New breakage, out-of-scope observations and limits

No concrete new Critical, Important or actionable Minor was established in the actual repair. No unresolved concrete doubt required a focused runtime probe; none was requested or autonomously executed.

Out of scope for this repair are the eight explicitly deferred suggestions above, untouched broad feature behavior, root acceptance/status/navigation cleanup, commits/push/merge/deploy, and further maintenance of SQLite/React/frontend/build warnings. These are retained for root disposition, not newly certified by this report. The old original Task6 characterization **product RED NOT_OBTAINED** remains historical under Ruling19; this distinct I1 repair has its own genuine RED and does not rewrite that history.

Current evidence does not prove live browser/OS permutations, real provider/tool/network reliability, remote trace ingestion, production latency percentiles/RSS/SLOs, arbitrary native guard exploit resistance, or the unmeasured native adverse-export/exception outcomes. Browser numeric subset, cold-host registration, tiny error envelope, inherited malformed-token mapping, old all-evidence whitespace FAIL, and original source-timing/observer limitations remain as previously ruled. Fixed-batch timings and Python tracemalloc are only their stated measurements. Public fingerprint failure cleanup is still untested/unfixed; successful drop proof is narrower. Line coverage does not close M4–M7 behavioral assertion gaps.

**Final scoped judgment:** I1's actual-use/all-use/copied-owner candidate requirement and its causal mounted/backend proof are satisfied without changing frozen public contracts or weakening rejection. Spec PASS and quality APPROVED apply to this frozen repair only. Controller-owned overall acceptance/documentation/commit decisions remain pending.

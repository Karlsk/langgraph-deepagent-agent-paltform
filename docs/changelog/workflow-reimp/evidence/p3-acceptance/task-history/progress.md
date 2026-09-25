# SDD ledger — plan: docs/superpowers/plans/2026-09-25-workflow-p3-audit-run-tree.md

Base: 12744a8; branch workflow-reimp. User approved concrete plan 2026-09-25. Current branch and sequential fresh implementer/reviewer method inherited. All 7 contract decisions in p3-preflight.md. EXP-CALLBACK CLOSED. Baseline unit 2615 passed /228 deselected; lint/typecheck pass. Docs/plan committed d4564e8; initial isolated DB migration to s6b9d3f0a5c2 exit 0. Task 1 dispatched.

## Preflight interface scan

| Tasks | Producer/consumer and finding |
| --- | --- |
| 1/2 | ports/model meta → recorder fields; agree |
| 1/3 | RunContext actual inputs → lifecycle; agree |
| 1/4 | RunContext inputs → chat turns; agree |
| 1/5 | NodeMeta fields → callbacks; agree |
| 1/6 | node meta/status → API; agree |
| 1/7 | NodeMeta iteration/meta → loops; agree |
| 1/8 | schema → retention; agree |
| 2/3 | recorder → lifecycle and atomic API writer switch; agree |
| 2/4 | independent recorder Sessions → threadpool chat; agree |
| 2/5 | DB metadata → host callback observer; preserve engine direction |
| 2/6 | rows → authorized API; agree |
| 2/7 | same-call stack vs across-tick loop → host activation map; explicitly split |
| 2/8 | run/node tables → cleanup; transaction and running guard agree |
| 3/4 | host run_ctx seam → chat; agree |
| 3/5 | private per-invocation metadata → host observer; agree |
| 3/6 | atomic API switch → API reads; no duplicate writer |
| 3/7 | ordinary wrapper → logical loop lifecycle; synthetic barriers excluded |
| 3/8 | running lifecycle → TTL skip active trees; agree |
| 4/5 | threadpool run ctx → trace ctx; experimentally verified |
| 4/6 | session inheritance → ownership filter; agree |
| 4/7 | independent child context → loop task child; agree |
| 4/8 | chat release mode → retained; agree |
| 5/6 | span/tokens metadata → API serialization; agree |
| 5/7 | invocation ContextVar → Send isolation; experimentally verified |
| 5/8 | finished tracing → retained/deleted audit; no live SDK dependency |
| 6/7 | rows/sub_run_id → loop instance API detail; agree |
| 6/8 | config additions → separate settings; agree |
| 7/8 | logical loop start/finish → skip running trees; agree |

| Task | Internal agreement |
| --- | --- |
| 1 | Files, tests and deliverable agree; additive migration only, old migration fixture must restore new head |
| 2 | Files, tests and deliverable agree; frozen void recorder, host-owned row IDs |
| 3 | Files, tests and deliverable agree; atomic writer replacement; actual normalized inputs |
| 4 | Files, tests and deliverable agree; focused isolated chat integration |
| 5 | Files, tests and deliverable agree; real SDK recipe and host-only internal mapping |
| 6 | Files, tests and deliverable agree; shared ownership filter before pagination |
| 7 | Files, tests and deliverable agree; one logical loop row, per-body instance rows, no direct nested loop |
| 8 | Files, tests and deliverable agree; debug completed trees only; manual cleanup, no scheduler |

## Rulings

Ruling: use exact 127.0.0.1:15449 test profile instead of planned 15439 — 15439 is occupied by unrelated batfish container; preserve strict host/database/user validation and adapt timestamp fixture — cost if wrong: test environment setup/review rework, no existing DB mutation.
Ruling: Task 1 updates historical timestamp migration test to accept and restore its incoming head rather than asserting it is latest forever — adding an approved migration otherwise invalidates the old fixture — cost if wrong: regression test loses target isolation, so retain live DB identity and preservation assertions.

## Resources

Owned container codex-workflow-p3-db, ID 1e00bc0e5ab28d6616be31ea7ee91eceb8c57d445b8623d7005d259dc5abd570; label codex.task=workflow-p3-audit; local port15449; tmpfs; mounts empty. Verified SELECT current_database(),current_user = workflow_fix01_test,workflow_test. test-env.sh contains only explicit test configuration. No other container may be changed.

## Tasks

Task 1: review in progress (/root/p3_t1_review; base d4564e8, head91f17de). Impl /root/p3_t1 DONE. Unit2618/229deselected, lint/typecheck pass; PG4 + sharedfixture1 + incoming-u7restore3 pass. DB u7 head. Report task-1-report.md, review package review-d4564e8..91f17de.diff.
Task 2: pending
Task 3: pending
Task 4: pending
Task 5: pending
Task 6: pending
Task 7: pending
Task 8: pending

Final review / RDP verification / durable reports: pending. Save reports before scratch cleanup; do not push/merge.

Task 1: complete (commits d4564e8..91f17de, review clean). Reviewer /root/p3_t1_review: Spec PASS, Quality APPROVED; no findings. Cross-task field population/redaction/API gap resolved as explicit Tasks2/3/6/7 requirements, not missing Task1 behavior.
Task 2: implementing (base91f17de, fresh implementer dispatched next).

Task 2: review in progress (/root/p3_t2_review, gpt-6-astra high; base91f17de head6dc0952). Impl /root/p3_t2 DONE; focused4, PG2, fullunit2622/231 deselected, lint/typecheck pass. Review asked to verify valid DSL ref/template/code preservation and free-text Basic/quoted credentials, based on concrete sanitizer inspection; not yet findings.

Task 2: fix round 1/5 in progress; reviewed head6dc0952. Both Important findings accepted: snapshot preservation corruption and incomplete Basic/quoted runtime credential redaction. Original implementer /root/p3_t2 resumed with full task-2-review.md; requires RED/GREEN regression evidence and scoped re-review. Task3 not dispatched.
Task 2: fix round 1/5 scoped review in progress (/root/p3_t2_fix_review; diff6dc0952..ab553e4). Fix evidence focused11, PG3, fullunit2629/232deselected, lint/typecheck pass. Report and RED/GREEN retained.
Task 2: fix round 1/5 (1 addressed, 1 open — runtime Basic/quoted redaction addressed; snapshot nested secret container leaks and quoted Python annotation corrupts; commits6dc0952..ab553e4). Report task-2-fix1-review.md. No out-of-scope observations.
Task 2: fix round 2/5 implementing (/root/p3_t2 resumed; baseab553e4). Accepted concrete valid-DSL counterexamples; no contract change. Requires regression RED/GREEN and scoped re-review.
Task 2: fix round 2/5 scoped review in progress (/root/p3_t2_fix2_review; diffab553e4..05ad340). Focusedunit11, PG4, fullunit2629/233deselected, lint/typecheck pass. AST literal masking and secret-container traversal replaced ambiguous regex; explicit syntax-invalid-code fallback limitation in report, reviewer asked to assess against task usage.
Task 2: fix round 2/5 (prior snapshot counterexamples addressed, 1 new Important open — valid Python password string concatenation bypasses AST Constant-only masking; commitsab553e4..05ad340). Report task-2-fix2-review.md.
Task 2: minor (deferred): syntax-invalid Python source is preserved verbatim and can retain a literal for direct adapter callers; normal PythonConfig rejects it before start_run. Finalreview must triage (task-2-fix2-review.md), no silent discard.
Task 2: fix round 3/5 implementing (/root/p3_t2 resumed, base05ad340). Valid composed literal masking regression required; preserve dynamic refs/annotation structure. Next unsuccessful round requires fresh more-capable implementer per skill.
Task 2: fix round 3/5 scoped review in progress (/root/p3_t2_fix3_review; diff05ad340..c94d836). Focusedunit11, PG5, fullunit2629/234deselected, lint/typecheck pass. Static Add/Mult/constant f-string literal selectors; dynamic-expression/no-general-dataflow boundary and invalid-syntax limitation retained for final review.
Task 2: fix round 3/5 (1 addressed, 0 open — static Python expression credential leak addressed, no new Critical/Important; commits05ad340..c94d836). task-2-fix3-review.md. Prior runtime and snapshot counterexamples closed in earlier rounds; aggregate Spec PASS / Quality APPROVED. Minor syntax-invalid fallback remains ledgered for final review.
Task 2: complete (commits91f17de..c94d836, review clean). Cross-task actual worker/lifecycle propagation and safe caller failure handling assigned Task3; across-cursor logical loops assigned Task7, both retained explicit gates.
Task 3: implementing (basec94d836; fresh /root/p3_t3 dispatch next). Additional dispatch context and handoff notes carry integration constraints, no public contract changes.
Final-review minor (controller observation): app/models/workflow_run.py existing docstrings still describe runstatus success/failed, nodestatus success/failed/skipped, trigger api/session/schedule and mode debug/release. P3 current contract is running/success/failed, api/chat/subworkflow, debug/release/single_node. Runtime fields are unconstrained str; this is documentation drift for final closure, not another schema change.
Task 3: review in progress (/root/p3_t3_review gpt-6-astra high; basec94d836 heade6c6a1a). Implementer /root/p3_t3 DONE_WITH_CONCERNS; final required fullunit2644/236deselected, focused230, PG2, lint/typecheck pass. Private interfaces recorded task-3-report.md/handoff-notes.md.
Final-verification follow-up: Task3 auxiliary workflow-only coverage command exited1,1693passed/1failed importing Pydantic RootModel in existing server-bootstrap test; exact isolated test and final fullunit passed. Baseline provenance/root cause UNKNOWN, not established pre-existing. Save task-3-workflow-coverage.log and isolated/full evidence; final acceptance must include required workflow suite/current coverage evidence, never count auxiliary command as passed. Report remains honest; no unrelated dependency fix authorized merely on speculation.
Task 3: complete (commitsc94d836..e6c6a1a, review clean). Independent Spec PASS / Quality APPROVED. Cross-task ⚠ resolved as approved explicit Tasks4chat,5SDK,7loops obligations, not missing Task3 behavior. Review task-3-review.md.
Task 3: minor (deferred) M1 — auxiliary coverage startup runtime-import failure (not collection failure) provenance unknown; retain final-verification follow-up above. Required final gates all green, no other findings.
Task 4: implementing (basee6c6a1a; fresh /root/p3_t4 dispatch next). Task3 bridge/context seam ready; current branch, sequential workers unchanged.
Ruling: fold the verified callable-name audit failure defect into Task4's sequential change/review — Task5 handoff inspection found _record_best_effort accesses action.__name__ after failure, but valid functools.partial recorder callables lack it; offline probe escaped AttributeError, violating existing TC-P3-02 best-effort — cost if wrong: one small helper/test change to revert; no public contract/behavior scope expansion. Added exact follow-up to task-4-brief.md; worker must preserve safe exception suppression.
Task 4: review in progress (/root/p3_t4_review gpt-6-sol high; basee6c6a1a head17bee17). Impl /root/p3_t4 DONE; focused37, guardedPG1 (three roots+three children acrossinvoke/stream), fullunit2647/237deselected, lint/typecheck pass. Appended TC-P3-02 callable-name fix has RED business failure and GREEN regression. Diff/report retained.
Task 4: complete (commitse6c6a1a..17bee17, review clean). Independent SpecPASS/QualityAPPROVED; no findings. Live-service ⚠ resolved by approved offline/focused integration scope; authenticated call-site propagation inspected. Callable-wrapper failure fix independently accepted.
Task 5: implementing (base17bee17; fresh /root/p3_t5 dispatch next). SDK EXP CLOSED, genuine offline production tests required. task-5-dispatch-context.md carries reviewed private interfaces and current host seams.
Ruling: Task5 preserves a caller-supplied trace_id; when absent it reuses a valid active upstream SDK trace, otherwise generates a fresh trace ID — preserves real chat parentage while maintaining context/sys/DB/SDK equality, and no frozen contract requires distinct trace IDs for separate roots already within one upstream trace — cost if wrong: adjust host trace-boundary policy and its exporter assertions; no public port/schema change. Require independent-root isolation and upstream-parent offline tests.

Task 5: review in progress (/root/p3_t5_review gpt-6-astra high; base17bee17 heada44edfe). Impl DONE; unit2655/248deselected, SDK/PG11, focusedcoverage60 tests/98%, lint/typecheck clean. Per-attempt probe, identity callback merge, host SDK context+masking; exact Send per-instance usage and ancestry assertions retained. Report notes initial24 fake-signature regressions fixed and logs retained. Command envelope used tail/cat after pytest; pytest final summaries show results but original shell exit status not separately captured. Final acceptance must capture actual command exit codes.

Task 5: complete (commits17bee17..a44edfe, review clean). Independent SpecPASS/QualityAPPROVED, no Critical/Important/Minor. SDK parent-test ⚠ is resolved for Task5 by actual Task4 async chat invoke/stream worker/PG evidence + closed EXP worker propagation + inspected shared inline handler wiring; no missing production path. Whole-P3 combined actual-chat + genuine-SDK acceptance remains required additional validation, carried into Task7 context (execution isolation) and final acceptance. Other ⚠ items are approved remote UI exclusion and Task7 loop ownership.
Task 6: implementing (basea44edfe; fresh /root/p3_t6 dispatch next). Authorized query predicate + DTO/compatibility scope only.

Task 6: review in progress (/root/p3_t6_review gpt-6-astra high; basea44edfe head57a3d98). Impl DONE; unit2688/249deselected, focused231, guardedPG1, lint/typecheck0warnings; actual exit statuses retained. Unified DB owner predicate, complete lineage arrays, full node detail and optional fixed Sunset; spec§8.1 actual-shape documentation.

Task 6: complete (commitsa44edfe..57a3d98, review clean). Independent SpecPASS/QualityAPPROVED; no findings. Cross-task ⚠ resolved by Task3 reviewed recorder/atomic writer and Task4 real chat-child session persistence; targetguard was independently reviewed in Task1 and used in all PG evidence. Full integrated suite remains final acceptance.
Task 7: implementing (base57a3d98; fresh /root/p3_t7 dispatch next). Logical loop activation/parallel instance lifecycle plus bounded actual chatgraph+SDK acceptance follow-up in dispatch context.

Final-review minor (controller observation): ports.py ChatModelFactory comment still says returned object only requires invoke(messages), while approved Task5 now always passes config. Update descriptive contract comment during final fix/closure if reviewer confirms; Callable signature itself remains unchanged.

Task7 checkpoint: initial focusedunit72/PG10 green; expanded PG19 covers reverse-completion Send, child-owned same-key loop, branch skip and cycle/join. Private compiler-owned body->cursor binding carries iteration without public VarPool marker. Further RED exposed lost max warning when truncated parallel dispatch later fails in body; implementer fixing before final gates.
Ruling: allow a private bounded-activation tag set alongside pending loop tags so failure drain retains the exact max-iterations warning — decision occurs before parallel body completion, so a later exception must not erase it; still only opaque (node key, activation ID) tags in engine and no DB row IDs — cost if wrong: rework private collector bookkeeping and its focused failure regression, no public port/schema change.

Task 7: review in progress (/root/p3_t7_review gpt-6-astra high; base57a3d98 headfcdf21f). ImplDONE; unit2702/274deselected, focused77, guardedPG+SDK39 inclactualchatSDK2; lint/typecheckclean; addedstatementcoverage105/106. Failed bounded-loop warning fixed with RED/GREEN; exact backward-compatible private compiler cursor binding, per-run activation sets and host row map. Unit-only host coverage selector warning documented, PG measurement includes host changed lines; final directory-selector coverage will avoid false source assumptions.

Task 7: complete (commits57a3d98..fcdf21f, review clean). Independent SpecPASS/QualityAPPROVED; no Critical/Important. Task5 actual-chat SDK coverage follow-up CLOSED by reviewed real invoke/stream->threadpool->bridge->childLLM exporter tests. Other ⚠ items are separate final acceptance, approved live UI exclusion and no in-scope checkpoint-resume entry; reused SDK fixture had Task5 independent review.
Task 7: minor (deferred): unit-only dotted host coverage selector emitted module-not-imported; separate PG measurement covered all19 changedhoststatements. Preserve warning, no cosmetic rerun; final directory-selector combined coverage addresses measurement configuration (task-7-review.md).
Task 8: implementing (basefcdf21f; fresh /root/p3_t8 dispatch next). Retention-only task with explicit manual transaction, positive7dayTTL and concurrency boundary handoff; final review/verification remains controller-owned.

Ruling: Task8 host-private retention requires fresh READ COMMITTED PostgreSQL Session and takes SHARE ROW EXCLUSIVE workflow_runs table lock before recursive eligibility/recheck — row locks alone cannot prevent child INSERT phantoms because root/parent links have no FKs; explicit manual operation requires quiesced/drained producers and forbids late old-root backfill, without claiming protection after commit — cost if wrong: audit writes wait during the manual transaction, and caller/database support requires adjustment; no recorder/port/schema expansion. Worker must test actual in-flight child/status commits, lock conflict, strict terminal statuses and cycle-safe closure, with identical preview/delete predicates.

Task 8: review in progress (/root/p3_t8_review gpt-6-astra high; basefcdf21f head979a447). ImplDONE; focusedunit13/PG9, fullunit2715/283deselected, lint/typecheckclean. Real lock-wait/inflight commit/INSERT timeout, rollback+cascade and executable identical manual SQL evidence. Boundary/ruling explicitly documented p3-debug-retention.md; current code tree clean.

Task 8: fix round1/5 in progress (/root/p3_t8 resumed; reviewedhead979a447). Accepted Important/P1 cross-root deletion defect, independently confirmed with exact SQL and guardedPG temporary-table probe: A expired completeddebug, B runningdebug, C.root=A/parent=B; selected(A,A),(A,C) deleted C while B retained. Full finding task-8-review.md; helper/manualSQL regressions for running/release/fresh protected roots required. No task8completion; whole-P3 review-12744a8..979a447 package is preliminary/stale after fix, regenerate with final head.

Ruling: reject a retention candidate in full when any member references an existing ancestor outside its own downward closure, including when both conflicting roots otherwise expire — ambiguous ownership must not partially delete either tree; missing ancestor IDs remain tolerated — cost if wrong: conflicting expired debug trees are retained beyond TTL until ancestry is repaired; no schema/port changes. Fix1 helper/manual SQL and regression matrix implement this conservative rule.

Task 8: fix round1/5 scoped review in progress (/root/p3_t8_fix_review gpt-6-sol high; diff979a447..83c2c56). Fix adds full-candidate external existing ancestor guard to helper/manualSQL. RED32 genuine unsafe deletions; intermediate32 detachedfixtureerrors preserved, finalPG43 pass (32crossrootmatrix+2missing/cycle+9existing), unit13/full2715/317deselected, lint/typecheckclean. No source/port/schema expansion.

Task 8: fix round1/5 (1 addressed,0open — cross-root deletion guard closed; commits979a447..83c2c56). Scoped independent reviewer found no new breakage/out-of-scope observations, task-8-fix1-review.md.
Task 8: complete (commitsfcdf21f..83c2c56, review clean afterfix1). Aggregate SpecPASS/QualityAPPROVED; no unresolved task8finding. Remaining ⚠ finalacceptance/docs belongs nextphase.
All Tasks1–8 complete. Whole-P3 independent review dispatch next (/root/p3_final_review gpt-6-astra high), range12744a8..83c2c56, packaged423332bytes. Final-review-context.md carries constraints/deferreditems; review is codegate, not final RDP acceptance.

Final integrated review: SpecFAIL/QualityWITHFIXES at83c2c56. I1 confirmed generic snapshot secret-key matcher corrupts legitimate max_tokens/api_key_env; consolidated fix wave will address I1 + descriptive M1. M2 invalid-source direct-adapter fallback remains explicit nonblocking limitation per reviewer (normal compiled path rejects invalid syntax before recording). Formal verification blocked pending fix and scoped review.

Final fix wave committed23c1234 (base83c2c56); I1 structural LLM/React config preservation + actual DB reparse regression, M1 descriptions corrected. Final focusedPG7/fullunit2715/lint/typecheckpass. M2 remains documented nonblocking direct-adapter limitation. Initial sandbox-denied attempt was overwritten by intended RED capture; report explicitly discloses missing original log, final required checks have exact saved exit records. One scoped review /root/p3_final_fix_review gpt-6-sol high in progress.

Final scoped review at23c1234: I1 NOT ADDRESSED for valid coercible max_tokens string (e.g. "123"): LLMConfig converts to123, selected WorkflowDefinition raw config retains string, whitelist masks it, persisted validation fails. M1 addressed; M2 remains deferred. This is load-bearing complete-snapshot contract failure, not parkable as minor. Final-wave cap reached; user asked asynchronously to authorize one additional focused fix/review before acceptance. No further source changes or passing milestone claim while answer pending.

User approval (2026-09-25, latest 确认): explicitly permits one additional focused final fix + independent scoped review beyond Superpowers final-wave cap, then formal verification/document closure. Resume original final-fix implementer for I1 coercible input boundary; no new product/contract scope.

User-authorized final fix2 committed176a48d (base23c1234), actual LLMConfig/ReactConfig validation before structural preservation, retains raw integer/string/float/bool/None; invalid literal fallback masked. RED6coercion failures; GREEN11focused/16PGrecorder/fullunit2715/lint/typecheck0. Scoped reviewer /root/p3_final_fix2_review gpt-6-sol high dispatched; no formal acceptance until result.

Final fix2 scoped review PASS at176a48d: I1 ADDRESSED, no new breakage. M1 closed, M2 explicit nonblocking direct-adapter limit. Broad review + fix1/fix2 reviewed ranges cover full P3 base12744a8..176a48d. User-authorized cap override complete. Durable reports archived; formal rdp-verification next.

Formal verification found public register_workflow parameter mismatch at176a48d: CONTRACT§4.11 defn: WorkflowDefinition versus implementation definition: dsl.WorkflowDefinition; exact mismatch predatesP3 base12744a8. Module-qualified annotation denotes same class but keyword-name mismatch is real current contract failure. Must FAIL, never waive as baseline. Finish current immutable snapshot verification first, then minimal implementation alignment + keyword regression + scoped review and affected verification refresh. This corrects clear implementation violation of authoritative contract (rdp-imp§2), no contract amendment or scope change.

Formal snapshot176a48d checks complete: unit2715 (371SQLiteResourceWarning), integration269, workflowcoverage1763, API/runs283, changedcoverage647/690=93.77% (no unmeasuredfiles), compile/lint/type/machinegates/offlineimport pass; liveDB/headrestored. Publicsignaturecheck FAIL solelyregister_workflow; overallFAIL report verification-176a48d-report.md. Ending trackedtree/source unchanged. Fresh /root/p3_signature_fix gpt-6-sol high dispatched minimal contractalignment, no source writer overlap.

Evidence packaging issue: verifier-created final-machine-gates.py entered repository lint scope and blocked signature-fix make lint. Controller renamed this nonproduct evidence script to final-machine-gates.py.txt (same bytes), matching archival helper convention. Original command metadata retains executed pathname; reproduction copies archived script to temp before execution. Preserve failed lint log; rerun affected lint gate. No product code changed.

Acceptance signature fix963faa4 committed (base176a48d), exact defn:WorkflowDefinition with keyword registration/execution regression. REDunexpectedkeyword TypeError; focused39/fullunit2716/lint/type/signature26checks pass; evidence-helper lint failure retained and resolved by archival .py.txt. Fresh scoped reviewer /root/p3_signature_review gpt-6-sol high dispatched. No final acceptance yet.

Acceptance signature scoped review PASS963faa4: exact activev2§4.11 confirmed, keywordbehaviorregression and local-only rename, no newbreakage. Historicalv1 parameter differs but explicitlysuperseded; no authorityconflict. All blocking source findings closed. Resume formalverifier at963faa4 with refreshcontext, preserve176a48dfailedsnapshot.

Formal final963faa4 PASS: seven dimensions, TC01..09 and all8DoD; fullunit2716/integration269/API283/signatures26/26, changedcoverage653/696=93.82%, addedbranches182/206, no unmeasuredfiles. Root inspected current command exits/report/matrices; all mandatorygreen. SQLite371warnings and M2directinvalidsource remain explicit nonblocking, P8/liveUI approvedexclusions. Originalspec/README/contractstatus/preflight/plan and acceptance/review docs synchronized; links andchecklists verified.
Owned PostgreSQL codex-workflow-p3-db removed only after ID/label/15449binding/no-mount guards; absenceverified, resource-cleanup.json durable. No othercontainer/realDB/worktree touched. All7Ruling entries retained for finalreport. Evidencearchivedbefore ownscratchcleanup; currentbranchworkflow-reimp retained, no push/merge/deploy. Documentation-only localcommit follows.

# Final verification handoff preflight — not acceptance

Controller fills exact final HEAD, clean/dirty state, evidence manifest and whole-change review verdict after Task 8 and required fixes. Do not use task-level success to declare this stage accepted.

Read `rdp-verification/SKILL.md` and rdp-imp `references/acceptance.md`. Binding authority is CONTRACT-v2 v2.6.1 §4.12/§4.16, spec-p6-01b-sse, approved 2026-09-29 implementation plan, applicable AGENTS.md and ledger rulings. Original implementation base is e024e6eb56594335308b653176f7f3037b2bf02a. P6-02/03, P8 precise dispatch counts, production LLM/platform visibility are excluded.

Map TC-P6-01B-01..06 and every spec DoD to implementation/test/evidence/status. Use PASS/FAIL/BLOCKED/NOT_RUN/N/A; all mandatory PASS or justified N/A and no Important/Critical unresolved are required. Required guarded workflow+agents PostgreSQL integration cannot be skipped. Use final snapshot output only when code/dependencies/environment/range remain applicable, identify exact invocation, and do not mechanically rerun full suites for each dimension.

Seven dimensions:

1. Python compileall + lint/pyright; frontend type/build.
2. All unit tests, strict markers, final offline/fake-LLM isolation.
3. Full TC and review-focus behavior mapping; mandatory integration and frontend behavior evidence.
4. Frozen signature/defaulted-tail checks, statuses/errors, route/response and old-frame compatibility. Inspect actual signatures and report divergences without modifying the contract.
5. Python and frontend added executable-line coverage ≥80% relative to original SSE base, with reproducible numerator/denominator and ignored nonexecutable/comment/type-only lines explained. Do not count earlier P6-01A changes.
6. Engine dependency direction with composition-root exception only, safe app import preflight, deepagents/JSON/editor/history regressions. Search no-match exit1 differs from command/path failure exit2. Historical acceptance cannot substitute final applicable results.
7. Import/no external initialization and measured replay/performance smoke. No deployed SLO or real Valkey benchmark is claimed by memory/adapter-stand-in results. Preserve full-prefix completion proof.

Use backend-offline-env.md in full, tokenizer-cache readiness and final outward-network guard. Check app import side effects before smoke. Never print private DB config/DSNs; isolated PostgreSQL endpoint/live-identity guard is required. Keep true command exits, missing raw historical failures and development incidents explicit. Baseline tooling warnings must be attributed, no pristine-output claim.

Product code review is already the controller's separate gate; this verification checks evidence/completeness and does not start another broad code review. Read-only product checkout, no subagents. Write report under docs/changelog/workflow-reimp/evidence/p6-01b/ only; controller owns remediation and status/document closure after formal PASS.

Document closure is a final controller-owned gate. If all seven technical dimensions PASS but current navigation/spec still says pending, keep the document-close item NOT_RUN and overall spec acceptance pending, return the concrete technical findings to controller. Controller then synchronizes approved status/navigation using those results; the SAME verifier can perform one final bounded document/link check and complete the report without rerunning unchanged technical tests. No conditional-pass milestone or pre-emptive complete claim. Distinguish technical gate success from final acceptance until the last required item is checked.

Task8 exact-command clarification is task-8-provenance-clarification.md. Controller filled final app+tests compile at4d10f57, evidence/controller/compile-app-tests.md; final-fix changes require an applicable new compile, not mechanical suite repetition. Broadintegration actualargvsupplied with390pass/1watchdog, corrected9finalfocused. Exacttimesotherthanfrontendstartnotretained; date2026-09-30 known.

Whole code review completed in whole-review.md at4d10f57 and found two Important/two Minor defects. ONE consolidated finalfix active; do not start formal acceptance before scoped fix re-review resolves Important findings. Final-fix report/evidence/commit will augment source/evidence mapping and supersede changed-file old coverage only. Inspect full parameter annotations/kinds/defaults, not merely names/field-tail tests; actual initial task frame compatibility and disabled-feature invoke-only model are essential final regressions.

Verification may run missing bounded importtime/no-lifespan smoke and duration checks if existing final evidence is insufficient. Reuse final full-unit coverage run where it includes necessary diagnostics. Explain any >5s test as an investigation finding rather than infer actual network solely from time; final complete guard scope and probe proof matter. Strict-marker validation may inspect registered markers/config and existing command semantics before deciding a further collection-only check is necessary. Preserve all real failures as failed attempts.

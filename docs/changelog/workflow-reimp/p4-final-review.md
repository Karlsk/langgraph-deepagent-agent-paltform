# P4 whole-change independent code review

Date: 2026-09-26. Reviewer: independent `p4_final_review` (gpt-6-astra); no delegated reviewers.

Reviewed base `3f22711` through `744e22293d18733765df887a7d5acb9e51e790ee`. The base has the same production source as approved-spec commit `518c22b`. Authority: frozen CONTRACT-v2 v2.5.0, the complete approved P4 spec, then the approved implementation plan.

## Scope and method

Read the handoff, reviewer template, complete frozen contract and P4 spec, relevant approved-plan instructions, and all 10,428 lines of `p4-final-code-review.diff` in manageable sections. That companion includes all 51 changed source, test, migration, configuration, fixture, and ordinary documentation paths across the complete range; only evidence archives are excluded. Inspected relevant current-source call chains and selected archived reports/decisions. The unfiltered compressed full diff remains archived in three ordered parts listed in the [byte-integrity manifest](evidence/p4-implementation/final-review/review-package-manifest.json), which records reconstruction and decompressed SHA-256 values; [source companion](evidence/p4-implementation/final-review/p4-final-code-review.diff.gz) and [scoped fix diff](evidence/p4-implementation/final-review/review-9c645d2..cf6032d.diff.gz) remain direct files; bulk historical logs were not independently rerun or exhaustively reread.

The review was read-only except for this report. No broad suites were rerun. One focused, in-memory Python probe resolved two named configuration-boundary doubts using the public model, real registry, real compiled graph, and existing pure fixture builders; no database, network, or production mirror writes were used. Its relevant results are recorded below. HEAD was verified as the reviewed SHA with a clean working tree before creating this report.

## Strengths

- Save validation and persistence use the same selected-version facts under the established per-ID lock followed by the shared dependency transaction lock. Definition rows, immutable snapshot, and direct reference projection commit together; cache and mirror publication follow success. The PostgreSQL regression sources exercise actual overlapping transactions, snapshot corruption, and rollback, rather than treating mocked lock calls as proof.
- Deletion follows reachable pinned historical definitions from current roots instead of trusting a possibly empty projection table. Stable first-hop impacts, path-sensitive cycle/depth checks, and snapshot identity/hash validation preserve the distinction between reachable dependencies and unreachable history.
- Runtime owns an isolated root/child definition selection and versioned compile options. Historical compilation normalizes selected child output contracts in a copy while keeping the raw snapshot for audit. Cache validity accounts for those contracts and options. The host finishes its owned root/closure reads before business execution, including the bounded-pool audit case.
- Deadline checks cover resolution/compilation, node execution and publication, loop dispatch/aggregation, and the full nested return envelope. Existing native graph execution is tested with events for actual completion before run finalization; ancestor deadlines and independent sibling/root scopes are treated separately. Mapping-only payloads and distinct child state preserve loop and run isolation.
- The tests cover real compiler and PostgreSQL behavior across the major boundaries, including four loop combinations, cold historical pins, same-child multiple versions, audit fault injection, and optional empty output. Public signature/default checks are explicit. Historical test totals are labeled by their source snapshots rather than represented as final acceptance results.

## Issues

### Critical — none found

### Important — none found

### Minor — M1: enforce legal IDs in the shared public subworkflow config model

- **Location:** `app/workflow/rules.py:51–57`, particularly the validator returning any nonblank stripped string at line 57. The separate save-only whitelist is at `app/workflow/validation.py:299`.
- **Requirement:** P4 spec §3.1 and CONTRACT §4.8 require `workflow_id` to be a legal nonempty workflow identifier. The public configuration model is the shared validation boundary used by direct node construction as well as saving.
- **Minimal trigger:** `SubWorkflowNodeConfig(workflow_id="../child", version=1, inputs_mapping={})` currently succeeds. Registering the existing `leaf("../child")` fixture and `caller(child_id="../child")` fixture into an otherwise empty offline registry also executes the parent successfully, returning `{"value": "v1"}`. The same definition passed to `validate_definition` with complete child facts produces `SUBWORKFLOW_CONFIG_INVALID`.
- **Consequence:** Direct construction and offline execution admit an identifier the save path rejects, so the public config model does not enforce the stated identifier contract. Internal spaces and identifiers longer than the existing 64-character whitelist have the same model-level gap. This is bounded conformance inconsistency: the demonstrated path is in-memory, and the API/store whitelist still protects persisted paths; no filesystem traversal bypass was found.
- **Direction:** Apply the existing legal-ID whitelist in the shared pure model, retaining the established whitespace normalization and public field/signature shape. Let save validation consume that same rule rather than maintaining a divergent extra check. Add focused public-model and offline/node-construction regression cases for invalid IDs, alongside valid normalized IDs and unchanged save diagnostics.
- **Probe result:** `invalid_id_direct_model='../child'`, `invalid_id_save_codes=['SUBWORKFLOW_CONFIG_INVALID']`, `invalid_id_offline_status='success'`, `invalid_id_offline_output={'value': 'v1'}`. The probe exited successfully because it observed current behavior; it is reproduction evidence, not a passing conformance assertion.

## Spec coverage assessment

| Task card | Reviewed implementation and evidence | Assessment |
|---|---|---|
| TC-P4-01 | Pure rules, historical selected-path validation, runtime stack guards, host depth setting and save/runtime injection | No additional finding; repeated IDs are checked along actual version paths, with the root included in depth. |
| TC-P4-02 | Shared config, mapping literal/reference checks, output synchronization before parent/historical validation, pure fact copies, API zero-write cases | No additional finding; the selected child contract is authoritative. M1 is the shared config boundary exception. |
| TC-P4-03 | Subworkflow payload construction, registry child execution, central node output gate, actual compiler loop modes, deadline helpers and run/node audit | No additional finding; P4 caller output failure and truthful completion are covered without introducing hard cancellation. |
| TC-P4-04 | Store immutable snapshot loader, host closure capture, selected registry facts/options/cache, CLI two-phase collection and explicit pins | No additional finding; no latest/current fallback replaces missing selected history. |
| TC-P4-05 | Shared model required mapping/strict integers/extra rejection and API diagnostics | M1 remains: legal-ID checking is not in the direct public model. Other specified config constraints are implemented. |
| TC-P4-06 | Reference schema/migration, rebuild, authoritative deletion traversal, transactional save/delete coordination and actual PostgreSQL races | No additional finding; failed dependency writes do not publish partial definitions or mirrors. |

These are code-review conclusions. They do not certify the not-yet-run final Task 7 suite, final changed-line coverage, or performance measurements.

## Controller rulings and carried items

All six ledger rulings were considered against final code and test sources, rather than accepted solely from prior reports:

1. **Startup reference projection rebuild:** accepted within scope. Existing current parents are processed under the established lock order; historical snapshots/pins remain intact. Idempotence, isolation of malformed parents, and write coordination are covered. Startup database cost still belongs in final performance assessment.
2. **Legacy P3 chat fixture seeding:** accepted as explicitly labeled historical compatibility evidence. The helper seeds coherent structured rows/body/hash/snapshot; it does not weaken the new save gate or prove new-save support for legacy chat inputs.
3. **Isolated historical compile view:** accepted. Selected child FieldDefs are normalized for execution without rewriting the selected audit snapshot; versioned options and contract-sensitive cache matching address the associated consistency risk.
4. **Minimal loop audit deadline extension:** accepted. Checks in the existing audited step occur before success finalization, which an outer compiler wrapper alone could not guarantee. Cursor/budget/public signatures remain unchanged.
5. **Owned-read closure and bounded-pool audit starvation:** closed in final source. The root and pinned closure are materialized inside the existing ownership scope, which exits before registry execution. The actual `pool_size=1, max_overflow=0` regression checks both root and child audit persistence; caller-owned pending/flushed writes and explicit/external transactions retain separate protection. This is not an open resource-contention finding.
6. **Optional empty runtime output:** accepted. A valid nonempty declared contract with an optional field permits `{}` at runtime; tests check replacement and audit behavior. This does not imply that a task with an empty declared output contract may be saved.

Task 2's missing snapshot, body identity mismatch, and unpinned historical node test gaps were filled in Task 3. The historical output-normalization fix, per-version default-route fix, full-envelope deadline fix, and Task 6 fault/default-factory/empty-output additions are present in the reviewed range. No earlier per-task finding is silently carried forward as closed solely on a report's assertion.

## Declined to judge

The following considered behaviors are explicitly set aside for controller disposition:

1. **A new blanket save rejection for nonempty `Node.inputs` on subworkflow nodes:** generic DSL inputs remain open and the frozen subworkflow payload comes from `inputs_mapping`. The focused probe with `inputs={"unused": "literal"}` saved-valid and executed successfully; source inspection confirms only the config mapping becomes the child payload. No save/runtime failure or isolation breach was demonstrated. The unused standalone `validate_config` restriction does not justify widening this P4 change into a generic node-validation redesign.
2. **Whole-workflow runtime output-validation redesign and retroactively failing a completed child run when the parent caller's central gate fails:** the approved P4 implementation enforces the selected declared output contract at the central caller node gate. Workflow-level output-validation/publish/task endpoint work belongs to P5. Likewise, a child completed on time remains successful when parent envelope copying subsequently exceeds the call deadline; truthful audit explicitly requires this distinction.
3. **Redesigning the standalone `save_version_snapshot` port to replace all current node/edge rows when passed a different body:** its frozen existing snapshot/version port semantics are distinct from `save_definition`'s full-definition transaction. P4 adds validation/reference coordination around those existing semantics; changing the port's wider meaning is outside this approved scope. This review does check full atomicity for the authorized definition-save path.
4. **Top-level `features.timeout`, force-stopping synchronous work, P6 stream/cancellation behavior, and P8 dispatch business counters:** expressly excluded. The reviewed requirement is cooperative child-call deadlines with actual completion, not these additional mechanisms.
5. **A blanket claim that all broad-suite ResourceWarnings are harmless or fixed:** only the documented two baseline SQLite fixture reproductions/disposal experiments support that attribution. No new concrete P4 leak was identified in this review, and the bounded-pool bug is separately closed; the remaining warning population was not independently diagnosed and must remain honestly disclosed.
6. **Final seven-dimension acceptance, aggregate/changed-line coverage ≥80%, performance measurements, and final documentation checkboxes:** these are Task 7 work after this review and any scoped fix. Historical per-task counts do not substitute for final-source verification. Their pending status is not a code defect or an already-completed deliverable.
7. **Re-reviewing unchanged P1–P3 behavior or introducing broader dependency/storage architecture changes:** the approved review base is `3f22711`, production-equivalent to `518c22b`. Changed integration and compatibility paths were reviewed; unrelated prior implementation and broader redesign were not reopened.

## Recommendations and assessment

Fix M1 in one bounded change, then perform only its scoped follow-up review before handing the final source SHA to Task 7. Preserve the existing broad review and append/link the fix disposition; a second whole-range review is unnecessary. Final verification should exercise the actual source snapshot and retain the stated warning and performance limitations.

**Spec verdict:** substantially conforming, with one explicit Minor config-model conformance gap (M1) to close before final acceptance.

**Quality verdict:** sound within the approved P4 scope; no Critical or Important finding. Transaction ownership, selected-version isolation, and true deadline/audit completion have concrete implementation and regression coverage. Final verification remains separate.

**Ready to merge? With fixes and Task 7 acceptance.** Close M1 and complete the already-planned final acceptance on the resulting source. This report does not authorize merge or claim P4 delivery complete.

## M1 修复闭环（控制器记录）

`cf6032d` 将既有合法 ID 校验统一到共享配置模型，保留公开字段及空白归一化；6 项真实 RED 后，140 定向单元、2847 全单元、4 保存实库和静态门禁通过。已通过 [限定复核](evidence/p4-implementation/final-review/final-fix-review.md)，无新增问题；[修复报告](evidence/p4-implementation/final-review/final-fix-report.md) 保留实际时序与日志限制。原完整审查结论保留，上述 M1 已关闭。正式验收仍以 Task 7 最终证据为准。

## Controller acceptance-stage finding (2026-09-26)

After this source review, formal acceptance exposed an unchanged P3-era `ports.py` TYPE_CHECKING import that contradicts CONTRACT §3/§4.12 literally. This report remains the historical code-review result; it does not authorize that exception or certify overall acceptance. See [current acceptance status](p4-acceptance.md).

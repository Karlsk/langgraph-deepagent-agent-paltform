# Task 6 review — `437e2e6..1cc0c97`

## Spec Compliance

- ❌ **Issues found.** The new PostgreSQL cases verify cold pinned replay and the selected child audit snapshot with non-null root/session/trace linkage (`tests/integration/workflow/test_p4_contract_acceptance.py:24-65`), all four real loop schedules with explicit mapping and independent child inputs (`:70-110`), missing-output failure propagation (`:113-135`), and two child versions in one parent run (`:171-197`). The loop result assertions and the shorter parallel-parent versus serial-child budget make cursor and budget separation meaningful; `tests/unit/workflow/test_registry_nesting.py:233-334` also checks the exact separate limits. The frozen function signatures, `WorkflowRunner` arity, Pydantic field inventories, and most dataclass defaults are checked (`tests/unit/workflow/test_p4_signature_contract.py:18-279`). However, Task 6's explicit **empty outputs** acceptance requirement is absent: `test_p4_contract_acceptance.py:113-135` covers an erroneous missing required field, not a child whose declared outputs are empty and whose successful `{}` result must replace any prior value. The earlier `tests/unit/workflow/test_version_pinning.py:204-220` also expects failure with a declared workflow output, so it does not close this case.
- ⚠️ **Earlier requirements, explicitly accounted for rather than inferred from this diff:** selected-version rules, mapping/reference visibility, output synchronization, depth/kind validation and old-field rejection live in `tests/unit/workflow/test_rules.py:70-115`, `test_subworkflow_validation.py:35-284`, and `nodes/test_subworkflow_node.py:144-191`; active-run version pinning and central output rejection live in `test_version_pinning.py:109-220`; save/rollback/delete/concurrency behavior lives in `tests/integration/workflow/test_p4_save_contract.py:95-413` and `test_workflow_reference.py:14-67`. Those unchanged implementations are outside this Task 6 diff and remain for the whole-P4 review.

## Strengths

- The bounded single-connection case uses the real host bridge and `DbRunRecorder`; it confirms the separately reviewed `0ad32cf` connection fix allows both business output and persisted audit rows (`tests/integration/workflow/test_p4_contract_acceptance.py:24-67`). It checks the pinned node by key and compares the child audit body with the selected v1 snapshot, rather than relying only on a version number.
- The four loop parameters use the actual Fix-01 YAML and PostgreSQL path, and assert exact per-iteration nested outputs, mapped child input keys, run count, root linkage, and caller `sub_run_id` (`tests/integration/workflow/test_p4_contract_acceptance.py:70-110`).
- The signature test compares complete `inspect.signature` strings, so names, order, positional/keyword kinds, annotations and defaults cannot drift silently (`tests/unit/workflow/test_p4_signature_contract.py:85-115`). The saved JSON inventory is present at `task6-signatures.json`.

## Issues

### Critical (Must Fix)

None.

### Important (Should Fix)

1. **Missing Task 6 empty-output acceptance:** `tests/integration/workflow/test_p4_contract_acceptance.py:113-135`. Add a successful pinned child with an empty declared output contract and `{}` result, then assert the parent output and persisted child/caller audit contain the empty result with no stale field. This is an explicit Task 6 brief item; the current missing-required-output failure exercises the opposite behavior.
2. **Best-effort fault test can pass without the fault being exercised:** `tests/integration/workflow/test_p4_contract_acceptance.py:148-168`. The monkeypatch raises only if `start_node` is called for `emit`, but the test never asserts that branch ran or that the child node row is absent. If child node recording were skipped, the business and run-row assertions would still pass. Record an invocation flag/count and assert it, plus assert the expected missing child node row while keeping the successful business/run result.
3. **Dataclass default-factory inventory is incomplete:** `tests/unit/workflow/test_p4_signature_contract.py:66-73,264-279`. `RunContext.input_data` is frozen as `field(default_factory=dict)` in CONTRACT §4.12, but the evidence records only `default=None`; changing its factory would leave this exact-default test green. Include `default_factory` in dataclass evidence and assert `dict` for `input_data` (and no factory for the other frozen fields).

### Minor (Nice to Have)

None.

## Assessment

**Task quality:** Needs fixes.

**Reasoning:** The integration coverage is concrete and the reported final-source gates are green, but the three findings leave two explicit acceptance claims and one frozen default incompletely protected. Focused tests and static checks logged for this source show 8 PostgreSQL acceptance cases, 3 signature cases, 2,838 unit cases, 316 workflow integration cases, lint pass, and typecheck pass; I did not rerun them. The full-unit log is clean in its final summary and has no warning section.

**Task 7 obligations, distinct from Task 6 misses:** Perform the one whole-P4 review of the full implementation range, then formal P4 verification and final evidence/spec/ledger closure. The separately approved `0ad32cf` production fix is already archived; it is not an open Task 6 implementation change.

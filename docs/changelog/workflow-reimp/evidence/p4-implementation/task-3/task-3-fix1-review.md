# Task 3 fix round 1 limited review — da66132..4e71349

## Conclusions

- **Spec compliance (Task 3 I1 scope): PASS.** Historical contract and reference checks now use outputs copied from each explicitly selected descendant snapshot. The selected-output view is isolated, while the original facts and historical pins remain untouched. The first-hop diagnostic location remains `nodes/0/config` in the regression.
- **Code quality (changed lines): PASS.** The 11-line production addition is confined to historical validation, precedes `check_structure`, `check_contracts`, and `check_refs`, and preserves the existing missing/invalid pin traversal. No new breakage was found in the four-file fix diff. This is a limited review, not a renewed assessment of all Task 3 code or final P4 runtime behavior.

## Prior findings

- **I1 — ADDRESSED.** `check_nesting.visit` makes a deep copy of each historical parent and replaces each resolvable subworkflow node's full output FieldDefs from its explicitly pinned child before checking contracts and refs (`app/workflow/validation.py:375`). It does not infer a historical pin: `_selected_child` requires `config.version`, and the existing traversal still emits `SUBWORKFLOW_CONFIG_INVALID` for missing/invalid historical pins and `SUBWORKFLOW_NOT_FOUND` for missing selected facts. The checker issues continue to be projected to the current parent's first-hop locator. The new pure test proves the stale `list` declaration with selected `str` output produces `REF_TYPE_INCOMPATIBLE`, while a genuinely selected `list` passes; it checks definition and context immutability. The API test proves the former 200 response is now 422 with no pin success warning and unchanged current rows, nodes, edges, snapshots, references, and mirror bytes.
- **M1 — OUT OF FIX SCOPE, unchanged.** The earlier broad coverage run's SQLite `ResourceWarning` observations are not touched by this diff. The fix's non-coverage full-unit run reports 2788 passed without a warning summary; that does not establish that the earlier coverage-run warnings are resolved.

## Verification reviewed

The supplied valid-fixture RED logs show the old validator returned no issue and the API returned 200. The GREEN logs show 42 focused unit, 16 real-PostgreSQL save, 8 reference/migration, and 2788 full unit tests passed; lint, typecheck, format, and diff checks passed. The fix's changed production executable lines report 8/8 coverage. I inspected the supplied diff and these scoped evidence summaries; I did not rerun the broad gates, access the database, or read the raw credential-bearing save log.

No new finding is opened. Task 4's runtime pin binding and the previously identified Fix01 expectation remain outside this Task 3 fix gate.

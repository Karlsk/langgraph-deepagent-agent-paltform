### Spec Compliance

- ✅ Spec compliant. `app/workflow/graph_builder.py:696-718` validates the exact `{query, history}` shape, retains the original nonblank query, checks closed user/assistant message records, and creates a detached history. `app/workflow/graph_builder.py:744-763` exposes only `input.query`, `sys.history`, and escaped `sys.history_text`. `app/workflow/catalog.py:155-159` and `app/workflow/validation.py:1124-1129` reserve `input.query` for chat while leaving task inputs declaration-driven. The approved two interim tests were updated in `tests/unit/workflow/test_graph_builder.py:581-604`.
- ⚠️ Cannot verify from this task diff: host-side history selection (memory off/full/window, exclusion of current/system/tool messages, and pinned snapshot) belongs to Task 8. V-12's absence of implicit prompt injection is also outside these changed hunks; the controller should cover it in the later host review.

### Strengths

- `app/workflow/graph_builder.py:716-723` renders each message as one role line with JSON-escaped content, including embedded newlines, without accepting caller-supplied history text.
- `tests/unit/workflow/test_chat_state.py:26-52` checks query preservation, forged role-line escaping, caller mutation isolation, and detached `VarPool` reads. `tests/unit/workflow/test_chat_state.py:55-74` exercises acceptance and rejection through the direct registry path.
- `tests/unit/workflow/test_chat_catalog.py:24-37` checks both chat visibility and task non-leakage. The implementer's reported targeted run (90 passed), full unit run (2899 passed), lint, and typecheck are green; the initial missing offline-cache settings were corrected before the final gate results.

### Issues

#### Critical (Must Fix)

- None.

#### Important (Should Fix)

- None.

#### Minor (Nice to Have)

- `tests/unit/workflow/test_chat_catalog.py:40-44`: The test accepts either error code for both an invalid `input.query` subfield and an unknown `input.history` key. Assert the expected code for each ref separately so a regression in depth-versus-membership classification cannot pass.
- `tests/unit/workflow/test_chat_state.py:55-61`: The registry acceptance test checks only `status`, not the value resolved from `input.query`; the probe node does resolve its input, so an assertion on its observed output/log would make this an end-to-end data-flow check.

### Assessment

**Task quality:** Approved

**Reasoning:** The implementation is small, kind-gated, and consistent with the closed V-12 payload and reference rules. The remaining observations concern test precision and do not undermine the implemented behavior.

### Scoped follow-up review (8514c5a..9088cae)

**Spec Compliance:** ✅ Compliant for the two requested follow-ups. `tests/unit/workflow/test_chat_catalog.py:39-46` now asserts `REF_DEPTH_EXCEEDED` for `input.query.extra` and `REF_NOT_FOUND` for `input.history`. `tests/unit/workflow/test_chat_state.py:54-62` now projects the probe value and asserts that the original padded query reaches `RunResult.output`.

**Task quality:** Approved. Both prior Minor findings are resolved. This diff changes only the two test files, with no implementation changes. The updated report records 21 targeted tests passed, plus clean lint and typecheck; these suites were not rerun for this scoped review.

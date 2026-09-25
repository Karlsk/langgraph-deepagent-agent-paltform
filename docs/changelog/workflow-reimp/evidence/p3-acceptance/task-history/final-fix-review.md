# Final P3 fix wave: scoped re-review

**I1 — Legitimate LLM configuration corrupted in persisted snapshots:** NOT ADDRESSED. `app/services/workflow/db_run_recorder.py:194-200` exempts `max_tokens` only when its raw value has exact `int` type. A valid quoted DSL value `max_tokens: "123"` remains a string in `WorkflowDefinition.nodes[].config` (`app/workflow/dsl.py:171`); `LLMConfig` accepts it as integer 123, and the registry serializes the raw definition (`app/workflow/registry.py:517`). The new exact-type condition misses it, so the generic secret-key branch persists `***REDACTED***`, which fails `LLMConfig` validation. The new regression at `tests/integration/workflow/test_run_recorder.py:273-338` covers only integer 123. The fix does preserve env-reference fields and generic masking of unrelated credential literals in that test, but the original valid-config corruption still exists for coercible input.

**M1 — Descriptive lifecycle and model-call contracts drift:** ADDRESSED. `app/models/workflow_run.py:3,25,40-41,87` describes running/success/failed, all approved modes and triggers; `app/workflow/ports.py:29-30` describes `invoke(messages, config=...)` and the response; `docs/changelog/workflow-reimp/CONTRACT-v2.md:1061-1062` aligns mode and trigger comments. The diff changes no signature, schema, or runtime code for M1.

**M2 — Invalid Python source can retain a literal in direct recorder calls:** NOT ADDRESSED, deliberately deferred and nonblocking under `final-fix-brief.md` and the prior `final-review.md`. `app/services/workflow/db_run_recorder.py:47-50` still returns invalid source unchanged after AST parse failure. Normal engine validation rejects that source before recorder start; the fix does not claim otherwise or add a regex fallback.

## New breakage in the fix diff

None found beyond the unresolved I1 boundary above. The structural exemption does not globally bypass generic credential masking.

## Out-of-scope observations

None.

## Checks and verdict

Reviewed authoritative `review-83c2c56..23c1234.diff` and the source at `23c1234`; no suite rerun. Checked recorded command exit metadata against logs: final recorder integration **7 passed** (exit 0), focused recorder unit **11 passed** (exit 0), full unit **2715 passed, 319 deselected** (exit 0), lint passed (exit 0), and typecheck **0 errors, 0 warnings** (exit 0). Recorded RED runs demonstrate the original `max_tokens` parsing failure for both LLM and ReAct before the fix. A focused local, no-DB probe constructed a valid `WorkflowDefinition` with `max_tokens: "123"`; `LLMConfig.model_validate` produced 123, while `_sanitize_snapshot` produced `***REDACTED***` and subsequent model validation raised `ValidationError`. This specific doubt was not answered by the retained tests.

**Fix round:** Findings remain open — I1 persists for coercible `max_tokens` values; M2 remains an explicitly accepted, nonblocking limitation. M1 is addressed. This fix round is not ready for formal P3 acceptance until I1 is closed.

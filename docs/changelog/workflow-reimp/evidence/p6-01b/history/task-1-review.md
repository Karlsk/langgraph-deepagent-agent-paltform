# Task 1 independent review

Reviewed base `e024e6eb56594335308b653176f7f3037b2bf02a` → head `e3cdf45fba7a449154806004325729d425ba7ae3` against the Task 1 brief, implementer report, CONTRACT-v2 §4.12, and spec-p6-01b-sse.md §2.1–2.2. Read the supplied full diff package once; inspected specific source sections to resolve sanitization and loop-lifecycle risks. No checkout, index, or HEAD changes; this report is the only authored artifact.

## Spec compliance: ❌

- **Missing:** Safe audit-equivalent sanitization of process outputs/errors at the truncation boundary, required by §2.2 and the Task 1 constraints.
- **Extra:** No out-of-scope implementation identified.
- **Misunderstood:** The new event sanitizer applies truncation before credential masking. Existing audit sanitization masks credential text before truncation. These are not equivalent operations.

Frozen appended field names/order/defaults match §4.12. Existing public registry, EventSink, NodeDeps, RunRecorder, and RunContext signatures remain unchanged. The implementation preserves audit-before-event call order, scoped sink reset, static fallback, root/parent lineage, ordinary-node and logical-loop activation identities, and JSON metadata persistence. No engine-to-host/core dependency was introduced.

## Task quality: Changes Required

### Important — P1: Mask credentials before truncating strings

**Location:** `app/workflow/_events.py:54` (and string handling at lines 59–60).

`redact(value, max_len=10_000)` truncates strings recursively before `_SECRET_TEXT_RE` sees them. A long quoted secret containing spaces loses its closing quote at the truncation boundary. The regex then falls back to its unquoted `\S+` branch, masks only the first word, and emits the remaining credential text to the event sink. Both node outputs and node/run errors use this helper. Existing `app/services/workflow/db_run_recorder.py:141` first calls `_mask_text(value)` and then truncates, so the audit row is protected while the live event can leak the same value.

A targeted offline probe against the actual helper (no suite rerun, no network/LLM) reproduced this:

```python
value = {"note": 'password: "prefix ' + 'private-canary ' * 1000 + '"'}
result = _sanitize_event_data(value)
assert "private-canary" in result["note"]  # currently true: leak
```

Observed prefix: `password: *** private-canary private-canary ...`.

**Fix direction:** Normalize containers and arbitrary values as the existing audit sanitizer does; mask the complete string before applying the 10,000-character truncation. Prefer one pure engine-safe shared sanitization implementation for audit/event equivalence, without importing host services into the engine. Add a regression case for a quoted secret whose closing quote lies beyond the truncation boundary, including whitespace in the secret; verify ordinary long nonsecret text remains truncated and event/audit outputs agree.

### Critical

None identified.

### Minor

None requiring separate action.

## Evidence and limits

- Accepted the supplied report's evidence: 12 focused tests, 49 related lifecycle tests, 3,058 unit tests passing / 405 deselected, lint passing, and typecheck reporting zero errors/warnings. Did not rerun those suites as instructed.
- The targeted sanitizer probe above succeeded in reproducing the finding using `.venv/bin/python` and the actual event helper.
- Existing new tests exercise event/recorder ordering, Send loop identities, fan-out, subrun/overlapping-root isolation, sink and recorder exceptions, static fallback/reset, failed node/run statuses, and execution-ID persistence.
- **Cannot independently verify from provided evidence:** raw historical RED/full-suite execution logs and new-code coverage percentage; the implementer report supplies summaries, not those artifacts. This is an evidence limitation, not an additional code finding.
- Later task SSE transport, Answer streaming, frontend, and full cross-path acceptance are outside Task 1 and are not approved by this review.

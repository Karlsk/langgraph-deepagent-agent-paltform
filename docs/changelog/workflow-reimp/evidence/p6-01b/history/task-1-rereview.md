# Task 1 fix round 1 — scoped re-review

Reviewed fix base `e3cdf45fba7a449154806004325729d425ba7ae3` → head `bd21c13b957dca76477836ba5bd7a725b0612472` against the Task 1 brief, original review, appended fix report, and the supplied fix diff package. The package was read once. This is a read-only code review; no test suite was rerun and no checkout, index, or HEAD changes were made. This report is the only authored artifact.

## Original finding

**Important/P1 — ADDRESSED.** `_sanitize_event_data_inner` now applies `_SECRET_TEXT_RE` to the complete string and only then calls `redact(..., max_len=10_000)` (`app/workflow/_events.py:63-64`). Thus the closing quote of a long quoted secret remains available to the regex when masking occurs. Its container, key, and arbitrary-value normalization (`app/workflow/_events.py:56-67`) also follows the host audit sanitizer's order (`app/services/workflow/db_run_recorder.py:131-145`), without an engine-to-host import.

The new regression sends a `password: "..."` value containing spaces with its closing quote past the 10,000-character boundary through a real workflow and in-memory recorder (`tests/unit/workflow/test_sse_run_events.py:231-251`). It asserts event/audit output equality, absence of `private-canary`, and the fully masked result (`:252-257`). The same case asserts that ordinary nonsecret text retains the 10,000-character truncation marker (`:258`). This directly covers the reported event/audit divergence and ordinary long-text behavior.

## New breakage in the fix diff

No Critical or Important breakage identified. The diff changes only the event sanitizer and the covering test. The event and audit free-text masking regexes use the same secret names and value alternatives (`app/workflow/_events.py:19-24`; `app/services/workflow/db_run_recorder.py:28-37`). The report's focused, full-unit, lint, and typecheck results were accepted as supplied evidence, not independently rerun.

## Out-of-scope observations and limits

The masking implementations remain duplicated across the engine and host. The original review suggested a shared pure implementation as a preference, not as a required fix; the two implementations match for the reported case. This review does not certify all possible free-text credential formats or later SSE transport behavior.

**Overall fix-round verdict: ACCEPTED.** The original Important/P1 finding is addressed, and the scoped fix diff introduces no identified Critical/Important issue.

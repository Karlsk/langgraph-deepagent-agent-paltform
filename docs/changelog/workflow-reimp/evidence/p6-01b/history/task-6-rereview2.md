- **I4 — Expired replay hides authoritative final history behind a stale provisional snapshot — ADDRESSED.** `agent-web/src/composables/useChatStream.ts:192–195,250–292,541–543,585–596` deep-copies the authorized projection, so live array and nested-row mutations cannot contaminate the failed-refresh fallback; an unconfirmed partial is removed when that fallback is restored. A received `answer_final` is captured before refresh and reconciled into the current round after fallback, replacing a stale current-turn reply or adding one when history lags. The round marker avoids suppressing a new final whose text matches an earlier turn. The six added behavioral cases at `agent-web/tests/composables/workflow-chat-stream.spec.ts:273–382` cover the reported failures and these reconciliation cases. I1–I3 were already accepted in the preceding re-review and were outside this fix round.

### New Breakage in the Fix Diff

- None.

### Out-of-Scope Observations

- None.

### Checks and Evidence

- Read the supplied `review-6941d39..c620a7c.diff` once and inspected only its changed code/tests plus directly relevant reducer context and frozen `CONTRACT-v2.md` §4.16 / `spec-p6-01b-sse.md` §2.2/§2.5. No git commands, suite reruns, product edits, network calls, or delegated reviews.
- Confirmed submitted final log footers: focused 59 tests / 4 files; full frontend 882 tests / 88 files; frontend type-check and build exit 0; backend unit 3151 passed / 409 deselected; Ruff clean; Pyright 0 diagnostics. These are inspected evidence, not reviewer reruns. No unanswered code doubt required a focused test.

### Verdict

**Fix round: All findings addressed, no new Critical/Important breakage.** I4 is closed; I1–I3 remain accepted from the preceding re-review.

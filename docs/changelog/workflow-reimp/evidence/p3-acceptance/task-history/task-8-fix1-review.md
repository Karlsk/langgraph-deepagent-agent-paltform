# Task 8 fix round 1 re-review — 979a447 → 83c2c56

## Finding verdict

- **[P1] Preserve protected trees when ancestry links cross roots. — ADDRESSED.** `app/services/workflow/run_retention.py:33-47` rejects the *entire* completed candidate if any member's existing `parent_run_id` or `root_run_id` target lies outside that candidate's recursive closure. Thus A cannot delete C while C points to B; the reciprocal candidate B is also rejected, including when both roots otherwise qualify. The documented manual predicate matches at `docs/changelog/workflow-reimp/p3-debug-retention.md:93-110`. The outer and inner `NOT EXISTS` clauses correlate on `completed.root_id`, so another candidate's members cannot satisfy the ownership check. The inner join to `ancestor` ignores missing IDs; an `IN` match still works when the other ancestry field is NULL. Recursive `UNION` remains finite for internal cycles.

## New breakage in the fix diff

- **None found.** `tests/integration/workflow/test_p3_retention.py:260-312` covers 32 combinations of protected root state, cross-link direction, depth and helper/manual operation, asserting full retained run and node sets; two more cases cover missing ancestor IDs and an internal cycle. The report's focused PostgreSQL output confirms 43 passed, and the 13 focused unit tests, 2,715 full unit tests, lint and typecheck also passed. No suite was rerun because the diff and retained results answer the scoped questions.

## Out-of-scope observations

- **None.** Whole-P3 acceptance remains controller-owned under the task brief.

## Verdict

- **Fix round: All findings addressed, no new Critical/Important breakage.**

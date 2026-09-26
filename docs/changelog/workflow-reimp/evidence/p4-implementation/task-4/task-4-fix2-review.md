# Task 4 fix round 2 scoped re-review

**Bounded-pool audit starvation after pinned-snapshot reads** — **ADDRESSED**. `app/services/agents/workflow_bridge.py:105-112` now holds the existing same-root `_workflow_lock` across both current-root refresh and `_load_pinned_versions`, then exits the scope before tracing, recorder callbacks, and registry business execution. The nested refresh reuses that lock; its outer cleanup rolls back only the owned read transaction and returns the pooled connection. The Task 6 bounded-pool test confirms the historical pinned output and persisted, linked root/child audit rows with one available connection.

**Caller write and transaction preservation** — **ADDRESSED**. The fix reuses `_workflow_lock`'s existing pending/flushed/Core write, explicit Session transaction, and external Connection transaction guards; it adds no unconditional cleanup. `tests/integration/workflow/test_version_pinning.py:78-151` checks that refused caller writes remain committable, explicit/external transactions remain active, clean implicit reads end, and corrupt snapshot failures unwind the scope.

**New breakage in the fix diff:** None found in the three changed files.

**Out-of-scope observations:** None relevant to this scoped re-review.

**Specification verdict:** Pass for the Task 4 pinned-snapshot DB boundary and the Task 6 connection-ownership ruling; no frozen interface changed.

**Quality verdict:** Pass. Evidence inspected: bounded-pool RED failed from absent audit row with recorder `TimeoutError`; GREEN passed (1); PostgreSQL selection/persistence checks passed (36); bridge unit tests passed (14); full unit log reports 2835 passed; lint and typecheck passed. Reported SHA-256 values match current production bridge source (`4fe3a9ca4e1bf466495382d60a0bece36d11c92aafa0d45230550ba4da9c20dc`) and the untracked Task 6 acceptance test (`4c3fb6f1abf409c6be1e8123a7a9d68af27e65fc3ce717b6a48ba98438382448`). No suite rerun was needed.

**Fix round:** All findings addressed, no new Critical or Important breakage.

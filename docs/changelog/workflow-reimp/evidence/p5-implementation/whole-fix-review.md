# P5 whole-review remediation code review

Range: `6dfff1b..6aba94a416b37ab67a1e80bc6b2438c58e89104e`. Reviewed the original whole review, fix report, supplied diff, four changed source/test files, their lock and validation dependencies, CONTRACT-v2, Spec-P5, and the approved design. This was a scoped read-only review; I did not rerun the broad suites. The fix report records 3,012 unit and 369 workflow/agent PostgreSQL integration passes, plus clean lint and typecheck.

### Strengths

- `app/services/agents/agent_apps_service.py:163-193` rechecks the App binding, selects the latest intact published chat snapshot, validates it, and commits the version and fingerprint while holding the same workflow ID lock used by PUT/publish. A failed validation occurs before the App update. The selected invalid published version is rejected rather than bypassed for an older one.
- `app/services/agents/workflow_bridge.py:189-203` supplies the selected root's exact historical descendants to `Phase.publish`; it does not consult newer current child definitions. The new unit regressions cover missing Answer, an incomplete successful exit, and a draft pinned child, including the draft App outcome.
- `app/services/agents/agent_apps_service.py:149-160` gives the lock/read/commit portion a worker-owned Session. The PostgreSQL test at `tests/integration/workflow/test_p5_agent_app_pin.py:51-135` observes advisory blocking in both App-first and workflow-first orders for PUT and publish. The deepagents branch remains unchanged.

### Issues

#### Critical (Must Fix)

None found.

#### Important (Should Fix)

1. **A PostgreSQL transaction probe and rollback still block the async request loop.**
   - File: `app/services/agents/agent_apps_service.py:140-149`; test: `tests/unit/agents/test_publish_workflow_app.py:331-366`.
   - The normal API path loads the App with `db.get`, so its request Session has an implicit transaction. Before `asyncio.to_thread`, this branch synchronously runs `session.connection().execute(SELECT pg_current_xact_id_if_assigned())` and then `session.rollback()`. A slow PostgreSQL response or connection failure therefore stalls unrelated requests on this loop, even though the advisory wait itself is now offloaded. The responsiveness test uses SQLite, which skips the PostgreSQL probe, and the real PostgreSQL lock test runs the coroutine in a separate executor thread rather than measuring loop responsiveness.
   - Move the complete request-session transaction check/cleanup into a bounded worker handoff, with no concurrent use of that Session, or restructure the route so its initial read and publication preparation are worker-owned. Add a PostgreSQL-path responsiveness test that delays the probe or rollback and confirms another coroutine can advance.

2. **Malformed historical child pins bypass located publish diagnostics.**
   - File: `app/services/agents/workflow_bridge.py:189-203`, especially line 191; dependency: `app/services/agents/workflow_bridge.py:120-135`.
   - `_load_pinned_versions` eagerly calls `_pinned_reference` and `_load_version_definition` before `validate_definition`. An intact legacy root whose subworkflow config lacks a version, or whose pinned child snapshot is missing, raises a generic `ValueError` such as `stored subworkflow version must be pinned` or `workflow version snapshot not found`. The App correctly stays draft, but the published `AgentAppNotPublishedError` has no issue code or root `nodes/<index>/config` locator. This leaves the original review's located-error requirement incomplete; the new tests cover a present draft child, which reaches the validator.
   - Build a partial exact-pin validation context for unavailable/malformed descendants, as the store publish path does, and let `validate_definition` emit the root-located subworkflow/dependency issue. Preserve fail-fast behavior for corrupt root snapshots and never substitute current or older child versions.

#### Minor (Nice to Have)

None found.

### Recommendations

- Keep the service error's code and DSL field locator when surfacing semantic validation. The current text preserves both for reports returned by `validate_definition`; the second issue identifies the paths where validation is never reached.
- Preserve the focused PostgreSQL serial-order test and the legacy semantic regressions during the follow-up fix. No broad rerun is needed solely for this review.

### Declined to judge

- P6 streaming, frontend behavior, and P8 dispatch limits: outside the P5 scope.
- Live Langfuse visibility and remote LLM behavior: outside this local/offline remediation.
- The full-suite pass counts in the fix report: accepted as reported evidence, not independently rerun in this read-only review.

### Assessment

**Ready to merge? No.** The selected-root publish gate and worker lock scope resolve the main failure modes, but the new PostgreSQL preflight can still block the async loop, and malformed historical dependencies lose their required located diagnostics. Fix these two Important issues before formal acceptance.

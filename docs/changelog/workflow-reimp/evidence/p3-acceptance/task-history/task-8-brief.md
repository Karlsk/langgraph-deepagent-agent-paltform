### Task 8: Debug retention without scheduler (TC-P3-09)

**Files:** Create `app/services/workflow/run_retention.py`; modify `app/core/config.py`; document operations in `docs/changelog/workflow-reimp/README.md` or P3 acceptance companion; test `tests/unit/workflow/test_run_retention.py`, `tests/integration/workflow/test_p3_retention.py`.

**Interfaces:** Host function `delete_expired_debug_runs(session: Session, *, now: datetime, ttl: timedelta) -> int` returns the number of deleted root trees. It deletes only root `mode="debug"` runs older than cutoff and their debug descendants transactionally via explicit selection/FK cascade; `WORKFLOW_DEBUG_RUN_TTL` is a positive integer number of days, default 7, converted to `timedelta(days=...)`. No new scheduler or engine-to-host dependency is added. The actual callable signature is host-private.

- [ ] RED tests insert expired completed debug root+child+node rows, an expired `running` debug root, an expired completed debug root with a `running` child, fresh debug root, old release root, old release child, and boundary timestamp; assert only the fully completed expired debug tree is deleted. A release descendant blocks deletion of its whole ancestor tree. Verify a DB error rolls back the transaction; zero matches returns zero.
- [ ] Implement one explicit host cleanup function, no auto-started worker. Document guarded manual SQL using `WHERE mode='debug' AND created_at < :cutoff` plus a preview `SELECT count(*)` and the disposable-DB demonstration. Production operator must supply the approved DB URL and cut-off; this plan does not execute cleanup. Note the FK cascade effect on node rows.
- [ ] GREEN focused tests, `uv run pytest -m unit`, `make lint`, `make typecheck`; commit `feat(workflow): support debug audit retention`; independent review verifies default 7 days and unchanged release retention.

The deletion predicate and boundary assertion are concrete:

```python
cutoff = now - timedelta(days=7)
deleted = delete_expired_debug_runs(session, now=now, ttl=timedelta(days=7))
assert deleted == 1
assert session.exec(select(WorkflowRun).where(WorkflowRun.run_id == "expired-debug")).first() is None
assert session.exec(select(WorkflowRun).where(WorkflowRun.run_id == "old-release")).one().status == "success"
assert session.exec(select(WorkflowRun).where(WorkflowRun.run_id == "at-cutoff-debug")).one().mode == "debug"

# First select candidate roots with mode == "debug" and created_at < cutoff.
# Reject a candidate tree containing a running root/descendant or any release
# descendant, then delete its debug rows in one transaction; FK CASCADE removes
# their node rows. Recheck after locking/inside the transaction before deletion.
```

Run `uv run pytest -m unit tests/unit/workflow/test_run_retention.py -q`, then verified-DB `uv run pytest -m integration tests/integration/workflow/test_p3_retention.py -q`, then task-wide gates. The manual SQL documented for operators must use the same strict `< cutoff` boundary and first preview affected root IDs/count.

## Whole-branch acceptance and evidence handoff

The handoff order is mandatory: implementation and independent final code review → persist evidence
before temporary workspace cleanup → invoke `rdp-verification` with the `rdp-imp` acceptance rules →
reconcile original DoD/navigation/reports → branch delivery decision. No push or merge is pre-authorized.

- [ ] After Task 8 review, inspect the final diff against TC-P3-01..09 and CONTRACT §§4.11–4.12/4.16–4.17/7. Verify frozen signatures, engine import direction, P8 exclusions, model/migration data preservation, and all route ownership paths. One fresh full-branch reviewer checks the integrated branch once, then fixes are targeted and re-reviewed; avoid repeating broad reviews without new changes.
- [ ] Provision a fresh disposable PostgreSQL named `workflow_fix01_test` with a verified isolated URL; capture `SELECT current_database()` and the URL redacted of credentials before migration. Run the additive migration/data preservation test, then **all involved integration tests**, including `tests/integration/workflow`, the focused P3 chat integration in `tests/integration/workflow/test_p3_chat_audit.py`, and offline Langfuse SDK export tests. Never point `make migrate` at ambient development/production. If the environment lacks a disposable DB, report the exact unrun gate instead of claiming acceptance.
- [ ] Run `uv run pytest -m unit`, `make lint`, `make typecheck`, plus pytest-cov against changed production modules. Compute ≥80% coverage for newly added/changed P3 code from a saved coverage report; exclude neither difficult branches nor the failure paths above without documented rationale. Capture command, exit code, timestamp, commit SHA, DB identity, and logs.
- [ ] Preserve final reports, offline exporter trace/span evidence, migration before/after row evidence, review decisions, and the final coverage XML/HTML summary in a persistent evidence directory **before** any executor temporary directory is cleaned. Redact credentials and message bodies. Store final evidence under `docs/changelog/workflow-reimp/evidence/p3-acceptance/` and record readable command/result and review summaries in `p3-acceptance.md` and `p3-final-review.md` in the same changelog directory.
- [ ] Close the RDP acceptance/DoD navigation: update P3 spec checklist and `docs/changelog/workflow-reimp/README.md` links to the accepted evidence, mark live Langfuse platform visibility as a separate environment follow-up, and explicitly record P8 dispatch precision deferral. Do this and obtain the final branch review **before** any branch integration/merge. Retain the approved current-branch sequential subagent method.

## Remaining conditions

1. `EXP-CALLBACK` is CLOSED; production Task 5 TDD, SDK-version fallback, retry/exception reset, and offline exporter acceptance remain implementation work, not exploration uncertainty.
2. The old flat runs list keeps a deprecation hint throughout its one-version-cycle compatibility period. `Sunset` is omitted until deployment config fixes a real date; Task 6 tests both configured and unset states. No date decision blocks implementation.
3. A task-owned disposable PostgreSQL has been provisioned at port 15449 (15439 belongs to another project). Keep exact endpoint/database/user guards; Task 1 updates the old migration fixture to this isolated profile and makes historical migration tests restore the incoming head.
4. The contract/spec reconciliation is complete. This implementation plan was approved on 2026-09-25; use the already chosen current-branch sequential subagent method. Any newly discovered frozen contract conflict still requires an explicit decision.

### Task 6: Runs API, consistent owner filtering and old-list deprecation (TC-P3-06)

**Files:** Modify `app/workflow/api.py`, `app/core/config.py`; add `tests/unit/workflow/test_api_runs_p3.py`, `tests/integration/workflow/test_p3_runs_api.py`. Keep existing `tests/unit/workflow/test_api.py` compatibility coverage.

**Interfaces:** Existing `GET /workflows/{workflow_id}/runs` remains paginated when `root_run_id` omitted. With `root_run_id`, return a parent/descendant tree including `parent_node_key`. New `GET /runs?session_id=` returns cross-workflow session runs. Existing `GET /workflows/{workflow_id}/runs/{run_id}` detail adds `nodes` with `sub_run_id` and node metadata. Responses retain current unified envelope and relevant rate-limit key. Add a single host-private query filter taking `(db, user)` and returning authorized run IDs/rows; reuse it for list/tree/detail/session.

- [ ] RED auth tests seed admin, owner A, owner B, and orphan/non-session runs. Admin sees all; A sees only A session roots and descendants through all four query forms; guessed B root/child IDs and workflow ID fail with nonrevealing 404 or empty list as appropriate. Session ownership comes from `app.models.session.Session.user_id`, not an untrusted `created_by` string. Preserve current non-session visibility. Test mixed-workflow descendants, pagination counts after auth filter, missing parent, and deleted session row according to the same anti-enumeration predicate.
- [ ] RED shape tests: root query returns complete ordered tree with child `parent_node_key`; node detail includes attempt/iteration/status/inputs/outputs/error/span/tokens/meta/sub_run_id; old flat list still works and has all additive summary fields. Assert the old flat list always sends a deprecation hint (for example `Deprecation: true`); with a test-configured `WORKFLOW_RUNS_SUNSET_AT` HTTP-date it additionally sends `Sunset`, while an unset value omits `Sunset`. Reject malformed configured dates, document date format and one-version-cycle policy. No production date is required before implementation.
- [ ] Regression API execute test ensures one persisted root row from Task 3's atomic recorder switch, including `created_by` and actual inputs; retain response metadata and legacy `execution_logs` serialization.
- [ ] Implement one authorization predicate applied before count, pagination and serialization; build tree from authorized rows only and sort deterministically by start/id. Thread blocking query work in async routes. Confirm `_persist_workflow_run` was already removed in Task 3. Register `/runs` before dynamic `/workflows/{workflow_id}` paths if routing order requires it. Add rate limiting and auth dependency to every new route.
- [ ] GREEN focused tests, `uv run pytest -m unit`, `make lint`, `make typecheck`; commit `feat(workflow): expose authorized run trees`; independent review tries all ID-guessing paths and checks old endpoint contract.

Use a single DB-level authorization expression before pagination or projection, with child rows carrying the parent session ID:

```python
def _visible_runs_stmt(user: User):
    stmt = select(WorkflowRun)
    if user.username in settings.WORKFLOW_ADMIN_USERNAMES:
        return stmt
    own_session_ids = select(SessionRow.id).where(SessionRow.user_id == user.id)
    return stmt.where(or_(WorkflowRun.session_id.is_(None), WorkflowRun.session_id.in_(own_session_ids)))

# old route, after envelope creation:
headers = {"Deprecation": "true"}
if settings.WORKFLOW_RUNS_SUNSET_AT is not None:
    headers["Sunset"] = format_datetime(settings.WORKFLOW_RUNS_SUNSET_AT, usegmt=True)
```

Import `SessionRow` as the host model, `or_` from SQLAlchemy, and `format_datetime` from `email.utils` at file top. The sample predicate must be applied to the existing `workflow_id` filter, count, root-tree fetch, detail and global session fetch; enforce 404 for unauthorized detail/root. With `Sunset` unset, omit that header. Run `uv run pytest -m unit tests/unit/workflow/test_api_runs_p3.py tests/unit/workflow/test_api.py -q`, then verified-DB `uv run pytest -m integration tests/integration/workflow/test_p3_runs_api.py -q`, then task-wide gates.

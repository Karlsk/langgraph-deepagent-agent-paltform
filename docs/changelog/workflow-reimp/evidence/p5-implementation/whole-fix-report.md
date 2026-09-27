# P5 whole-review Important findings: implementation report

Date: 2026-09-27  
Code commit: `6aba94a416b37ab67a1e80bc6b2438c58e89104e`

## Changes

1. AgentApp publication now validates the selected immutable published chat root with `Phase.publish` and an exact context assembled from its pinned snapshot closure before writing the App pin. Validation issues retain their code and DSL field locator in the 422-style service error. It rejects the selected invalid version without choosing an older published version.
2. The workflow App branch opens a worker-owned SQLModel Session. Advisory-lock acquisition, snapshot selection and validation, App update, and commit all run in that worker under the same workflow ID lock. The request Session is checked for pending/explicit/flushed writes before handoff and its stale App identity entry is expired after the worker returns. The deepagents branch is unchanged.
3. The real PostgreSQL lock-order test now exercises the worker Session when the App acquires the lock first, and still observes both PUT and publish contenders waiting on the same advisory lock.

Changed files: `app/services/agents/workflow_bridge.py`, `app/services/agents/agent_apps_service.py`, `tests/unit/agents/test_publish_workflow_app.py`, `tests/integration/workflow/test_p5_agent_app_pin.py`.

## RED → GREEN evidence

- Hash-valid legacy published chat snapshot version 2 with no Answer, after a valid version 1: focused test failed with `DID NOT RAISE AgentAppNotPublishedError`; after the publish gate, `tests/unit/agents/test_publish_workflow_app.py` passed `15 passed`. Added focused passing cases for a conditional successful exit missing required Answer and for an intact root pinning a draft child; each leaves the App draft with no pin.
- Simulated 300 ms lock wait: focused test failed because an unrelated async task resumed after `0.31568245799280703` seconds against a `< 0.15` second assertion. After moving the lock/read/commit scope to the worker, the focused AgentApp publication file passed `17 passed` before the extra incomplete-exit regression was added.

## Final checks

- `uv run pytest -m unit -q --tb=short`: **3012 passed, 396 deselected**.
- `uv run pytest -m integration tests/integration/workflow tests/integration/agents -q --tb=short`: **369 passed** against the guarded, dedicated local PostgreSQL test database.
- Focused PostgreSQL App pin/lock-order and migration suite: **5 passed**.
- `make lint`: **All checks passed!**
- `make typecheck`: **0 errors, 0 warnings, 0 informations**.
- `git diff --check`: clean before commit.

The first PostgreSQL attempt was blocked by the sandbox's localhost socket policy (`Operation not permitted`); the approved elevated retry completed successfully. No real LLM calls or external network endpoints were used. Coverage was not rerun for this narrow fix; the full ordinary unit and integration gates above passed. Formal P5 acceptance status in the spec/README was not changed.

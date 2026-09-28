# Task 8 — cross-path implementation evidence (steps 1–3)

Base `0152a11`, shared `workflow-reimp` checkout. Task 1–7 implementation/review reports and persistent evidence were checked; those reports retain their individual historical gate counts. Authority: full CONTRACT-v2, approved spec-p6-01a-v2-editor and approved plan Task 8. This is an implementer handoff, not the independent review or final seven-dimensional verification report. No spec/README completion state was changed. No SSE, single-node debug, snippet, P7/P8 nodes, push, merge or deployment.

## TC mapping

| TC | Implementation and verification | Evidence |
| --- | --- | --- |
| TC-P6-01A-01 | Existing document/projection/ref implementation retained. New PostgreSQL cross-path test compares every normalized DSL field in PUT, authoritative GET and DB reconstruction after edits; ordered same-source/target conditions, duplicate display names, config/state/secret refs/layout are preserved. Unknown plugin draft separately previews and round-trips without claiming executable support. | `test_p6_definition_preview.py` rich/unknown cases, `cross-path-green.log`; full frontend graph/ref suites |
| TC-P6-01A-02 | Existing forms/catalog/condition/loop controls tested in full frontend suite. Cross-path executable fixture includes loop body membership, ordered condition edges and pinned subflow. Both serial and parallel runs execute real compiled graphs and local sandboxed Python without external calls. | Backend integration final; frontend final; normalized shared `workflow-executable-v2.ts` |
| TC-P6-01A-03 | Preflight full persistent/process snapshot equality, PUT revalidation and provider races retained. Rich edited document previews with zero mutations, then saves separately. | `test_p6_definition_preview.py` (7 tests), existing unit validation suite |
| TC-P6-01A-04 | GET/edit/preview/PUT/publish/no_change/task/audit with real DB. Parent pin stays at published child v2 even after child PUT changes current. Root has two distinct call rows with real iteration indices and child-run links. Added read-only canvas audit instance layer and node badges. | `v2RunOverlay.ts`, `WorkflowRunOverlay.vue`, Actions/Designer/Canvas/Node wiring; overlay/model/DOM tests; final gates |

## Completion-state foundation

The existing P3 node detail exposes `id`, `run_id`, `node_key`, `iteration_index`, `sub_run_id`, `status`. The UI explicitly maps persistent `workflow_node_runs.id` to `execution_id=String(id)` and uses `run_id:execution_id` for identity. Original numeric `id` is retained. It does not fabricate IDs or infer missing iteration values. Root nodes locate by key; child/grandchild lineage follows existing parent_run_id/parent_node_key to the root caller. Missing/cyclic ancestry has no guessed canvas target.

After task success, “读取完成态” reads the authorized run tree then every run detail. The list and graph node badges retain repeated serial/parallel executions independently. Clicking a child instance selects the root caller configuration. Audit state is separate from the DSL; selecting/loading it does not PUT. Definition identity/version/dirty changes clear the overlay. A second successful task changes run ID and clears prior node instances before the next read. Async results are generation-guarded. Read failures show a safe retry message. No SSE contract is introduced.

## RED, direct passes and corrections

- Missing new overlay module initially failed collection (`overlay-red.log`); not counted as behavioral proof. A minimal button-only scaffold then failed both actual behavior assertions (0 instances versus 3; no safe read error). `overlay-behavior-red.log`: 2 failed. Implementation made both green (`overlay-green.log`). Additional ancestry and stale response regressions passed directly.
- The second-task regression actually failed because previous instances remained on the canvas. `overlay-repeat-red.log`: 1 failed. Watching completed run identity clears them; final DOM/full tests pass.
- New backend rich/unknown flows required no product change. First sandboxed PG run was denied localhost TCP, not product RED. Authorized first run had two test assertion failures because API `metadata={}` was compared as a DSL field. Corrected DB assertion excludes only envelope metadata; all normalized DSL fields remain compared. `cross-path-green.log`: 7 passed.
- Full integration initially encountered a schema baseline mismatch: existing migration/reset guards require v8 while the task DB entered at w9. No guard was weakened. After bounded baseline downgrade, 341 passed and two old sandbox tests failed on obsolete raw-message expectations (`no-import`, `use code`). Updated only tests to assert exact frozen NODE_POLICY_INVALID code/path/redacted message, retaining 422, no DB row/mirror/registry write, and no submitted secret/module echo. One interim expected message lacked its stable path suffix; corrected against the actual frozen projection. Final integration is green.
- An intermediate canvas test caught an unsolicited empty `executionInstances` property on ordinary nodes. Canvas now passes original node data unchanged when no overlay exists; node badges are projected only for nonempty runtime instances.
- Frontend JSON fixture import initially failed composite test type-check (TS6307). Converted the fixture to a typed TS constant; no tsconfig relaxation.
- Initial pytest-cov used file names instead of source directories and produced no data; a subsequent dotted-module source selection caused premature application import/SQLModel table re-registration during collection. Neither is an accepted coverage report. Final coverage uses `--cov=app`, letting normal test collection control imports. Preserve failed logs to distinguish harness problems from product regressions. Persisted logs have trailing whitespace normalized for the repository diff check; the task database password, if present in connection failure tracebacks, is replaced with an explicit redaction marker (listed in environment.json).

## Actual component DOM walk

Executed `tests/views/workflow-cross-path.spec.ts` with real WorkflowDesignerView, WorkflowCanvas, installed VueFlow, metadata/loop panels, actions, task dialog and audit overlay. API transport and Element Plus dialog shell are substituted; no engine/persistence success is inferred from those mocks (real executable fixture is independently exercised by PG tests).

1. Mount current rich executable definition; observe actual `.vue-flow` and explicit loop body `call_child` boundary.
2. Change workflow JSON description, click **预检（不保存）**: validate called, PUT count remains zero.
3. Click **保存**: complete edited definition passed to PUT; nodes, both condition edges and layout retained; server draft v8 displayed.
4. Click **发布已保存版本**: publication result v9 remains visible after authoritative reload.
5. Click **Task 试运行**, enter `["a","b"]` in declared `items`, click **运行**: direct inputs sent to `/tasks` adapter.
6. Click **读取完成态**, then the displayed invocation: run details loaded, graph receives per-instance projection and selected node panel becomes `route`; no additional save.
7. Click **运行** again with a new run ID: prior graph instances become empty pending the next audit load.

The full component suite also executes actual DOM buttons selecting each overlapping edge by the visible ordered edge list, independently edits its label and saves while retaining its sibling. It renders repeated node badges (success/failed, indices 0/1, nested child), condition controls, subflow selection and loop membership. These are DOM component interactions, **not a manual real-browser/backend session**. Happy-dom has no real element geometry; VueFlow reports missing measurable width/height/styles in test environment. Pixel layout, drag feel and browser-auth integration were not visually verified. No screenshots or browser acceptance are claimed.

## Reproducible commands and environment

All backend runs used `APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1 UV_CACHE_DIR=/private/tmp/p6-uv-cache`, with the existing local `TIKTOKEN_CACHE_DIR`. PG runs source `/private/tmp/p6-01a-test-env.sh` without printing it. Zero real external network/LLM calls; only the explicitly guarded local DB is contacted.

- `uv run pytest -m unit` (first run adds invalid no-data cov selectors; tests themselves all pass): `backend-unit.log`.
- Correct final coverage: `uv run pytest -m unit --cov=app --cov-report=json:docs/changelog/workflow-reimp/evidence/p6-01a/task-8/backend-all-coverage.json --cov-report=term`: `backend-unit-coverage-final.log`.
- `uv run pytest -m integration tests/integration/workflow`: `backend-integration-final.log`.
- `make lint`, `make typecheck`: `lint.log`, `typecheck-backend.log`.
- `npm test --prefix agent-web -- --coverage --coverage.reporter=json-summary --coverage.reporter=json --coverage.reporter=text`: `frontend-final.log`.
- `npm run type-check --prefix agent-web`, `npm run build --prefix agent-web`: `typecheck-frontend.log`, `build.log`.
- `git diff --check`: recorded before commit.

Database identity: `codex-workflow-p6-db`, image `pgvector/pgvector:pg17`, mapping `127.0.0.1:15449->5432/tcp`; configured/live database `workflow_fix01_test`, user `workflow_test`. Existing test guard verifies endpoint and live identity. Bounded schema commands reuse `tests.integration.workflow.test_workflow_timestamp_migration.migrate(engine, direction, revision)`, whose subprocess runs `python -m alembic` with that verified engine's environment. Before suite: `downgrade v8d4b0f5c3e2` from w9 (`db-baseline.log`). After full suite: `upgrade w9e5c1a7f3d4`, verified w9 (`db-restored.log`). No other DB or container is modified.

## Gate results and coverage

Final gates: backend full unit **3035 passed / 405 deselected**, guarded workflow integration **343 passed**, frontend **850 passed / 86 files**, lint/pyright/vue-tsc/build/diff-check all pass. Backend whole-project line coverage is **87.02%** (rounded CLI 87%); newly added executable backend lines: API **117/127 = 92.13%**, store **11/11**, provider facade **3/3**, App schema **13/13**. Config/validation changes are entries in already-executed literals, not separately executable lines. New frontend modules range **94.64–100%** lines; new task-8 model and component are **100%**, component branches **90.47%**.

Final result counts and machine coverage are summarized in `gate-summary.json`, `new-module-coverage.json`, `backend-changed-line-coverage.json` and full tool-produced coverage JSON. New frontend modules all exceed 80% line coverage; the new task-8 instance model/component have 100% lines. Existing whole-file backend/store or whole-project totals are reported separately from newly added executable lines. Warnings remain: Vite existing >500kB chunks/PURE comments, Node localstorage-file, happy-dom geometry, and Python existing resource warnings.

Independent overall review and formal rdp-verification remain with the main agent; 01B/P6-02/P6-03 remain unimplemented.

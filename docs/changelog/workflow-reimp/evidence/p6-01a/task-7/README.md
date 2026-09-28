# P6-01A Task 7 implementation evidence

Scope: TC-P6-01A-04 publish/version/task/chat management. Base `db34587`; current checkout `workflow-reimp`; no worktree, push, deployment, external network/LLM test calls or database migrations.

## Behavior and source mapping

- `app/schemas/agent_apps.py`: response projects the existing ORM `workflow_version`; create/PATCH explicitly reject this read-only field. No route/service/ORM/execution semantic changes.
- `tests/unit/agents/test_agent_app_workflow_pin_read.py`: real FastAPI response serialization for list, paginated list, published list, detail and publish; workflow/deepagents null; client pin rejection.
- `agent-web/src/api/workflow.ts`: `/tasks` gets the direct inputs object (never `{input: ...}`), publish accepts optional comment, versions retain page/pageSize, audit tree uses authenticated shared `get` with `root_run_id`. `/execute` API removed.
- `WorkflowExecuteDialog.vue`: loads current saved v2 task, including draft; renders declared input fields, preserves scalar and JSON types, defaults/omission; safe field errors; outputs/run/version/duration; authenticated audit tree action. Chat/failed load fails closed. Generation and run identity suppress stale requests.
- `WorkflowActionsV2.vue` + designer/list: saved-only publication/task, issue location, no_change, read-only version history, server version reload, published pinned chat Apps and session creation. Workflow publication never synthesizes an App pin. Refresh reads the App again; no available pinned published App means no run entry.
- `workflow-designer-save.spec.ts`: draft → publish v8 → local edit blocks publish → PUT v9 draft → publish v10, server state and edited body retained.
- `workflow-chat-pin-v2.spec.ts`: workflow publish does not change App pin v4; refreshed republished App response displays v8; draft/null-pinned Apps excluded; chat creates `/sessions` through existing API and navigates to the session.
- Existing backend pin semantics were not reimplemented. The full unit gate includes `tests/unit/agents/test_publish_workflow_app.py::test_publish_pins_latest_published_and_republish_changes_identity` and `::test_pinned_host_executes_old_snapshot_and_rejects_deleted_root`.
- Legacy execution-dialog S21/state_schema tests were replaced by v2 task behavior tests; legacy audit drawer tests remain. Inactive v1 helper modules remain outside the reachable designer; there are no `/execute` requests in frontend source.

## RED chronology and limitations

1. First backend collection attempt omitted `TIKTOKEN_CACHE_DIR`, causing a dependency's tokenizer download attempt to fail at DNS. No network request succeeded and no LLM call was made. This is an environment initialization failure, not RED evidence. All subsequent backend commands used the supplied local tokenizer cache and offline uv configuration.
2. Initial response fixtures omitted `system_prompt` and used `pageSize` rather than the Python service shape `page_size`, causing unrelated response validation failures. Those fixtures were corrected. The unmodified HEAD schema was temporarily restored, all nine tests rerun, and the implementation restored afterward. **`red-backend.log` is this final valid RED**: missing workflow_version response keys and acceptance of the forbidden client pin. `green-target-backend.log` then records 9 passed.
3. `red-frontend.log`: initial minimal management component and old execution dialog fail nine behavioral assertions (no controls/declared-input/task/chat functionality). `green-target-frontend.log` records the initial 9 passed; the final suite includes additional cases.
4. `red-stale-tree.log` and `red-stale-tree-error.log`: deferred old audit success/error polluted a newer run result. Both were reproduced before repair; final tests cover both success and failure late responses.

Log trailing whitespace and redundant blank EOF lines are normalized for repository diff hygiene; command results are unchanged.

## Reproducible gates

Backend prefix (no secrets in this report):

```sh
source /private/tmp/p6-01a-test-env.sh
export APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1
export UV_CACHE_DIR=/private/tmp/p6-uv-cache
export TIKTOKEN_CACHE_DIR=/Users/gaorenjie/.cache/uv/archive-v0/GV5Rq18WZ6osBZFwmmdFl/llama_index/core/_static/tiktoken_cache
uv run pytest -m unit
make lint
make typecheck
```

Frontend from `agent-web`: `npm test`, `npm run type-check`, `npm run build`. The final Vitest invocation also collects V8 coverage for changed production files; full flags are visible in `vitest-full.log`.

- `backend-unit-full.log`: **3035 passed, 402 deselected**.
- `lint.log`: all checks passed.
- `typecheck-backend.log`: 0 errors, warnings, informations.
- `vitest-full.log`: **83 files, 840 tests passed**, with coverage.
- `typecheck-frontend.log` and `build-frontend.log`: successful commands. Vite retains the existing >500 kB bundle advisory; no build error.
- `diff-check.log`: no whitespace errors.
- `coverage-backend.log/json`: 61 focused schema tests and actual coverage data.
- `coverage-frontend/`: V8 full data and summary. Both newly implemented management/task components have 100% line coverage and >=80% function coverage; their branch coverage is at least 90%.
- `changed-line-coverage.json`: executable added-line intersection of git diff versus coverage.py/V8 maps, including the new Actions component. **233/233 executable added lines covered (100%)**. Type-only DTO additions are not executable. Existing untouched API methods lower whole-file aggregate coverage and are not represented as newly covered code.

Independent review and Task 8/overall acceptance are pending. No claim of SSE, node debug, snippet, live network/LLM behavior or manual UI walkthrough is made in this task.

## Independent-review follow-up

A P2 identity-watch finding was reproduced and repaired after the initial commit. See [follow-up evidence](review-fix/README.md): three parent/child integration RED cases, 21 focused GREEN, final full frontend **843 passed** plus type-check/build. Scoped re-review remains pending.

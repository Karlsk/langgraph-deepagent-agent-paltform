# Task 8 — pinned chatflow session wrapper and explicit memory

## Implementation

- `build_chatflow_graph(workflow_id, checkpointer, *, workflow_version=None)` preserves the original first two arguments and fails closed without an explicit App pin.
- The compiled closure captures the scalar workflow version. Each turn reads memory from `_load_published_chat_snapshot` for that exact version and calls `execute_pinned_host_workflow` with the same version. No turn reads the mutable AgentApp. Snapshot DB IO and execution run together in the existing worker-thread boundary.
- The last HumanMessage supplies the current query; non-string/multimodal/blank input is rejected without flattening or stripping the returned text. Only preceding user/assistant messages can enter history. Missing/disabled memory supplies `[]`; full supplies all preceding eligible messages; window=N selects the last N messages. Checkpoints retain the entire session transcript.
- The bridge receives exactly `{query, history}`. Only a nonblank string `RunResult.output.answer` becomes one AIMessage, preserving the original text. Deleted `extract_reply` and JSON/tail-message guessing. Failed runs still raise and retain existing session/audit context.
- Runtime graph construction passes the App's pin. Existing task/current bridge behavior is unchanged.

## Authorized scope extensions

The controller explicitly authorized two narrow legacy-test updates after scope conflicts were reported:

1. `tests/unit/agents/test_workflow_runtime.py`: replace old fallback/full-message/no-pin assumptions with P5 contracts, retaining runtime, stream, checkpoint, audit, history and cache coverage. Former fallback tests now assert rejection, plus explicit Answer priority.
2. `tests/unit/workflow/test_server_bootstrap.py`: update only the chatflow worker test/helper to use a published chat pin and assert actual version-snapshot DB reads remain off the event-loop thread. Other bootstrap tests are unchanged.

## TDD / regression evidence

All commands use `APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1 UV_CACHE_DIR=/private/tmp/p5-uv-cache TIKTOKEN_CACHE_DIR=/Users/gaorenjie/.cache/uv/archive-v0/GV5Rq18WZ6osBZFwmmdFl/llama_index/core/_static/tiktoken_cache`.

- RED before implementation: `uv run pytest tests/unit/agents/test_chatflow_memory.py tests/unit/agents/test_chatflow_answer.py -q` — **17 failed**. Existing signature rejected `workflow_version`; the unpinned graph did not raise. Log: `/private/tmp/p5-task8-red.log`.
- Initial collection/setup mistakes were corrected (this project uses `asyncio.run`, not a registered `asyncio` pytest marker; fixture WorkflowDefinition needs entry point and at least one node). These are not counted as production RED evidence.
- Integration behavioral regression check: loaded baseline `758559b` chatflow implementation in an isolated Python module and temporarily bound only that process's runtime builder to it (adapter ignores the new keyword). The new DB/App/bridge integration test failed with `chat payload requires exactly query and history`. No workspace production source was reverted. Log: `/private/tmp/p5-task8-baseline-integration.log` (two import-rewrite warnings from invoking pytest inside the runner).
- GREEN focused: `uv run pytest tests/unit/agents/test_chatflow_memory.py tests/unit/agents/test_chatflow_answer.py tests/unit/agents/test_workflow_runtime.py tests/unit/workflow/test_server_bootstrap.py tests/integration/agents/test_chat_flow.py -q` — **44 passed**. Log: `/private/tmp/p5-task8-focused.log`.
- The real SQLite integration covers workflow PUT draft, publish, App publish, cached runtime creation, pinned bridge and deterministic Python node execution. Old runtime remains pinned after draft/workflow publish AND after the same App ORM object is republished; a newly built runtime upgrades its definition and memory policy. All 10 transcript messages remain saved.
- Prompt tests exercise actual LLM node prompt construction with a fake model: history is absent unless explicitly referenced.
- Coverage: `uv run pytest tests/unit/agents/test_chatflow_memory.py tests/unit/agents/test_chatflow_answer.py tests/unit/agents/test_workflow_runtime.py --cov=app/services/agents --cov-report=term-missing -q` — **35 passed**, wrapper **97%** (64 statements, 2 unexecuted defensive rejection lines). Log: `/private/tmp/p5-task8-coverage.log`.
- Coverage's dotted-module `--cov=app.services.agents.chatflow_graph` triggered an import-order `pydantic.root_model` collection error. Using a filesystem source directory avoids pre-importing the application and gives the successful coverage result above; no production change was needed.

## Gates

- First full unit run: **3007 passed, 1 failed**; sole failure was the obsolete bootstrap test above, then explicitly authorized and updated.
- Final full unit: `uv run pytest -m unit` — **3008 passed, 390 deselected**, 60.79 s (`/private/tmp/p5-task8-unit.log`).
- `make lint`: **All checks passed** (`/private/tmp/p5-task8-lint.log`).
- `make typecheck`: **0 errors, 0 warnings, 0 informations** (`/private/tmp/p5-task8-typecheck.log`).
- `git diff --check`: clean.

## Files

- `app/services/agents/chatflow_graph.py`
- `app/services/agents/runtime.py`
- `tests/unit/agents/test_chatflow_memory.py` (new)
- `tests/unit/agents/test_chatflow_answer.py` (new)
- `tests/unit/agents/test_workflow_runtime.py` (authorized legacy migration)
- `tests/unit/workflow/test_server_bootstrap.py` (authorized legacy migration)
- `tests/integration/agents/test_chat_flow.py`

## Self-review / concerns

Reviewed complete diffs and contract V-12/§4.15. Exact pin and memory selection, query preservation, history boundary, single normalized Answer, thread boundary and transcript preservation are covered. No new node types, task execution changes, public registry signatures, real network/LLM calls, migrations, worktrees, pushes, merges or deployment. Coverage meets the required threshold. No unresolved implementation concern. Integration here is local SQLite, not final P5 PostgreSQL/environment acceptance.

## Commit

`a98a148 feat(agents): run pinned chatflows with explicit memory`

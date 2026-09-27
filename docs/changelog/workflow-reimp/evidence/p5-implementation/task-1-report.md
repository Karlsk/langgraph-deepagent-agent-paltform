# Task 1 report — TC-P5-01 field contracts and task input normalization

Status: DONE after independent-review fix

Commits: `9876ff20f95ded7f278dc4ff941b691def19a5f1` (`feat(workflow): validate task field contracts`) and `56e4551` (`fix(workflow): keep task input normalization task-only`).

## Scope and contract

Implemented only the Task 1 slice from `task-1-brief.md`, aligned with `CONTRACT-v2.md` §4.1/§4.15 and Spec-P5 §3/TC-P5-01. The public `FieldError`, `validate_inputs`, and `validate_outputs` signatures match the frozen contract. `_normalize_task_inputs` is private. Output projection and `RunResult` were untouched. No network or LLM calls were added.

## RED evidence

After adding `tests/unit/workflow/test_outputs_contract.py`, ran:

```text
APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1 UV_CACHE_DIR=/private/tmp/p5-uv-cache TIKTOKEN_CACHE_DIR=/Users/gaorenjie/.cache/uv/archive-v0/GV5Rq18WZ6osBZFwmmdFl/llama_index/core/_static/tiktoken_cache uv run pytest -m unit tests/unit/workflow/test_outputs_contract.py tests/unit/workflow/test_graph_builder.py -q
```

Result: exit 2 during collection, `ModuleNotFoundError: No module named 'app.workflow.outputs_contract'`. This was the expected missing implementation.

## Implementation and GREEN evidence

- `app/workflow/outputs_contract.py`: added `FieldError`, pure input/output validators, and a shared recursive field checker. It rejects missing required fields even if a default is declared, extra keys, wrong scalar/list/object types, and nested object violations. Errors sort by dotted field path. JSON remains a black box. Optional task defaults and normalized caller values are deep-copied. Optional output defaults are not applied.
- `app/workflow/graph_builder.py`: replaced its loose private input validator with `_normalize_task_inputs`, preserving the existing `WorkflowValidationError` behavior and legacy missing-key wording relied on by registry tests.
- `tests/unit/workflow/test_outputs_contract.py`: tests required/default precedence, default isolation, bool/int/float boundaries, list/object/json behavior, nested extra/missing/type errors, sorting, non-mutation, and optional outputs.
- `tests/unit/workflow/test_graph_builder.py`: proves `build_initial_state` follows required/default and nested type rules.

Initial targeted tests (`test_outputs_contract.py`, `test_graph_builder.py`, `test_registry.py`): **116 passed**. Initial full unit suite: **2,861 passed, 379 deselected**, exit 0. `make lint`: **all checks passed**, exit 0. `make typecheck`: **0 errors, 0 warnings**, exit 0. `git diff --check` passed before commit. All checks used the offline environment shown above where applicable.

The first full-unit run found one existing registry assertion expecting the phrase `missing required input keys`; I preserved that phrase in the raised error and reran the targeted and full gates successfully.

## Review and concerns

The independent review identified a Task 1 boundary issue: `build_initial_state` applied task normalization to chat as well. Two new graph-builder tests were RED: the empty-chat test raised `AssertionError: task normalizer called for chat`, and the nonempty-chat test received the task error instead of a chat-specific guard. A first `-k` selector typo selected no tests (exit 5); the corrected RED command was:

```text
APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1 UV_CACHE_DIR=/private/tmp/p5-uv-cache TIKTOKEN_CACHE_DIR=/Users/gaorenjie/.cache/uv/archive-v0/GV5Rq18WZ6osBZFwmmdFl/llama_index/core/_static/tiktoken_cache uv run pytest -m unit tests/unit/workflow/test_graph_builder.py -q -k 'chat_bootstrap or chat_nonempty'
```

The fix dispatches by `defn.kind`: task alone calls `_normalize_task_inputs`; chat preserves the pre-P5 empty payload path, while nonempty chat payloads are rejected by a separate legacy guard. The later chat `{query, history}` implementation remains in Task 3. No files outside Task 1 scope changed.

Post-fix targeted tests (`test_outputs_contract.py`, `test_graph_builder.py`, `test_registry.py`): **118 passed**. Post-fix full unit suite: **2,863 passed, 379 deselected**, exit 0. `make lint`: **all checks passed**, exit 0. `make typecheck`: **0 errors, 0 warnings**, exit 0. `git diff --check` passed. I self-reviewed the boundary diff; no remaining Task 1 concerns. The later TC-P5-01 endpoint and registry output-validation steps are assigned to later P5 tasks and are outside these commits. This report is stored in the ignored SDD record directory and is not part of the code commits.

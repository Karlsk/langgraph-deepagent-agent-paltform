# Task 3 implementation report

Status: DONE

## Implementation

- Replaced the interim empty-chat guard with closed private `{query, history}` validation. Query must be a string with nonempty `strip()` but its original value is retained. History contains only `{role, content}` records with `user` or `assistant` roles and string content.
- `build_initial_state` places only `query` in `input`; it copies prior messages into `sys.history` and derives `sys.history_text` as one role line per message with JSON-escaped content. `VarPool.get` provides detached reads of those values.
- Exposed the reserved `input.query: str` in the chat catalog and reference checker only. Task catalog and task input validation remain declaration-driven.
- Replaced the two interim legacy chat tests in `test_graph_builder.py`, as explicitly approved by the controller.

## TDD evidence

- RED: `APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1 UV_CACHE_DIR=/private/tmp/p5-uv-cache TIKTOKEN_CACHE_DIR=/Users/gaorenjie/.cache/uv/archive-v0/GV5Rq18WZ6osBZFwmmdFl/llama_index/core/_static/tiktoken_cache uv run pytest -m unit tests/unit/workflow/test_chat_state.py tests/unit/workflow/test_chat_catalog.py -q` exited 2 during collection: `ImportError: cannot import name '_normalize_chat_payload'`. Expected because the chat normalizer had not yet been implemented.
- GREEN: the same targeted command plus `tests/unit/workflow/test_graph_builder.py` passed: `90 passed in 2.85s`.

## Project gates

- `APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1 UV_CACHE_DIR=/private/tmp/p5-uv-cache TIKTOKEN_CACHE_DIR=/Users/gaorenjie/.cache/uv/archive-v0/GV5Rq18WZ6osBZFwmmdFl/llama_index/core/_static/tiktoken_cache uv run pytest -m unit -q`: `2899 passed, 379 deselected in 56.19s`.
- The same environment with `make lint`: `All checks passed!`.
- The same environment with `make typecheck`: `0 errors, 0 warnings, 0 informations`.
- `git diff --check`: passed.

The first lint/typecheck invocation omitted the provided offline cache settings and could not initialize the default cache. Both gates passed after rerunning with the required settings.

## Files

- `app/workflow/graph_builder.py`
- `app/workflow/catalog.py`
- `app/workflow/validation.py`
- `tests/unit/workflow/test_chat_state.py`
- `tests/unit/workflow/test_chat_catalog.py`
- `tests/unit/workflow/test_graph_builder.py`

## Self-review

Reviewed payload key closure, role/content types, query preservation, JSON escaping of newline role forgery, copy isolation, direct registry acceptance/rejection, and chat/task catalog symmetry. No unresolved concerns within Task 3. Host-side memory windowing and Answer extraction are owned by later tasks.

## Review follow-up

The independent review approved Task 3 with two minor test-precision findings. Updated only the two new test files: invalid `input.query.extra` now asserts `REF_DEPTH_EXCEEDED` and unknown `input.history` asserts `REF_NOT_FOUND`; the registry acceptance case now projects the probe's resolved value and asserts the original padded query reaches `RunResult.output`.

- `APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1 UV_CACHE_DIR=/private/tmp/p5-uv-cache TIKTOKEN_CACHE_DIR=/Users/gaorenjie/.cache/uv/archive-v0/GV5Rq18WZ6osBZFwmmdFl/llama_index/core/_static/tiktoken_cache uv run pytest -m unit tests/unit/workflow/test_chat_state.py tests/unit/workflow/test_chat_catalog.py -q`: `21 passed in 1.72s`.
- The same environment with `make lint`: `All checks passed!`.
- The same environment with `make typecheck`: `0 errors, 0 warnings, 0 informations`.

No implementation change or new concern arose from these assertions.

# Task 2 report — conservative true Answer tokens

Status: complete on the current branch. No worktree, push, merge, deployment, real network, or real LLM calls.
Commit: `5092678` (`feat(workflow): stream provable answer tokens`). Only the four source/test files below were staged.

## Scope and files

- `app/workflow/answer_stream.py`: statically proves one unconditional outer terminal marked LLM and stores a root-run policy with displayed fragment identity.
- `app/workflow/registry.py`: binds and resets the policy per root run, and clears displayed fragments if final Answer validation or another later run step fails.
- `app/workflow/nodes/llm_node.py`: uses provider `.stream()` only for the selected root LLM. It aggregates genuine chunks, waits for a second nonempty display text fragment before emitting deltas, preserves usage/callback/tenacity behavior, and resets text after a partial attempt fails.
- `tests/unit/workflow/test_answer_stream_policy.py`: covers static fallback cases, usage/empty chunks, two real fragments, invoke fallback, retry and failure resets, same-key child isolation, one callback trace, and overlapping root runs.

## RED → GREEN

The first RED command was:

`APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1 UV_CACHE_DIR=/private/tmp/p6-uv-cache TIKTOKEN_CACHE_DIR=/Users/gaorenjie/.cache/uv/archive-v0/GV5Rq18WZ6osBZFwmmdFl/llama_index/core/_static/tiktoken_cache uv run pytest -m unit tests/unit/workflow/test_answer_stream_policy.py -q`

After adding the importable policy stub, it failed with 6 expected behavior failures (source proof, genuine stream output, delta identity, retry reset, and final failure). An initial collection error before the stub was not treated as the meaningful RED result. One invalid `outputs.answer` fixture was corrected to a valid nonterminal Answer fallback, because its original missing output field caused a contract failure independent of streaming.

During self-review, a separate RED test showed that two streamed whitespace fragments followed by final Answer validation failure left visible text uncleared. The focused test failed for the missing `answer_reset`; the registry now clears it using the policy's recorded activation and attempt.

GREEN focused command: `uv run pytest -m unit tests/unit/workflow/test_answer_stream_policy.py tests/unit/workflow/nodes/test_llm_node.py tests/unit/workflow/nodes/test_llm_node_callbacks.py -q --tb=short` with the environment above → **65 passed**.

Final gates with the same environment:

- `uv run pytest -m unit -q --tb=short` → **3075 passed, 405 deselected** in 61.65 s.
- `make lint` → **All checks passed**.
- `make typecheck` → **0 errors, 0 warnings**.
- `git diff --check` → **clean**.

## Self-review and concerns

The selected path sends fragments only from `.stream()` iteration; callbacks remain tracing-only. The first nonempty fragment is held until a second arrives, so one complete provider chunk sends no delta. The same merged chunk response supplies `response` and usage metadata; Answer extraction still determines `RunResult.output.answer`. The root run ID and node key both must match, and the node must have no parent run. ContextVar tokens are paired across registry calls, including nested calls; overlapping root runs and a same-key child are tested. Public `execute_workflow` and `LLMNode.execute` signatures are unchanged.

Conservative policy may leave otherwise safe graphs on final-only delivery when they lack an explicit unconditional single path. This is intentional given the requirement to prove the source statically. Host-level `answer_final` projection belongs to the subsequent SSE task; this task emits engine `answer_delta`/`answer_reset` only.

## Review fix round 1 — custom OpenAI endpoint usage

Review-fix commit: `ad6f6d3` (`fix(workflow): retain usage in answer streams`). Only `app/workflow/nodes/llm_node.py` and `tests/unit/workflow/test_answer_stream_policy.py` were staged.

The independent review found that installed `ChatOpenAI` omits streamed usage by default for a custom `base_url`. The application's provider factory supplies such URLs. This would turn previously nonzero usage into zero after selecting `.stream()`. The fix passes the supported per-call `stream_usage=True` argument only when the injected client is a `ChatOpenAI` instance. Other injected model classes receive their original stream call with no provider-specific keyword arguments. There is still one provider request per attempt and the existing tenacity/callback config path is unchanged.

RED command (same offline environment as above): `uv run pytest -m unit tests/unit/workflow/test_answer_stream_policy.py::test_custom_base_url_openai_stream_requests_and_records_usage -q --tb=short` → **failed** with `KeyError: 'stream_options'` at the mocked HTTP request assertion. The `httpx.MockTransport` returns a usage SSE chunk only when that request option is present, so the test exercises the real installed `ChatOpenAI` request construction and response aggregation without network access.

GREEN focused command: `uv run pytest -m unit tests/unit/workflow/test_answer_stream_policy.py tests/unit/workflow/nodes/test_llm_node.py tests/unit/workflow/nodes/test_llm_node_callbacks.py -q --tb=short` → **70 passed**. The request has exactly `stream_options={"include_usage": true}` once; `RunResult.output.answer` remains `ab`; node execution log, recorder output and `NodeMeta.tokens` all have `{in:4,out:2,total:6}`; the completion callback receives those same numeric counters once. The event sink intentionally masks the `tokens` output key under the engine's existing secret redaction policy, so audit/recorder data is the suitable usage assertion.

Static proof coverage now explicitly includes multiple marked outlets, a positive multi-node serial path, unconditional fan-out and a conditional edge, in addition to the earlier unsafe topology cases. No production policy change was needed for these cases. Self-review confirms the provider-specific flag is restricted by runtime client type and does not alter arbitrary injected models. No real provider response or network behavior is claimed.

Final review-fix gates with the same offline environment: `uv run pytest -m unit -q --tb=short` → **3080 passed, 405 deselected** in 133.19 s; `make lint` → **All checks passed**; `make typecheck` → **0 errors, 0 warnings**. `git diff --check` was clean before staging.

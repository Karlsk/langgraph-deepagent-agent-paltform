### Task 5: Genuine Langfuse callback, span and usage correlation (TC-P3-05)

**Gate:** EXP-CALLBACK is CLOSED in `docs/changelog/workflow-reimp/p3-callback-exploration.md`, with three reproduced exit-0 scripts under `docs/changelog/workflow-reimp/evidence/p3-callback/`. It demonstrated SDK root `trace_context`, callback propagation, usage, threadpool/Send/child context isolation, and a concurrency-safe span handoff. Task 5 implements and tests that recipe in production code; the experiment is not a substitute for production TDD. Ordinary LangChain `metadata.trace_id` alone is not the SDK root trace ID; do not use shared `last_trace_id`.

**Files:** Modify `app/workflow/nodes/llm_node.py`, host `app/main.py`/`app/core/observability.py` only as experiment requires, and the private node-audit metadata path from Task 3. Test `tests/unit/workflow/nodes/test_llm_node_callbacks.py`, `tests/integration/workflow/test_p3_langfuse_offline.py` (offline exporter, fake LLM, no network).

**Interfaces:** Consume `NodeDeps.callbacks: list[Any] | None` and `RunContext.trace_id`; produce LLM `NodeMeta.span_id` and `NodeMeta.tokens={"in": int,"out": int,"total": int}` from actual response/SDK evidence, plus exported Langfuse spans carrying the persisted trace ID. The engine does not import `langfuse` or host packages; SDK setup stays in the host composition root.

- [ ] RED unit test proves each tenacity attempt preserves the parent LangChain callback manager/config and adds any distinct `NodeDeps.callbacks` by identity, including retries; `callbacks=None` is compatible. Test the actual response's `usage_metadata` mapping to `NodeMeta.tokens` and that persisted prompt/input content follows the existing audit redaction and truncation rules rather than bypassing them. Verify no shared mutable callback state leaks between concurrent runs.
- [ ] RED offline SDK test using the genuine Langfuse callback and in-memory/offline exporter verified by EXP-CALLBACK: execute fake LLM, inspect exporter span context/attributes for the trace ID, LLM child span ID and token counts, and assert the same identifiers in `workflow_runs`/`workflow_node_runs`. Include exporter failure/delay and disabled tracing; business run remains successful. Do not replace this test with a mock CallbackHandler or claim remote UI visibility.
- [ ] Implement the EXP-proven SDK root `trace_context` recipe at the host boundary and the callback's `on_chat_model_start` handoff after its superclass call. The exploratory handler accesses `self.runs[run_id].id`/`.trace_id` and sends them to a per-invocation mutable Probe in a `ContextVar`; a private `base.py` current-`NodeMeta` helper can receive the Probe without importing host packages. `on_llm_end` takes usage for the same callback run ID. The production adapter must feature-detect/protect against SDK `runs` internal changes and degrade to missing span metadata, not failed business execution. Preserve parent callback manager/config and add distinct `NodeDeps.callbacks` only; do not replace or duplicate upstream callbacks. Reset contexts on retries, exceptions and Send sibling completion. Avoid random `span_id`, stale globals and shared `last_trace_id`. Keep tenacity as retry owner.
- [ ] GREEN focused tests, `uv run pytest -m unit`, `make lint`, `make typecheck`; commit `feat(workflow): correlate llm spans with run audit`; independent review inspects exporter evidence and exact ID equality.

The callback call contract can be tested without guessing SDK internals:

```python
fake_client = RecordingChatModel(AIMessage(content="ok", usage_metadata={"input_tokens": 2, "output_tokens": 3, "total_tokens": 5}))
parent_callback = RecordingCallback()
callback = RecordingCallback()
node = LLMNode(key="llm", config=llm_config, inputs={"user_prompt": "hi"}, deps=NodeDeps(chat_model_factory=lambda _ref, _opts: fake_client, callbacks=[callback]))
RunnableLambda(lambda _: node.execute(pool)).invoke({}, config={"callbacks": [parent_callback]})
recorded_callbacks = callback_instances(fake_client.calls[0]["config"]["callbacks"])
assert parent_callback in recorded_callbacks
assert recorded_callbacks.count(callback) == 1
assert fake_client.calls[0]["messages"][0].content is not None

# For each tenacity attempt, merge the current parent RunnableConfig/manager
# with distinct deps.callbacks, retaining parent metadata and configurable.
# Pass the merged config to invoke; install/reset an invocation-local Probe
# around that call. Use the proven SDK recipe in the exploration record.
```

`RecordingChatModel` is a tiny local test double with `calls: list[dict]` and `invoke(self, messages, config=None)` that appends those arguments and returns the supplied `AIMessage`; `callback_instances` normalizes a list or parent callback manager to its handler list in the test. Neither makes a network call. After the written EXP-CALLBACK gate, add the SDK-specific exporter test using only its proven API. Run `uv run pytest -m unit tests/unit/workflow/nodes/test_llm_node_callbacks.py -q`, then `uv run pytest -m integration tests/integration/workflow/test_p3_langfuse_offline.py -q` with disabled network, then task-wide gates.

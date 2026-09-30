# Task 2 fix-round-1 re-review

Reviewed base `50926785425cd70ed4c37eb4df417131dc509ee1` → head `ad6f6d36781385f0c6c123b70b59e788657eb35e`. Read the task brief, original review, appended fix report, and supplied fix diff once. Inspected the current source and test context read-only; only this report was written.

## Original finding

- **Important — request usage on the selected streaming path: ADDRESSED.** `app/workflow/nodes/llm_node.py:264-266` passes the supported `stream_usage=True` per-call argument when the client is `ChatOpenAI`, including the host factory's custom-base-URL clients (`app/services/llm/llm_store.py:98-117`). Other injected model classes keep the previous `stream(messages, config=config)` call. The same single stream iterator and callback config remain in use, so the fix introduces no extra model request or retry path.
- The offline regression at `tests/unit/workflow/test_answer_stream_policy.py:302-376` constructs a real `ChatOpenAI` with a custom base URL and an `httpx.MockTransport`. Its mocked endpoint supplies usage only if the request contains `stream_options.include_usage`. Assertions check exactly one request, the option value, nonzero node execution-log tokens, recorder output and `NodeMeta.tokens`, and one completion callback carrying the same counts. It also checks the final Answer is `ab`. These assertions would fail on the original omission, as the implementer recorded in the RED run.

## New breakage and topology assertions

- **No new Critical or Important breakage found in the fix diff.** The provider-specific keyword is guarded by runtime client type; the streaming aggregation, reset, callback, and tenacity control flow is otherwise unchanged.
- The new static-proof cases at `tests/unit/workflow/test_answer_stream_policy.py:63-88` have correct expected values against `app/workflow/answer_stream.py:24-63`: two marked outlets return `None`; a single unconditional `prepare → reply` chain returns `reply`; fan-out and a conditional edge return `None`. The tests exercise the policy function directly, which is appropriate for these proof decisions.

## Out-of-scope observations and limits

- The new callback assertion uses a generic `BaseCallbackHandler`; it confirms LangChain callback usage metadata, not a live Langfuse export. Actual provider behavior beyond the mocked OpenAI-compatible response remains unverified.
- I accepted the reported focused **70 passed**, full unit **3080 passed**, lint and typecheck gates. I did not rerun suites because the named risk is directly covered by the offline request-boundary test and its reported RED/GREEN evidence.

**Overall verdict: APPROVED for the Task 2 review fix.** The original Important finding is addressed, with no new blocking finding in the scoped diff.

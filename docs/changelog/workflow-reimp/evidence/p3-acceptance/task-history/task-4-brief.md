### Task 4: One audited run per chat turn (TC-P3-03)

**Files:** Modify `app/services/agents/chatflow_graph.py`, `app/services/agents/workflow_bridge.py`, and only necessary context plumbing in `app/services/agents/runtime.py`; test `tests/unit/agents/test_workflow_bridge.py`, `tests/unit/agents/test_workflow_runtime.py`, `tests/integration/workflow/test_p3_chat_audit.py`. The focused task does not run or modify the existing live-service agent integration suites.

**Interfaces:** Keep existing public `build_chatflow_graph(workflow_id, checkpointer)` and `WorkflowAppRuntime` interfaces. The host bridge gains a private keyword-only context pathway so `registry.execute_workflow(..., run_ctx=RunContext(...))` receives `trigger="chat"`, `kind` from selected definition, `mode="release"`, session ID, current user identity and isolated `{"messages": ...}` payload. Existing `execute_host_workflow(workflow_id, payload)` calls retain default behavior.

- [ ] RED tests call two turns in the same session, asserting two distinct root `run_id`s, the same session ID, `trigger=chat`, exact turn inputs, and no stale context after a failed turn. Stream and nonstream paths must both reach this path; the wrapper's checkpointer `thread_id` is the session source and config metadata supplies the authenticated user. A nested chatflow child inherits session/owner and root trace.
- [ ] Implement context extraction at the wrapper/bridge seam; keep one new context per invocation and no module-global current-session variable. Pass the context into `_execute_current_workflow` without widening the engine's public signature. Avoid sharing the runtime/request DB `Session` with the workflow worker; the bridge only reads definitions with its own session and the recorder opens separate ones.
- [ ] GREEN focused tests, `uv run pytest -m unit`, `make lint`, `make typecheck`; commit `feat(workflow): audit each chatflow turn`; independent review confirms ownership propagation and both invoke modes.

Pin the chat seam with a test like this before changing the bridge:

```python
config = {"configurable": {"thread_id": "session-a"}, "metadata": {"user_id": 17, "username": "ada"}}
await graph.ainvoke({"messages": [HumanMessage(content="hello")]}, config=config)
await graph.ainvoke({"messages": [HumanMessage(content="next")]}, config=config)
assert [ctx.session_id for ctx in recorder.started_runs] == ["session-a", "session-a"]
assert len({ctx.run_id for ctx in recorder.started_runs}) == 2
assert all(ctx.trigger == "chat" and ctx.mode == "release" for ctx in recorder.started_runs)

# chatflow wrapper's async node receives RunnableConfig and reads thread_id/user metadata;
# execute_host_workflow(..., run_ctx=RunContext(run_id=uuid.uuid4().hex,
#     workflow_id=workflow_id, session_id=session_id, trigger="chat",
#     created_by=username)) runs in the worker. Registry replaces input_data
# with the normalized initial["input"] for this turn.
```

The second test invokes the existing `_stream` path with the same config and checks one additional run. Run `uv run pytest -m unit tests/unit/agents/test_workflow_bridge.py tests/unit/agents/test_workflow_runtime.py -q`, then the verified-DB `uv run pytest -m integration tests/integration/workflow/test_p3_chat_audit.py -q`, then task-wide gates.


**Controller dependency follow-up (TC-P3-02, discovered preparing Task5):** `_record_best_effort` currently accesses `action.__name__` only after an audit failure. A valid callable method implemented via `functools.partial` has no such attribute, so the error handler raises AttributeError and violates best-effort. Controller offline probe `_record_best_effort(partial(fail))` reproduced escaping AttributeError. Include the narrow safe diagnostic-name fallback in this task plus a regression exercising a structurally valid recorder callable through registry (or the helper and business result boundary). Keep exception payload suppression unchanged; no public interface change. This is existing P3 failure-isolation scope. Report and reviewer must cover it; no parallel writer or separate redundant full-suite cycle.

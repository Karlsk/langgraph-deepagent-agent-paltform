# Task 5 report — TC-P3-05

Status: implemented, self-reviewed and locally verified; independent review remains controller-owned.

Base: `17bee17245163deb6fa5f13d9ea9b163f615d974` (`workflow-reimp`).
Head: `a44edfe91f2b300369c3b2d59fde17d83f0b9a49` — `feat(workflow): correlate llm spans with run audit`.
Post-commit `git status --short` is empty. Commit output: `task-5-commit.log`.

## Final behavior and interfaces

- `app/workflow/_callbacks.py`: private `_invocation_config(callbacks) -> RunnableConfig` copies the current parent callback manager and preserves its parent_run_id, metadata, tags and configurable. Adds distinct injected callbacks by **identity**, including equal-valued distinct objects. Does not mutate the inherited manager. Used in registry invocation and every tenacity attempt; the registry overwrites only the child workflow's own recursion budget.
- `app/workflow/_audit.py`: private `_LLMInvocation` / `_LLM_INVOCATION` mutable probe per attempt, with callback_run_id, actual span_id and usage. `LLMNode._invoke_with_retry` owns set/reset in finally, clears stale metadata at each attempt, writes final attempt/span/tokens into the already invocation-private NodeMeta. Usage uses the actual AIMessage response, including tracing-disabled and SDK-fallback cases. Tenacity remains sole retry owner.
- `app/core/workflow_tracing.py`: host-only `WorkflowCallbackHandler` is the genuine SDK CallbackHandler subclass. After superclass `on_chat_model_start`, guarded feature detection reads the SDK's private `runs[run_id]` observation's id/trace_id and enriches only the active probe when trace agrees. `on_llm_end` takes usage for that callback run ID. Missing/incompatible SDK metadata degrades to absent span metadata; SDK observation calls use existing safe best-effort exception logging.
- Private host `_workflow_trace(workflow_id, run_ctx)` scopes the SDK observation around the **entire** registry call, including finish_run after the engine RunContext resets. It copies caller context, preserves explicit trace IDs, inherits an actual active SDK trace when none was supplied, otherwise creates a fresh UUID hex trace. `trace_context` carries the matching active parent span when possible. SDK enter/exit errors cannot replace the business result or exception.
- When a caller explicitly pins a different trace from an upstream chat callback, only this SDK adapter's incompatible observation parent is dropped at chain start; the LangChain manager and other handlers retain their parent. The caller's trace wins. Otherwise real upstream chat parentage remains intact. Offline tests cover both cases.
- `observability.py` configures the SDK's masking function **before** callback construction can create its shared resources. `_mask_workflow_observation` uses existing host `_sanitize` for exported input/output/metadata copies (500-character string cap); SDK dedicated `usage_details` remains numeric. Database sanitizer retains its existing input/output rules. Tests inspect **both** persistence destinations and prove original model messages remain unmodified.
- `main.py` injects the same module-global handler already used by AgentAppRuntime, avoiding two SDK handlers for chat-to-workflow execution. Host bridge scopes API/chat execution; nested registry calls inherit the root trace and callback parent chain.
- No RunRecorder/RunResult/NodeDeps/RunContext public signature changes, DSL changes, new VarPool metadata, new dependency, schema change, real LLM/network request, push, merge or deployment. SDK-private dependency is confined to the host adapter.

Changed files: `app/core/observability.py`, `app/core/workflow_tracing.py` (new), `app/main.py`, `app/services/agents/workflow_bridge.py`, `app/workflow/_audit.py`, `app/workflow/_callbacks.py` (new), `app/workflow/nodes/llm_node.py`, `app/workflow/registry.py`, `tests/unit/workflow/nodes/test_llm_node_callbacks.py` (new), `tests/unit/workflow/nodes/test_llm_node.py` (fake signature only), `tests/integration/workflow/test_p3_langfuse_offline.py` (new).

## Environment and evidence

All commands ran at repository root after:

```sh
source .superpowers/sdd/2026-09-25-workflow-p3-audit-run-tree/test-env.sh
```

This supplies APP_ENV=test, UV offline/cache/no-sync flags, tracing disabled by default and the verified disposable PostgreSQL `workflow_fix01_test`, user `workflow_test`, `127.0.0.1:15449`. PG commands used formal escalation. The existing pg_engine fixture checks both URL and actual database/user identity before its task-owned cleanup.

The offline SDK fixture explicitly enables tracing only inside its scope, uses fake credentials and in-memory exporter, denies Python socket connect/connect_ex/create_connection, replaces/restores SDK resource registry and OTel provider, and shuts down its own resources/provider. Real PostgreSQL connections are the explicitly guarded local C-driver database calls. SDK auth_check is locally stubbed; no remote auth, export or LLM calls occur. No dependency upgrade or repeat EXP-CALLBACK was performed.

Logs below are in this report's directory. Commands with redirected logs were followed by tail/cat, so the shell envelope exit code is that display command; pytest outcomes and summaries in the retained files are the authoritative test results.

1. RED unit: `uv run pytest -m unit tests/unit/workflow/nodes/test_llm_node_callbacks.py -q` → **4 failed**, all because actual model invocation received `config=None`; `task-5-red-unit.log`.
2. RED real SDK/PG: `uv run pytest -m integration tests/integration/workflow/test_p3_langfuse_offline.py -q` → **2 failed**: persisted span_id was None; persisted root trace differed from actual upstream SDK trace; `task-5-red-sdk.log`.
3. Initial GREEN SDK/PG → **2 passed in 4.91s**; `task-5-sdk-first-green.log`.
4. Resilience additions → **7 passed in 15.77s**; `task-5-sdk-resilience.log`: disabled tracing, exporter exception/delay, changed SDK internal observation shape and root observation setup failure do not alter successful business output.
5. Explicit-trace RED: `uv run pytest -m integration tests/integration/workflow/test_p3_langfuse_offline.py -k upstream -q` → **1 failed, 1 passed, 6 deselected**; `task-5-explicit-trace-red.log`. SDK `_get_parent_observation` used the upstream run mapping instead of the newly pinned root context. Host on_chain_start adapter now drops only a mismatched SDK parent.
6. Identity RED: same focused unit command → **2 failed, 6 passed**; `task-5-identity-red.log`. LangChain add_handler deduplicates using equality, so distinct equal-valued handler objects were lost. Copied manager handler lists now add by identity. Final focused GREEN → **8 passed in 0.87s**; `task-5-green-unit.log`.
7. First full gate: `uv run pytest -m unit` → **24 failed, 2627 passed, 244 deselected**; `task-5-full-unit-first.log`. Every failure was in the existing LLMNode module and traced to its FakeLLM.invoke accepting only messages, so the new real config keyword raised TypeError before intended behavior. Updated that test double's signature to accept config; no production fallback discards config. Focused old+new LLM tests then passed (45 at that point).
8. Final required full gate: `uv run pytest -m unit` → **2655 passed, 248 deselected in 54.27s**; `task-5-full-unit.log`.
9. `make lint` → **All checks passed!**; `task-5-lint.log`. Initial lint found a missing test constructor docstring; a later added equality method also needed its docstring; both fixed. `make typecheck` → **0 errors, 0 warnings, 0 informations**; `task-5-typecheck.log`. Initial typecheck's two implicit override warnings were fixed with @override; initial log retained.
10. Combined focused coverage:

```sh
uv run pytest -m 'unit or integration' tests/unit/workflow/nodes/test_llm_node.py tests/unit/workflow/nodes/test_llm_node_callbacks.py tests/integration/workflow/test_p3_langfuse_offline.py -q -s --cov=app.core.workflow_tracing --cov=app.workflow._callbacks --cov=app.workflow._audit --cov=app.workflow.nodes.llm_node --cov-report=term-missing
```

→ **60 passed in 20.54s**, new workflow_tracing / _callbacks / _audit **100%**, llm_node **97%**, combined **98%**; `task-5-sdk-coverage.log`. No auxiliary import-order failure occurred in this bounded command. The earlier Task 3 coverage failure remains an independent ledger item with unknown cause.

11. Final strengthened SDK/PG acceptance:

```sh
uv run pytest -m integration tests/integration/workflow/test_p3_langfuse_offline.py -q -s
```

→ **11 passed in 24.45s**, `task-5-sdk-final.log`. This final version additionally checks distinct Send iteration usage (2/3/5 versus 3/4/7), exact sanitized model-input-to-row equality, string truncation, and actual `sub` / `workflow_run` span ancestors. This catches sibling metadata swaps that equal token counts alone would miss. Rich JSON evidence in the log prints actual persisted run IDs, trace IDs, span IDs, tokens and exported usage, after the equality assertions.

12. `git diff --check` → no output. Final lint rerun after the strengthened test → clean. Final full-unit/typecheck preceded only integration-test assertion strengthening; production source was unchanged afterward.

## Acceptance / self-review

- Unit tests exercise callbacks=None, retries, parent metadata/configurable, manager parent_run_id, duplicate injected object identity and distinct equal objects. Meta usage comes from actual AIMessage.
- Genuine SDK integration exercises two simultaneous root/child trees, plus two roots with four simultaneous same-key Send instances using a barrier; all actual persisted rows have distinct correct real exported span IDs, matching root trace and per-instance usage. Parent/child lineage and original prompts versus sanitized persisted copies are asserted.
- Retry tests verify the node row carries the second attempt's real span, including exhaustion; the following successful run uses fresh trace/span/attempt values. Root, node and attempt contexts are restored. SDK callback identity is shared concurrently without using last_trace_id.
- Exporter delay blocks export only; the business run returns success while the exporter waits. Exporter exception, disabled tracing, SDK observation-shape fallback and observation setup failure preserve business output. Numeric DB usage is retained even without span metadata.
- Root SDK observation lifecycle is host-owned and does not depend on _RUN_CONTEXT after registry cleanup. Engine modules import no host or Langfuse package. No frozen interface expansion.
- Final private helper code self-reviewed for business-exception propagation, safe audit failure logging, fresh manager/probe instances, selected definition/payload behavior, SDK resource initialization order and context cleanup.

## Limitations

- This proves real SDK offline export and PostgreSQL equality, **not remote Langfuse platform/UI visibility**.
- The SDK `runs` mapping and observation id/trace_id remain private API dependencies, intentionally feature-detected and protected. Future SDK changes can reduce metadata to missing span IDs; usage remains response-derived. Upgrade must rerun the offline acceptance.
- Offline fake model is intentionally not a recognized provider model, so SDK model-name warnings may appear. No real model price/cost integration is claimed.
- The mask covers SDK persisted input/output/metadata copies and DB audit payloads; this report does not claim SDK debug logs, unrelated SDK attributes, or arbitrary custom exporters implement universal secret scrubbing.
- Loop logical iteration audit labels remain Task 7; this task proves per-invocation identity under Send without claiming that later milestone.

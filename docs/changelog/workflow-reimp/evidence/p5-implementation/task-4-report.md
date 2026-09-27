# Task 4 — Deterministic Chat Answer

Status: DONE. Implements TC-P5-04 within the approved Task 4 scope, plus the controller-approved minimal migration of five existing test fixtures.

## Implementation

- `outputs_contract.py`: frozen `extract_answer(defn, pool_snapshot) -> str`; declared `outputs.answer` wins absolutely. Missing, non-string, or whitespace-only selected text fails without falling back. Original valid text is preserved. Private ContextVar collector assigns monotonic sequence under a lock, retains only the last completion, and produces a detached snapshot.
- `graph_builder.py`: private runnable wrapper records marked LLM `response` / react `result` immediately after the frozen BaseNode runnable successfully returns. Applied to ordinary nodes, serial-loop body nodes and parallel Send body nodes. BaseNode and public signatures remain unchanged.
- `registry.py`: per-run collector established/reset in finally (including nested task isolation); original declared chat outputs validated before normalized `answer` is appended. Extraction failure sets failed status before `finish_run`.
- `validation.py`: save-time missing outlet and invalid field/type/marker diagnostics with exact DSL paths and `ANSWER_OUTLET_INVALID` registration.
- Host chatflow changes are outside Task 4; downstream host work must consume only `RunResult.output.answer`.

## TDD evidence

Every command used the provided offline environment:

```sh
APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1 UV_CACHE_DIR=/private/tmp/p5-uv-cache TIKTOKEN_CACHE_DIR=/Users/gaorenjie/.cache/uv/archive-v0/GV5Rq18WZ6osBZFwmmdFl/llama_index/core/_static/tiktoken_cache
```

RED: `uv run pytest -m unit tests/unit/workflow/test_chat_answer.py -q` before production changes: **18 failed, 3 passed**. Failures exposed absent extractor, missing save diagnostics, missing normalized Answer, and successful status on invalid last candidates. Log: `/private/tmp/p5-t4-red.log`.

During GREEN, corrected test path comparison to the existing `ValidationIssue.path` tuple representation. First focused GREEN: **21 passed**. Added explicit cleanup, missing designated text, and other-required-chat-output regression cases: final focused **24 passed in 2.79s**.

Focused migrated regressions command:

```sh
uv run pytest -m unit tests/unit/workflow/test_chat_answer.py tests/unit/workflow/test_chat_state.py tests/unit/workflow/test_api_tasks.py tests/unit/workflow/test_api_execute_split.py tests/unit/workflow/test_api.py::test_save_workflow_dangling_edge_is_rejected_before_persistence tests/unit/workflow/test_validation.py::TestCheckStructure::test_memory_on_chat_allowed -q
```

Result: **58 passed in 4.01s**, no warnings.

## Full gates

Initial `uv run pytest -m unit`: **5 failed, 2915 passed, 379 deselected**. All failures were prior chat fixtures lacking the newly mandatory outlet. Reported scope conflict to the controller BEFORE changing the five files; controller explicitly authorized minimal fixture migrations. Changes:

- `test_api.py`: mark existing LLM; retain exact dangling-edge diagnostic assertion.
- `test_api_tasks.py` / `test_api_execute_split.py`: rename probe's declared/projected response to answer; retain 409 kind split and compatibility header checks.
- `test_chat_state.py`: same local probe now explicitly projects query as answer; retains verbatim query assertion and all other existing history tests.
- `test_validation.py`: memory-enabled valid-chat fixture marks its existing LLM.

Final full gate with coverage:

```sh
uv run pytest -m unit --cov=app.workflow.graph_builder --cov=app.workflow.registry --cov=app.workflow.outputs_contract --cov=app.workflow.validation --cov-report=xml:/private/tmp/p5-t4-coverage.xml
```

**2923 passed, 379 deselected in 76.40s**. Log: `/private/tmp/p5-t4-unit-green.log`. Coverage instrumentation exposed **371 ResourceWarnings for unclosed SQLite database connections across the wider suite**; no test failures. Do not describe this full output as pristine.

Coverage measured by intersecting added production executable line numbers in `git diff --unified=0` with coverage XML: **64/64 = 100%**. Module executable-line coverage: outputs_contract 88/88; graph_builder 411/423; registry 295/297; validation 618/633.

- `make lint`: **All checks passed!** (initial iteration caught test helper docstrings; fixed).
- `make typecheck`: **0 errors, 0 warnings, 0 informations**.
- `git diff --check`: clean.

## Files

Production: `app/workflow/{graph_builder,outputs_contract,registry,validation}.py`.
New tests: `tests/unit/workflow/test_chat_answer.py`.
Authorized legacy fixture migration: `tests/unit/workflow/{test_api,test_api_tasks,test_api_execute_split,test_chat_state,test_validation}.py`.

## Self-review and limits

Reviewed complete diff and scoped fixture changes. No frozen BaseNode template, public model/signature, node type, task output behavior, or VarPool reference namespace changes. Collector uses completed invocation updates rather than final graph node channels or sanitized audit logs; repeated and parallel executions share only their own run's lock-protected collector. Runtime checks preserve other declared chat outputs and finish failed audits consistently. Failed initial payloads also reach finally reset without audit creation. No real network/LLM in new tests; no worktree, push, merge or deploy.

No implementation correctness concern identified. The SQLite warning allocation owners were not established by the coverage log; the earlier attribution outside Task 4 was unsupported and is withdrawn. Timing-controlled local fake nodes are used for completion-order coverage, with a barrier for concurrent run isolation. P5 integration/host/publish work remains for later tasks and is not represented as complete here.

Commit: `a55826d feat(workflow): collect deterministic chat answers`. Git staging/commit required the normal sandbox write escalation; both were approved and completed. Post-commit working tree is clean; report remains in the ignored local SDD delivery directory.


## Review follow-up — deterministic orchestration and nested restoration

Addressed the three Minor evidence findings from `task-4-review.md`; this follow-up changes only `tests/unit/workflow/test_chat_answer.py`.

- Removed all timing-based delays from the fake node. Per-test Events gate each intended `(node key, iteration index)` invocation until the previous *real collector write* finishes. The observing wrapper calls the original collector method first; compiled graph execution and BaseNode behavior remain real. Thus parallel branch order and reversed parallel-loop completion order do not depend on worker speed.
- Added two real chat-parent/task-child registry cases (child success/failure). Tests compare parent/child collector identities, verify the parent's existing candidate survives nested execution unchanged, verify the child audit status, then ensure the next parent completion produces the final reply. In the failure case only, a test-only wrapper catches the real `NestedWorkflowError` to let the parent proceed; production failure propagation is unchanged.
- Corrected the report's unsupported claim that the SQLite warnings were outside Task 4. Emission sites during GC did not attribute the allocation owner; no pre-existing-source claim is made.

Verification uses the same offline environment recorded above:

```sh
uv run pytest -m unit tests/unit/workflow/test_chat_answer.py -q
# 26 passed in 3.05s; no warnings
uv run pytest -m unit
# 2925 passed, 379 deselected in 57.42s; ZERO reported warnings, without coverage
make lint
# All checks passed!
make typecheck
# 0 errors, 0 warnings, 0 informations
```

Logs: `/private/tmp/p5-t4-review-focused.log`, `/private/tmp/p5-t4-review-unit.log`.

The previous 371 SQLite ResourceWarnings **did not recur** in the requested standard full-suite run. This difference alone does not establish coverage as the cause or establish an allocation owner. No unrelated database changes or further allocation tracing were made because the warnings did not reproduce in this check. Self-review confirms the follow-up is test-only; event waits have bounded five-second failure timeouts and do not replace native parallel scheduling or simulate results. `git diff --check` passes.

Review follow-up commit: `f3b0d41 test(workflow): synchronize answer completion regressions`. Post-commit working tree clean.

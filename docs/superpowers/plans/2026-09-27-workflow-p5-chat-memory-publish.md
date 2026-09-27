# Workflow P5 Chat, Task and Publish Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete TC-P5-01..07 so task runs validate typed I/O, chat sessions use explicit memory and Answer, and publishing pins immutable workflow versions.

**Architecture:** Keep `workflow_version` as the sole snapshot/version source and the current definition tables as the editable view. Add a pure field contract layer, kind-specific registry execution, conservative publish analysis, one atomic publish store path, and an AgentApp version pin consumed by the chat wrapper. Existing public signatures remain unchanged.

**Tech Stack:** Python 3.13, FastAPI, Pydantic v2, SQLModel/SQLAlchemy, Alembic, LangGraph, pytest, Ruff, Pyright.

**Spec:** [Spec-P5](../../changelog/workflow-reimp/spec-p5-chat-memory-endpoints-publish.md) · [approved design](../specs/2026-09-27-workflow-p5-design.md) · [CONTRACT-v2](../../changelog/workflow-reimp/CONTRACT-v2.md) · [progress](../../changelog/workflow-reimp/p5-progress.md).

## Global Constraints

- Authority: `CONTRACT-v2.md > spec-p5 > this plan`; preserve frozen §4 signatures, `RunResult` fields, §4.7 BaseNode runnable template, and P1–P4 behavior.
- Scope is TC-P5-01..07 only; no P6 streaming, node memory, frontend work, P8 dispatch business counting, real network or real LLM tests.
- `app/workflow/` does not import `app.core.*` except the existing §2.1 composition roots. Keep all imports at file top, async DB access through existing host adapters, structlog lowercase events, auth and independent rate limits on routes.
- Every DB PUT creates a new immutable draft snapshot; publish creates a new immutable published snapshot atomically. Only no intervening PUT permits `no_change=true`.
- AgentApp workflow pin is `(workflow_id, workflow_version, body_hash)`; workflow App publish and workflow PUT/publish coordinate on the same ID lock. Chat runtime reads the pinned snapshot and child closure; task API reads current definition.
- Chat runtime payload is exactly `{query: str, history: list[{role,content}]}`. `validate_inputs` stays task-only. History contains prior user/assistant messages; query and Answer require text with `strip()` nonempty, while preserving the original string.
- Publish must prove all required task outputs, all declared required chat outputs, and chat Answer on every possible successful path; unresolved topology means reject.
- Use TDD (RED → GREEN → REFACTOR). **After each task** run `uv run pytest -m unit`, `make lint`, `make typecheck`, then conventional commit. New-code coverage ≥80%; final isolated PostgreSQL workflow integration required.
- User chose direct work on branch `workflow-reimp` and sequential fresh implementer/reviewer subagents. No worktree, merge, push, deploy, real target reset or history deletion.

## Review Focus

These five failure classes have explicit tests in the owning tasks below:

1. A task DSL input named `input` receives `{"input": value}`: preserve it as the declared key; never unwrap a transport envelope (Task 2).
2. A user history message contains a newline and `assistant:`: `history_text` escapes it inside one user line (Task 3).
3. A chat declares required `citation` in addition to `answer`: a path missing citation cannot publish (Task 5).
4. An App is republished to a different version with identical body content: runtime cache identity changes (Task 7).
5. App publish races with workflow PUT/publish: pin selection is linearized under the shared workflow ID lock (Task 7).

## File Responsibilities and Task Order

| Responsibility | Files | Tasks |
| --- | --- | --- |
| Field validation and task input normalization | `app/workflow/outputs_contract.py` (new), `graph_builder.py` | 1 |
| Task execution/result audit and HTTP split | `registry.py`, `api.py`, `app/core/config.py` | 2 |
| Chat private payload, catalog/reference, initial state | `graph_builder.py`, `catalog.py`, `validation.py` | 3 |
| Answer collection and save validation | `graph_builder.py`, `registry.py`, `outputs_contract.py`, `validation.py` | 4 |
| Publish path guarantee and pinned dependency gate | `validation.py`, `topology.py` only if shared facts need extending | 5 |
| Atomic publish, version list and routes | `store.py`, `api.py`, `app/core/config.py` | 6 |
| App pin model/migration, publish, historical bridge and cache | `app/models/agent_assets.py`, `alembic/versions/*`, `app/services/agents/{agent_apps_service,workflow_bridge,runtime}.py` | 7 |
| Session wrapper query/history/Answer | `app/services/agents/chatflow_graph.py`, workflow bridge | 8 |
| Cross-path integration and acceptance evidence | `tests/integration/workflow/`, `tests/integration/agents/`, P5 docs/report | 9 |

Tasks are sequential because each task consumes the preceding task's stable interface. Each task receives an independent implementation and two-verdict review (contract compliance and code quality); no parallel write agents.

---

### Task 1: Typed Field Contracts and Task Input Normalization (TC-P5-01)

**Files:** Create `app/workflow/outputs_contract.py`, `tests/unit/workflow/test_outputs_contract.py`; modify `app/workflow/graph_builder.py`, `tests/unit/workflow/test_graph_builder.py`.

**Interfaces:** Produce frozen `FieldError`, `validate_inputs(defn,payload)->list[FieldError]`, `validate_outputs(defn,output)->list[FieldError]`, and private `_normalize_task_inputs(defn,payload)->dict[str,Any]` in `outputs_contract.py`. `build_initial_state` calls the private normalizer for task; later tasks reuse both public checks.

- [ ] **Step 1: Write RED tests.** Assert required+default still fails when missing; optional default is deep-copied; extra/nested object keys and wrong scalar/list/object types yield sorted field errors; bool is not int/float and int may be float. Assert both public validators leave input dictionaries unchanged; `build_initial_state` uses the same task rules.
- [ ] **Step 2: Confirm RED.** Run `uv run pytest -m unit tests/unit/workflow/test_outputs_contract.py tests/unit/workflow/test_graph_builder.py -q`; expect new behavior tests to fail for the missing module/current loose validator.
- [ ] **Step 3: Implement minimally.** Add the frozen public types/functions and one private recursive field checker/normalizer. Keep `json` black-box and `object.fields` recursive; leave task output projection in the existing compiler.
- [ ] **Step 4: Confirm GREEN and project gates.** Run the targeted command, then `uv run pytest -m unit`, `make lint`, `make typecheck`; all pass.
- [ ] **Step 5: Commit.** `git add` only Task 1 files and commit `feat(workflow): validate task field contracts`.

### Task 2: Task Run Finalization and API Split (TC-P5-01/02)

**Files:** Modify `app/workflow/registry.py`, `app/workflow/api.py`, `app/core/config.py`; create `tests/unit/workflow/test_api_tasks.py`, `tests/unit/workflow/test_api_execute_split.py`; extend `tests/unit/workflow/test_registry_recorder.py`.

**Interfaces:** Consume Task 1 validators and `_normalize_task_inputs`. Produce private host task execution service shared by `/tasks` and `/execute`; keep `WorkflowRegistry.execute_workflow` and `RunResult` public signatures unchanged.

- [ ] **Step 1: Write RED tests.** `test_task_input_field_errors_do_not_start_run` checks 422 `data.metadata.issues` without submitted secret values; `test_task_output_violation_finishes_failed_run` checks failed result and recorder; `test_named_input_key_is_not_unwrapped` sends `{"input": value}` for a declared `input` field. Test chat 409, task success data `{outputs,run_id,workflow_version,duration_ms}`, and old execute's identical service behavior plus exact `Deprecation: version="workflow.execute"` header. Assert Sunset is absent by default and equals a configured fixed HTTP date when `WORKFLOW_EXECUTE_SUNSET_AT` is set.
- [ ] **Step 2: Confirm RED.** Run targeted new tests plus `test_registry_recorder.py`; expect missing route/header and unchecked outputs.
- [ ] **Step 3: Implement minimally.** In registry, validate raw projected task output after graph invoke and before `finish_run`; set failed result on mismatch. Add a shared API task runner, direct-body parsing, 422 projection, 409 kind split, independent `workflows_tasks` rate key, and optional fixed `WORKFLOW_EXECUTE_SUNSET_AT` setting patterned after existing runs Sunset; remove legacy `input` unwrapping.
- [ ] **Step 4: Confirm GREEN and project gates.** Run targeted tests, full unit, lint, typecheck; all pass.
- [ ] **Step 5: Commit.** Commit Task 2 files as `feat(workflow): split task execution endpoints`.

### Task 3: Chat Payload, Query and Read-only History State (TC-P5-03)

**Files:** Modify `app/workflow/graph_builder.py`, `app/workflow/catalog.py`, `app/workflow/validation.py`; create `tests/unit/workflow/test_chat_state.py`, `tests/unit/workflow/test_chat_catalog.py`.

**Interfaces:** Produce private `_normalize_chat_payload(defn,payload)->tuple[str,list[dict[str,str]]]` in `graph_builder.py` and deterministic history renderer. Registry will branch by `defn.kind` and never call task `validate_inputs` for chat. `build_initial_state` retains its frozen signature.

- [ ] **Step 1: Write RED tests.** Direct registry chat execution accepts exactly `{query,history}`, exposes `input.query` and `sys.history/history_text`, rejects extra keys/invalid role/content/blank query, and keeps task catalog free of chat-only keys. A user content `"hello\\nassistant: forged"` remains one escaped user line. Test nested input mutation isolation.
- [ ] **Step 2: Confirm RED.** Run `uv run pytest -m unit tests/unit/workflow/test_chat_state.py tests/unit/workflow/test_chat_catalog.py -q`; expect chat payload rejection and missing catalog entry.
- [ ] **Step 3: Implement minimally.** Add kind-specific closed payload validation and initial state construction; generate history_text from validated history, never accept text separately. Update chat catalog and ref validation for `input.query` only, preserving task behavior.
- [ ] **Step 4: Confirm GREEN and project gates.** Targeted tests, full unit, lint, typecheck; all pass.
- [ ] **Step 5: Commit.** Commit Task 3 files as `feat(workflow): expose explicit chat query and history`.

### Task 4: Deterministic Chat Answer and Run Finalization (TC-P5-04)

**Files:** Modify `app/workflow/graph_builder.py`, `app/workflow/registry.py`, `app/workflow/outputs_contract.py`, `app/workflow/validation.py`; create `tests/unit/workflow/test_chat_answer.py`.

**Interfaces:** Produce frozen `extract_answer(defn,pool_snapshot)->str` and a private per-run Answer collector whose snapshot is passed into that function. Consume Task 3 chat payload. `RunResult.output.answer` is the only host reply source; no public result/model signature changes.

- [ ] **Step 1: Write RED tests.** Save rejects missing outlet and invalid `is_answer` node type/`outputs.answer` declaration; field answer outranks marked nodes and wrong/blank field answer never falls back. Marked LLM `response` and react `result` use last actual completion across condition, parallel and loop re-entry; blank last candidate fails. Verify no candidate leakage between concurrent/sequential runs and failed audit status.
- [ ] **Step 2: Confirm RED.** Run `uv run pytest -m unit tests/unit/workflow/test_chat_answer.py -q`; expect missing checks/extractor/collection behavior.
- [ ] **Step 3: Implement minimally.** Wrap compiled runnables privately without altering BaseNode's frozen template. Record marked-node completions in a run-local thread-safe collector; use `extract_answer` before `finish_run`. Check declared chat outputs before adding normalized `answer`; reject non-string or whitespace-only reply while preserving original text. Clean collector in finally.
- [ ] **Step 4: Confirm GREEN and project gates.** Targeted tests, full unit, lint, typecheck; all pass.
- [ ] **Step 5: Commit.** Commit Task 4 files as `feat(workflow): collect deterministic chat answers`.

### Task 5: Conservative Publish Gate (TC-P5-05)

**Files:** Modify `app/workflow/validation.py` and `app/workflow/topology.py` only if a reusable fact is missing; create `tests/unit/workflow/test_publish_gate.py`.

**Interfaces:** Implement frozen `check_publish_gate(defn,ctx)->list[ValidationIssue]`. Consume P4 normalized pinned snapshot facts and existing topology analysis; no DB access in validation.

- [ ] **Step 1: Write RED tests.** A valid linear task/chat flow passes. A conditional success path missing an output, a parallel join with missing contribution, loop zero-round/exit path, and unprovable dispatch exit fail with located issues. A chat with required `answer` plus `citation` missing on one path gets `PUBLISH_OUTPUTS_INCOMPLETE`. Pinned draft child fails, while pinned old published child passes even when its current definition is draft.
- [ ] **Step 2: Confirm RED.** Run `uv run pytest -m unit tests/unit/workflow/test_publish_gate.py -q`; expect placeholder gate to let bad cases pass.
- [ ] **Step 3: Implement minimally.** Reuse shared topology guarantee facts and selected-version context. For each reachable success exit, compute nodes guaranteed to finish before that exit: intersect mutually exclusive alternatives, require all activated fan-out arms at a proven join, and treat loop body as absent on a zero-round path; if a cycle exit cannot be proven, reject. Compare V-23 provider and marked Answer nodes against those sets; emit `PUBLISH_OUTPUTS_INCOMPLETE`, `ANSWER_OUTLET_MISSING`, `PUBLISH_DEP_NOT_PUBLISHED` with DSL field/node/edge paths.
- [ ] **Step 4: Confirm GREEN and project gates.** Targeted tests, full unit, lint, typecheck; all pass.
- [ ] **Step 5: Commit.** Commit Task 5 files as `feat(workflow): gate publish on guaranteed outputs`.

### Task 6: Atomic Workflow Publish and Versions API (TC-P5-05/07)

**Files:** Modify `app/workflow/store.py`, `app/workflow/api.py`, `app/core/config.py`; create `tests/unit/workflow/test_api_publish.py`, `tests/unit/workflow/test_api_versions.py`; extend `tests/integration/workflow/test_version_pinning.py`.

**Interfaces:** Produce private store `_publish_definition_committed(session,workflow_id,comment)->_PublishResult` where result has `definition: WorkflowDefinition`, `version: int`, `published_at: datetime`, `no_change: bool`, `warning: str | None`. Keep public store signatures unchanged. Historical snapshot read uses existing `_load_version_definition` with identity/hash/status validation.

- [ ] **Step 1: Write RED tests.** PUT forces a fresh draft despite client status or identical body. Publish creates a new published version atomically; repeat without PUT returns exact old version/time and no_change without DB/mirror write; identical-body PUT then publish creates new version. Test rollback, concurrent PUT/publish version ordering, issue 422, bad historical snapshot fail-fast, versions desc stable pagination/status and 0/101 pageSize rejection.
- [ ] **Step 2: Confirm RED.** Run targeted unit/integration tests; expect publish/versions routes absent and PUT status mismatch.
- [ ] **Step 3: Implement minimally.** Force `status=draft` inside DB save before body/hash rendering, regardless of client status. Under the existing shared ID lock/transaction: load current truth, build Phase.publish context, validate, allocate max+1, upsert definition plus immutable snapshot and references, commit once, then best-effort registry/mirror refresh. Do not chain the public independently committing snapshot helper. Add admin publish and authenticated versions routes with distinct rate-limit keys and standard envelope.
- [ ] **Step 4: Confirm GREEN and project gates.** Targeted tests, full unit, lint, typecheck; all pass.
- [ ] **Step 5: Commit.** Commit Task 6 files as `feat(workflow): publish atomic workflow snapshots`.

### Task 7: AgentApp Published Version Pin and Cache Identity (TC-P5-05)

**Files:** Modify `app/models/agent_assets.py`, `app/services/agents/agent_apps_service.py`, `app/services/agents/workflow_bridge.py`, `app/services/agents/runtime.py`; create data-preserving `alembic/versions/w9e5c1a7f3d4_agent_app_workflow_version.py` with `down_revision="v8d4b0f5c3e2"`; extend `tests/unit/agents/test_publish_workflow_app.py`, `test_workflow_bridge.py`, `test_workflow_runtime.py`.

**Interfaces:** Produce `AgentApp.workflow_version: int | None` and a private host entry `execute_pinned_host_workflow(workflow_id,version,payload,*,run_ctx=None)->RunResult`; Task 8 consumes it. Keep `execute_host_workflow` current-definition behavior for task callers.

- [ ] **Step 1: Write RED tests.** App publish pins latest valid published chat snapshot under the same workflow ID lock as PUT/publish; simultaneous operations yield a pin equal to a serial order. Existing published workflow App with null pin fails closed; deleted workflow ID fails closed. After same-content new-version republish, `published_hash` and runtime cache key change; a previous App keeps its old version and deepagents fingerprint remains unchanged.
- [ ] **Step 2: Confirm RED.** Run targeted agent unit tests; expect missing model column/pin and current-definition execution.
- [ ] **Step 3: Implement minimally.** Add nullable `agent_app.workflow_version INT` column/migration (no backfill or unrelated table change). The P4 `_workflow_lock` rejects pending writes and expires session objects: enter it from a clean host Session, reload the App under the lock, select and commit pin there. Fingerprint from workflow ID/version/snapshot body_hash, load pinned root plus child closure via existing P4 loader, and include pin identity in workflow runtime cache. Do not change deepagents behavior.
- [ ] **Step 4: Confirm GREEN and project gates.** Targeted tests, full unit, lint, typecheck; all pass.
- [ ] **Step 5: Commit.** Commit Task 7 files as `feat(agents): pin workflow apps to published snapshots`.

### Task 8: Chatflow Session Wrapper and Explicit Memory (TC-P5-03/04)

**Files:** Modify `app/services/agents/chatflow_graph.py`, `app/services/agents/runtime.py` only for pinned graph construction; create `tests/unit/agents/test_chatflow_memory.py`, `tests/unit/agents/test_chatflow_answer.py`; extend `tests/integration/agents/test_chat_flow.py`.

**Interfaces:** Consume Task 7 `execute_pinned_host_workflow` and Tasks 3–4 query/Answer contract. Extend existing `build_chatflow_graph(workflow_id,checkpointer)` with optional keyword `workflow_version: int | None = None`; runtime always supplies the pin and the wrapper fails closed if absent. It reads memory from that exact root snapshot and uses only `RunResult.output.answer` for the outgoing AIMessage.

- [ ] **Step 1: Write RED tests.** disabled → no prior history; window=6 → last six user/assistant messages; full → all prior messages; current message excluded and retained session transcript unchanged. Node prompt without explicit history reference stays history-free. Reject non-string/multimodal last HumanMessage. After a draft edit or workflow republish the old App retains its pinned behavior; App republish upgrades. Verify exactly one AIMessage from `output.answer`, never fallback JSON/tail AIMessage.
- [ ] **Step 2: Confirm RED.** Run the new agent unit tests and chat integration test; expect current wrapper to replay `messages` and guess response.
- [ ] **Step 3: Implement minimally.** Replace whole-message forwarding with validated private `{query,history}` from the pinned root's memory configuration. Bind the pin in the wrapper, call pinned bridge, remove `extract_reply` guessing, and preserve existing checkpointer/session/audit context.
- [ ] **Step 4: Confirm GREEN and project gates.** Targeted tests, full unit, lint, typecheck; all pass.
- [ ] **Step 5: Commit.** Commit Task 8 files as `feat(agents): run pinned chatflows with explicit memory`.

### Task 9: Cross-Path Regression, Evidence and Documentation Closure (TC-P5-01..07)

**Files:** Create `tests/integration/workflow/test_task_no_memory.py`; extend `tests/integration/workflow/test_version_pinning.py`, `tests/integration/agents/test_chat_flow.py`; update `docs/changelog/workflow-reimp/p5-progress.md` with durable test evidence. Formal acceptance report and final spec/README status are handled after the execution phase.

**Interfaces:** Consume all Tasks 1–8. No new public interface.

- [ ] **Step 1: Write RED cross-path tests.** Two sequential task runs with identical input/hardcoded fake node output never share VarPool output; old run replays its snapshot after PUT/publish; old App remains pinned after workflow republish; new App pin uses the new version; audit status and version match task/chat failures and successes.
- [ ] **Step 2: Confirm RED where coverage is new.** Run focused integration tests against an isolated PostgreSQL target; if a test already passes on the completed code, record it as regression coverage instead of forcing a fake RED.
- [ ] **Step 3: Close gaps and evidence.** Fix only failures found in owned cross-path behavior and persist commands/results in the task report and progress record. Do not claim formal acceptance or close the spec here.
- [ ] **Step 4: Final gates.** Run `uv run pytest -m unit`, `uv run pytest -m integration tests/integration/workflow tests/integration/agents`, `make lint`, `make typecheck`; verify coverage ≥80%, no real network/LLM, and report any environment-only gap separately.
- [ ] **Step 5: Commit regression evidence.** Conventional-commit Task 9 tests and evidence as `test(workflow): cover P5 cross-path behavior`. Do not merge, push or deploy.

## Execution Handoff

Use the user-selected subagent-driven method on the current branch. Before dispatch, create the plan ledger and baseline; per task hand the extracted task brief, approved spec/design, prior interfaces and evidence path to one fresh implementer, then send its diff/report to a fresh two-verdict reviewer. Apply the skill's scoped fix/re-review loop; do not silently accept unresolved Important findings.

After Task 9, have a fresh whole-change code reviewer assess all P5 diffs and resolve Important findings. **Persist ledger/test/review evidence before any temporary workspace cleanup**, then invoke `rdp-verification` for formal acceptance at that exact code snapshot. Once accepted, update Spec-P5 DoD and README accurately, link the report from progress, and conventional-commit documentation closure. If verification fails, fix and re-review the affected code, then reverify. Only after this handoff consider branch-delivery options. No merge/push/deploy is implied by this plan.

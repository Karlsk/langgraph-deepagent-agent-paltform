### Spec Compliance

- ❌ Issues found: Task 4 meets its main route/snapshot requirements but drops a known business terminal status in its host-delivery exception path (`app/workflow/api.py:907–911`), contrary to CONTRACT-v2 §4.16 and spec-p6-01b-sse §2.2.
- ✅ Scope matches the brief and controller-approved packaging extension: preparation/execution split, both routes, two limiter settings, both new test files, Docker cache extra and deployment documentation are present. Public registry/EventSink/NodeDeps/RunRecorder/RunContext signatures are untouched.
- ⚠️ Whole-feature acceptance, real Valkey behavior and Docker build/deployment are outside this task. Task 3's accepted immutable-frame/uncertain-ack contract is reused, not re-reviewed; no build/deployment success is inferred.

### Strengths

- `app/services/agents/workflow_bridge.py:131–155`: preparation selects the current definition and pinned closure before releasing the same-ID lock; execution binds that selected tree and performs one registry invocation without a DB session. The focused dependency checks confirm deep copies and ContextVar reset (`app/workflow/registry.py:561–585`) and PostgreSQL rollback/unlock/connection release (`app/workflow/store.py:190–206`).
- `app/workflow/api.py:926–976`: input/kind/lookup failures and strict cache initialization precede detached pump creation and StreamingResponse. Pump references are retained; the transport only consumes events. `tests/integration/workflow/test_p6_task_stream.py:71–131` exercises competing root/child PUT and disconnect before any live iteration, with persisted run/replay assertions.
- `app/workflow/api.py:979–1010`: replay enforces creator/admin plus matching workflow, maps missing/unauthorized to 404 and unavailable storage to 503, validates nonnegative cursor, and returns the exact six-field payload. Independent limiter keys appear at `app/core/config.py:318–319` and their isolation is tested at `tests/unit/workflow/test_api_task_stream.py:194`.
- `app/workflow/api.py:894–903`: task_result uses full RunResult output, while the accepted bridge applies audit sanitation only to engine node payloads (`app/services/agents/stream_bridge.py:211–217`). The 12,000-character comparison against ordinary /tasks is explicit (`tests/unit/workflow/test_api_task_stream.py:204–216`).
- `deploy/Dockerfile.backend:46–50` adds only the existing cache extra to both frozen syncs; `docs/docker.md:23` explains initialized shared Valkey. No lock/version drift or unrelated cache migration appears.

### Issues

#### Critical (Must Fix)

- None.

#### Important (Should Fix)

- **I1 — Preserve known workflow_status when host delivery fails.** `app/workflow/api.py:907–911`: the catch handles both execution and publication/finalization errors, but always finishes with `{type: done, status: failed}`. If the worker has already returned a successful (or failed) RunResult and `bridge.publish` raises, the root business state is known and must remain in `done.workflow_status`. The current fallback makes that state indistinguishable from a run that never started. Focused fault injection returned a successful RunResult and raised from the task_result publication; the actual pump emitted `error` followed by `{'type': 'done', 'status': 'failed'}` with no workflow_status. Track the known result status independently of delivery, include it in fallback done when available, and add a regression test for post-result publication failure (plus pre-result failure omission). Preserve the accepted uncertain-ack behavior: ordinary cache faults do not raise, and an uncertain final acknowledgment must not cause a second terminal frame or rerun.

#### Minor (Nice to Have)

- None.

### Evidence and focused checks

- Read the supplied diff once. The tool truncated only the Docker hunk; recovered that missing hunk from the package. No changed function was re-read. Unchanged portions of changed files were read only for named risks: pinned-closure materialization (`workflow_bridge.py:158–172`) and ordinary /tasks compatibility (`api.py:1023–1110`).
- Named risk: snapshot escape/race. Checked `_selected_versions`/`_definition_for` (`registry.py:561–603`), `_load_pinned_versions` and lock teardown. Named risk: DB session lifecycle. Checked `_workflow_lock` and request session dependency (`agent_assets_common.py:37–44`); no request session enters the pump. Named risk: ordinary /tasks regression/default inputs. Checked `_run_task`, `_normalize_task_inputs` (`outputs_contract.py:95–104`) and trace context creation (`workflow_tracing.py:98–110`); shape and trace identity behavior are preserved.
- Named risk: delivery failure versus business state and output redaction. Checked accepted `RunEventBridge.publish/finish/events` (`stream_bridge.py:120–180`) and strict append/finalization (`task_buffer.py:244–309`). These absorb ordinary cache write failures; uncertain final acknowledgement closes transport. I1 concerns the separate host exception fallback, not these accepted cache semantics.
- Inspected raw logs: `task-4-red.log` reports 7 missing-route failures; `task-4-focused-final.log` 15 passed; `task-4-integration-escalated.log` 3 passed; `task-4-unit-all.log` 3126 passed/408 deselected; lint passes; typecheck 0 errors/0 warnings. No warning noise appears in those final logs. Did not rerun suites or independently recompute the reported 86.1% coverage.
- Ran one focused standalone fault injection of the actual `_pump_task_stream`, replacing only worker result and bridge delivery methods. It confirms I1 (exit 0 asserting the missing field). The first attempt failed during import because TIKTOKEN_CACHE_DIR was absent and tokenizer download was denied; the corrected run used the controller's existing offline tokenizer cache. The import/environment failure is not behavioral RED and no external model/database call was made.

### Assessment

**Task quality: Needs fixes.**

The implementation is scoped, reuses the accepted bridge correctly, and has substantive route/real-recorder coverage. I1 is a frozen terminal-status requirement and blocks the next task until repaired and narrowly regression-tested.

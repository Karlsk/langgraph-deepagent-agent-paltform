# P5 whole-change code review

Range: `78af9f6331adfd67385109442e95dbc0d4a56f82..6dfff1b` (47 changed files). Authority reviewed: `CONTRACT-v2.md`, Spec-P5, approved design, execution plan, AGENTS.md; task 1–9 reports/reviews and the whole-diff inventory were consulted; affected production paths and tests were inspected directly. This is a read-only code review; I did not rerun the broad suites. Task 9 records 3,008 unit and 369 workflow/agent integration passes, plus clean lint and typecheck.

### Strengths

- `app/workflow/registry.py:301-351` keeps task output and chat Answer validation before audit finalization. Preflight failures occur before `start_run`, while output violations yield failed runs and failed audit rows.
- `app/workflow/outputs_contract.py:25-104` uses one recursive presence/type/default rule for task validation and normalization, with isolated optional defaults and stable field errors.
- `app/workflow/store.py:371-424` allocates a new published snapshot and updates definition/reference rows before one commit, rolls back failures, and leaves repeat publication read-only. PostgreSQL rollback and lock ordering have dedicated integration evidence.
- `app/workflow/topology.py:530-613` analyzes conditional alternatives and activated parallel arms separately, and gives loop bodies no credit on a possible zero-round path. `app/workflow/graph_builder.py:494-523` records marked Answer completions at the runnable boundary rather than deriving them from final shared node channels.
- `app/services/agents/chatflow_graph.py:29-108` constructs the exact `{query, history}` payload from the pinned root configuration and uses only `RunResult.output.answer` for the reply. Pin identity includes version as well as hash, preserving the distinction between same-body releases.

### Issues

#### Critical (Must Fix)

None found.

#### Important (Should Fix)

1. **AgentApp publication accepts older `published` chat snapshots without validating the P5 publish contract.**
   - File: `app/services/agents/workflow_bridge.py:169-185`; caller `app/services/agents/agent_apps_service.py:136-142`.
   - `_load_published_chat_snapshot` verifies the immutable body/hash/identity and checks `status`/`kind`, then publishes the App pin. It never runs `validate_definition(..., Phase.publish)` on that root and its pinned closure. Before P5, PUT preserved client-supplied `status` and had no Answer or path-guarantee gate (`git show 78af9f6:app/workflow/store.py`); thus an existing `published` chat snapshot can lack any Answer, have an unproven exit, or pin a draft child. A user can successfully publish an App that fails on every chat turn, contradicting the approved design's “latest and validated published chat snapshot” requirement. Hash integrity alone does not establish semantic validity.
   - Validate the selected historical root with its exact pinned closure and `Phase.publish` before committing the App pin. Fail with a located validation error for legacy invalid snapshots; do not silently skip a newer invalid published snapshot to pin an older one. Add a regression using a hash-valid, pre-P5-style published chat snapshot missing Answer or pinning a draft child.

2. **The new advisory-lock wait blocks the FastAPI event loop during AgentApp publication.**
   - File: `app/services/agents/agent_apps_service.py:122-152`; route `app/api/v1/apps.py:324-359`.
   - The async route awaits `publish_agent_app`, whose workflow branch calls synchronous `_publish_workflow_app` directly. That function enters `_workflow_lock`, and the PostgreSQL `pg_advisory_lock` call can wait behind a concurrent workflow PUT/publish. While it waits, the event-loop thread cannot serve unrelated requests on that worker. This is a new contention path for the P5 pinning feature and conflicts with the contract's asynchronous-route blocking-DB adaptation rule.
   - Execute the complete synchronous lock/read/commit/refresh branch in a worker thread, using a worker-owned Session or a carefully bounded session handoff consistent with the existing host DB adapters. Keep lock selection and App commit inside the same worker scope. Test contention while confirming an unrelated async request remains responsive.

#### Minor (Nice to Have)

None found.

### Recommendations

- Keep the task 9 evidence's caveat: coverage instrumentation emitted SQLite resource warnings and omitted model lines from its changed-line denominator. The ordinary final unit/integration gates were clean; the reported 98.69% figure applies to the stated changed engine/service lines, not every changed model/migration line.
- Preserve an integration test that seeds a valid-hash legacy published snapshot. Current bad-snapshot tests cover integrity corruption, while the first Important issue concerns a semantically invalid but intact snapshot.

### Declined to judge

- Live Langfuse platform visibility: P5's local offline/fake-model scope and the prior P3 acceptance separate this from the P5 code verdict.
- P6 streaming, frontend behavior, and P8 dispatch business-count limits: explicitly outside the approved P5 delivery boundary.
- The cause of SQLite connection warnings under coverage: allocation ownership is unproven in the supplied evidence and is not needed to assess the final ordinary test gates.

### Assessment

**Ready to merge? No.** The runtime and persistence core is well covered, but App publication can advertise legacy snapshots that fail the new chat contract, and lock contention can stall the async API worker. Resolve both Important findings and rerun focused verification before formal acceptance and branch delivery.

# Workflow Fix-01 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. The user selected sequential implementers, independent review, and the current `workflow-reimp` branch; do not create a worktree. The behavior spec has already been approved; do not restart design approval.

**Goal:** Repair the P1/P2 persistence, validation, topology and execution foundations described by all twelve TC-FIX-01 cards, with measured regressions and isolated PostgreSQL acceptance.

**Architecture:** The definition three tables remain authoritative; committed definitions feed a lazy versioned registry and optional one-way YAML mirrors. A pure shared topology analysis feeds validation, catalog, projection and compilation; defensive VarPool copies and EXP-verified native scheduling isolate runs and iterations. Migration changes schema only, while an explicit maintenance command handles the separately authorized history reset.

**Tech Stack:** Python, SQLModel/SQLAlchemy, PostgreSQL advisory locks, FastAPI/Pydantic, LangGraph/LangChain, pytest, structlog, rich, Alembic, uv.

**Spec:** `docs/changelog/workflow-reimp/spec-fix-01.md` (approved in the conversation); highest authority after Task 1 is the amended `docs/changelog/workflow-reimp/CONTRACT-v2.md`. Also read root `AGENTS.md` and the relevant Fix-01 EXP entries in `docs/workflow-reimpl-plan/spec/api-exploration-1x.md` before each task.

## Global Constraints

- “DB 保存成功即成功；镜像失败单独告警。” No server disk fallback, import, bidirectional sync, orphan deletion, or automatic reset.
- “缓存按 `(workflow_id, version)` 隔离”; compile failures are never cached. Do not mutate a definition/graph held by an active run.
- “禁止任何同图 loop 套 loop”; “body 仅声明成员，显式边决定顺序”; support conditional body DAGs with one entry and one common terminal; reject body fan-out.
- “普通节点覆盖；collected 每轮一项，仅含实际执行节点；工作流不同终端字段合并，同名多提供者保存拒绝”. Preserve dictionary outputs inside each parallel instance.
- “输入引用读取上游数据；底层提供隔离副本”; preserve value types, frozen VarPool signatures and assign-only state writes.
- “新版本来自 `max(workflow_version.version for workflow_id) + 1`”; client version is ignored for allocation, and body rendering follows allocation. Normal delete retains snapshots and run history.
- Sync statuses are exactly `unchanged / created / updated / would_create / would_update / orphan / failed`; no arbitrary path input. Invalid/empty ID lists are 422, item failures are 200 with `ok=false`, whole-DB unavailability is 503.
- New issue codes are exactly `REF_INVALID`, `GRAPH_TOPOLOGY_INVALID`, `GRAPH_JOIN_AMBIGUOUS`, `LOOP_NESTING_FORBIDDEN`, `LOOP_BODY_INVALID`, `LOOP_CONFIG_INVALID`, `CYCLE_ENTRY_AMBIGUOUS`, `REF_NOT_GUARANTEED`; use more specific existing codes without duplicate generic issues.
- Keep existing public signatures except the approved sync additions; preserve `save_definition(definition, *, session=None) -> Path`, synchronous Session compatibility, BaseNode/NodeDeps/RunRecorder ports and the PUT full-DSL response. Run blocking DB/file adapters in executor workers from async routes.
- Reset may delete rows only from `workflow_node_runs`, `workflow_runs`, `workflow_version`; preserve current definition business fields and all other modules. Explicit old subworkflow version pins block apply. Do not execute reset against the user's development/production database.
- No real LLM or external HTTP in tests. PostgreSQL is mandatory for concurrency, timezone, migration and reset verification; SQLite is only a fast test supplement.
- All new imports at module top; structlog lowercase events/kwargs and `logger.exception` for failures; tenacity for any retry; rich for command output; preserve sandbox/SSRF/provider guards, DI and rate limits.
- Strict RED → GREEN → REFACTOR for behavior changes; each production card runs `uv run pytest -m unit`, `make lint`, `make typecheck`. Record real results, commit the task, then independent review of that commit range; fix commits receive scoped re-review. Documentation-only Task 1 uses static checks, not invented RED tests.
- New-code coverage ≥80%; all CONTRACT §10 gates remain enforced. Do not delete or skip regressions to obtain green.
- EXP-verified compiler recipes and a finite measured budget must be recorded before dependent production changes. This plan deliberately supplies no invented superstep coefficients; Task 2 derives and freezes them before Tasks 8/9.

## Review Focus

1. Delayed save/sync completion racing a deletion or newer save must neither resurrect an ID nor overwrite the latest mirror/current registry: Task 3 `test_delayed_publication_cannot_resurrect_deleted_definition`, Task 4 `test_sync_waiting_for_save_reads_latest_version`.
2. A conditional path inside an unequal fan-out branch must not make the outer barrier await an unselected path or execute twice: Task 8 `test_unequal_fanout_with_inner_condition_joins_once`.
3. A branch selected in iteration 0 and skipped in iteration 1 must disappear from collected and from current body refs: Task 9 `test_alternating_body_paths_do_not_leak_previous_outputs`.
4. Mutating a deeply nested value after `get → set → drain`, or through an overlay, must not mutate any previous result, input or run: Task 6 `test_nested_values_are_detached_at_every_boundary`.
5. A valid top-level `main` followed by an assignment/second definition must fail save before execution; keyword-only parameters remain supported: Task 10 `test_main_binding_must_match_the_callable_entry`.

---

## Execution and environment

Run in the existing checkout. Dispatch one fresh implementer per numbered task and one fresh independent reviewer after its checks. A task brief consists of its entire task section, Global Constraints, Review Focus, approved spec, and predecessor interface/results notes. Reviewers verify the task's spec coverage and tests before advancing. Do not run concurrent production edits. Task 12 includes whole-branch review. Local git mutations require exec_command sandbox escalation because .git is read-only; request the tool escalation for the already authorized commit, never bypass the sandbox.

Dependency chain (producer → consumer): 01 → 02; 03 → 04/05/11; 04 → 11; 06/07 → 08/09/10; all → 12. Execute numerically 1–12 for the selected sequential method.

Fresh baseline: workflow unit 1019 passed; full project unit 1959 passed / 104 deselected; workflow integration 45 passed on the disposable PostgreSQL after migrations; lint/typecheck passed. Do not reuse these counts as final acceptance. The coordinator provisioned disposable container `codex-workflow-fix01-db`, localhost port `15439`, database `workflow_fix01_test`, user `workflow_test`, test-only password `workflow_test_local`, tmpfs storage, no host data mounts. Export these only for acceptance processes:

```bash
export APP_ENV=test
export POSTGRES_HOST=127.0.0.1
export POSTGRES_PORT=15439
export POSTGRES_DB=workflow_fix01_test
export POSTGRES_USER=workflow_test
export POSTGRES_PASSWORD=workflow_test_local
export WORKFLOW_TEST_DATABASE_URL=postgresql+psycopg2://workflow_test:workflow_test_local@127.0.0.1:15439/workflow_fix01_test
uv run alembic upgrade head
```

Task 3's integration fixture must require `WORKFLOW_TEST_DATABASE_URL`, reject non-PostgreSQL and any database name except `workflow_fix01_test`, and override `get_db_session` in API tests. Use one fresh Session per worker; never share a Session across concurrent tests. Existing `test_store_roundtrip.py` uses SQLite and does not establish PostgreSQL coverage; existing save integration clients need explicit DB overrides. All mirrors in tests live under `tmp_path`. Never call the global development engine for reset/concurrency tests.

## File and interface map

| Files | Responsibility |
| --- | --- |
| `app/workflow/store.py` | PostgreSQL same-ID coordination, version/definition transaction, canonical bytes, one-way sync and immutable snapshots |
| `app/workflow/api.py`, `app/core/config.py` | host DB-backed read/save/delete/execute orchestration, sync DTO/route/rate key, response metadata |
| `app/main.py`, `app/workflow/cli.py`, `app/workflow/registry.py` | DB-only server bootstrap versus explicit offline YAML CLI; lazy immutable version cache |
| `app/workflow/var_pool.py`, `graph_builder.py` | defensive boundaries and isolated initial state |
| `app/workflow/topology.py` (new) | pure topology facts and diagnostics, no registry/DB/node instantiation |
| `app/workflow/validation.py`, `catalog.py`, `graph_builder.py` | consume the same topology facts for refs, projection, catalog and wiring |
| `app/workflow/nodes/loop_node.py`, `state.py` | local iteration context, explicit body scheduling, Send/finalize and correct reducers |
| `app/models/workflow_definition.py`, `workflow_run.py`; new Alembic revision | timezone-aware workflow timestamps and version created_at |
| `scripts/reset_workflow_history.py` (new) | dry-run/default maintenance entrypoint, preflight, atomic rebuild and sync report |
| tracked unit/integration test files and `tests/fixtures/workflow/fix01/` | behavioral regression definitions; no dependency on ignored user YAML |

Private helper shapes below are implementation agreements, not permission to widen frozen public interfaces. Final compilation-private helpers/metadata are frozen in the Task 2 record after experiments, then consumed by Tasks 7–9.

### Task 1: TC-FIX-01-01 — Amend the highest contract and dependent documents

**Files:** Modify `docs/changelog/workflow-reimp/CONTRACT-v2.md`, `spec-p1-dsl-v2-skeleton.md`, `spec-p2-varpool-ref-validation.md`, `spec-p4-subworkflow-contract.md`, `spec-fix-01.md`, `README.md` in the same directory; modify `docs/workflow-reimpl-plan/spec/api-exploration-1x.md` only to establish explicitly OPEN Fix-01 gates.

**Interfaces:** Consumes approved Fix-01 §§2–12. Produces authoritative updated §4.16 sync DTO/route contract, §4.17 save/delete/version semantics, topology whitelist entry and explicit budget gate for Task 2. Existing signatures remain untouched; `definition` versus prose `defn` in the preexisting store declaration is not a reason to rename keyword parameters.

- [ ] **Step 1: Identify active contradictions.** Run `rg -n '隐式|嵌套|recursion_limit|25|409|backfill|双向|add.reducer|LastValue|created_at|TIMESTAMPTZ' docs/changelog/workflow-reimp/CONTRACT-v2.md docs/changelog/workflow-reimp/spec-p{1,2,4}*.md docs/workflow-reimpl-plan/spec/api-exploration-1x.md`. Record clauses, not only matches.
- [ ] **Step 2: Amend every row in Fix-01 §3.** Insert the exact approved eight issue codes into §4.5; add `topology.py` to §2.1; supersede AD-V2-15's “parallel can degrade to serial” statement; supersede implicit body chain/direct nesting claims, stale P1 409 text and global sys iteration assumptions. P4 still owns full version pins/kind/depth/cycle mapping. Retain old EXP observations explicitly as historical, without treating them as Fix-01 proof.
- [ ] **Step 3: Register sync models and response metadata.** Define request `workflow_ids: list[str] | None = None`, `dry_run: bool = False`; item `workflow_id: str`, `version: int | None`, exact status Literal, `db_hash: str | None`, `disk_hash: str | None`, `error: str | None`; report `dry_run: bool`, `ok: bool`, `summary: dict[str, int]`, `items: list[WorkflowSyncItem]`. Define all seven summary counters, stable ID order, sanitized failure codes and DB outage distinction. Declare models in `store.py` and request DTO in `api.py`, avoiding a new unapproved module.
- [ ] **Step 4: Record budget gate accurately.** Replace the old formula's safety claim with: “Fix-01 EXP gate OPEN; Task 2 must measure the selected native recipe, define finite topology cost including synthesized nodes, and freeze the formula here before dependent production implementation.” Do not mark an experiment complete or invent coefficient values. Change Fix-01 header to approved/start authorized, leaving its acceptance checklist pending.
- [ ] **Step 5: Static verification and independent review.** `git diff --check`; inspect diffs against every Fix-01 §3 row. Confirm version semantics, isolated reset exception and all 15 interaction decisions are represented without altering frozen unrelated ports. Record remaining budget gate as intentional.
- [ ] **Step 6: Commit documentation for review.** Stage only the listed docs; `git commit -m "docs(workflow): align fix01 contract and execution gates"`. The controller then dispatches the independent reviewer; do not dispatch a reviewer from the implementer.

### Task 2: TC-FIX-01-02 — Close native execution and budget EXP gates

**Files:** Create `tests/unit/workflow/test_fix01_experiments.py`; modify `docs/workflow-reimpl-plan/spec/api-exploration-1x.md`, `docs/changelog/workflow-reimp/CONTRACT-v2.md`, and `docs/changelog/workflow-reimp/spec-p2-varpool-ref-validation.md` where the measured formula is referenced. No production compiler changes.

**Interfaces:** Consumes Task 1 behavior gates and installed dependencies. Produces reproducible native recipes for structured joins, local iteration state and Send; measured finite budget formula plus internal compilation metadata conventions consumed by Tasks 7–9. Keep `GraphBuilder.recursion_limit(self, defn: WorkflowDefinition) -> int`.

- [ ] **Step 1: Write native counterexamples as tests.** Use local `StateGraph`, `TypedDict`/Pydantic schemas and fake runnables, no project compiler. Demonstrate unequal branches under direct incoming edges trigger early/duplicate joins; independently demonstrate shared sys writes conflict and Send bodies exposing aggregated lists violate dictionary reads. Capture assertions for the required fixed semantics before changing the experimental recipe.

```python
# Module-level imports: importlib.metadata.version, threading, typing,
# pytest, langgraph.graph.StateGraph/START/END, langgraph.types.Send.
# Construct graph nodes that append their key to a trace reducer.
# Use short -> join versus long_a -> long_b -> join.
assert trace.count("join") == 1
assert trace.index("long_b") < trace.index("join")
```

- [ ] **Step 2: Prove the selected native recipe.** Test stable branch completion tokens/barriers or subgraph completion boundaries, including a conditional branch's single completion node; never await both conditional alternatives. Exercise two nested structured fan-outs, independent loop branches, loop/dispatch reactivation and exactly one join per activation. Use a `threading.Barrier(2)` on first branch nodes to prove overlap. If the supported structure cannot be compiled safely, stop dependent tasks with the smallest failing example; do not serialize all branches or broaden rejection to promised cases.
- [ ] **Step 3: Prove loop/Send isolation.** Build choose→left/right→finish conditional DAG with shuffled body member order; alternate selection and check only executed nodes are exported. Run two loops simultaneously, each using local cursor state. Send instances must each run the DAG with dictionary outputs; precheck over-limit true before any Send; false truncates to N; N exactly succeeds without warning; empty items runs finalize and successor. Force inverse completion order and assert index-sorted results. Demonstrate per-loop concurrency bound without a global bound on unrelated branches.
- [ ] **Step 4: Measure budgets.** Record actual `metadata['langgraph_step']` or native update-superstep counts for: ordinary chains 1/25/26/100; unequal/nested fan-outs; conditional branch lengths; serial conditional loops at 0/1/2/max rounds; independent concurrent and sequential loops; Send at 0/1/N with dispatch/finalize; single-entry ordinary cycles at configured max_cycles. Count child subgraph budgets separately where the recipe uses them. Use a deliberately large limit only to observe experiments, never as production policy. Derive a conservative finite sum/longest-path cost on allowed topology from those measured costs, including each synthetic node and strict limit fencepost.
- [ ] **Step 5: Freeze evidence and formula.** In EXP-VARCHAN / EXP-LOOPCYCLE / EXP-SEND append Fix-01 entries with installed package versions, command, topology, observed steps, output shapes, formula inequality and assumptions. Write the exact resulting formula into CONTRACT §4.9 and update §12-5; identify every compiler assertion that Tasks 8/9 must repeat. Validate measured steps fit the formula over the matrix, and reducing the formula below a measured lower bound fails at least one bound test. Mark gates CLOSED only on passing evidence.
- [ ] **Step 6: Verify/review/commit.** Run `uv run pytest -m unit tests/unit/workflow/test_fix01_experiments.py -v`, `make lint`, `make typecheck`; independent reviewer checks evidence versus claimed scope. `git commit -m "test(workflow): verify fix01 native scheduling and step budgets"` with only EXP tests/docs staged.

### Task 3: TC-FIX-01-03 — Commit authoritative versions before publication

**Files:** Modify `app/workflow/store.py`, `app/workflow/api.py`, `app/workflow/registry.py`; create `tests/integration/workflow/conftest.py`, `test_fix01_persistence.py`; extend `tests/unit/workflow/test_store.py`, `test_api.py`; update isolated DB overrides in `tests/integration/workflow/test_save_workflow.py`.

**Interfaces:** Preserve `save_definition(definition: dsl.WorkflowDefinition, *, session: Session | None = None) -> Path`, `load_definition(session: Session, workflow_id: str) -> dsl.WorkflowDefinition`, `save_version_snapshot(...) -> WorkflowVersionAsset`, `delete_definition_yaml(...) -> bool`. Introduce private `_SaveResult` with `path: Path`, `definition: WorkflowDefinition`, `mirror_warning: str | None`, and `_save_definition_with_result(definition, *, session: Session) -> _SaveResult` for host metadata without double-save. Introduce `_workflow_lock(session: Session, workflow_id: str)` context manager shared by save/delete/sync and host publication.

**Requirements in brief:** same-ID cross-process serialization including nonexistent IDs, immutable history, client-version ignored, commit rollback, disk-only mode error propagation, no store dependency on registry, no blocking async I/O, no stale publication.

- [ ] **Step 1: Write failing PostgreSQL lifecycle tests.** Add fixture guard described above. Create plain probe definitions from `tests.unit.workflow.test_store._make_definition` (top-level import) and temporary mirrors. Core assertion:

```python
def test_server_assigns_version_before_render(pg_session, mirror_dir):
    definition = _make_definition().model_copy(update={"version": 987})
    save_definition(definition, session=pg_session)
    save_definition(definition, session=pg_session)
    current = load_definition(pg_session, definition.workflow_id)
    snapshots = list(pg_session.exec(select(WorkflowVersionAsset).where(
        WorkflowVersionAsset.workflow_id == definition.workflow_id
    ).order_by(WorkflowVersionAsset.version)))
    assert current.version == 2
    assert [row.version for row in snapshots] == [1, 2]
    assert [yaml.safe_load(row.body)["version"] for row in snapshots] == [1, 2]
    assert yaml.safe_load((mirror_dir / f"{definition.workflow_id}.yaml").read_text())["version"] == 2
```

`pg_session` is a function fixture yielding a Session from the guarded engine, rolling back/closing after use; `mirror_dir` monkeypatches `store.user_workflow_dir` to `tmp_path`. Clear only test workflow records between tests. Add commit-injected failure preserving DB/registry/mirror, stale DB body/hash versus correct child tables, mirror failure returning 200 + warning + current registry, offline write failure raising, two independent concurrent sessions allocating unique sequential versions, delete with history preserved, recreate at max+1, and crash/restart between commit/publication.
- [ ] **Step 2: Run RED.** `uv run pytest -m integration tests/integration/workflow/test_fix01_persistence.py -v`; confirm failures demonstrate current disk-before-commit/version bug rather than fixture connection errors.
- [ ] **Step 3: Implement serialized transaction and canonical version rendering.** Derive a deterministic signed 64-bit advisory key from workflow ID with SHA-256 bytes (not Python hash); acquire PostgreSQL session advisory lock on a pinned SQLAlchemy Connection and release in `finally`. It must survive transaction commit until mirror/publication critical sections finish; pinning prevents a pooled connection holding an orphan lock. Same lock coordinates nonexistent IDs and deletion. A SQLite branch is allowed only for unit fixtures and explicitly provides no cross-process guarantee. Inside transaction allocate snapshot max+1, deep-copy definition with that version, render it, update three tables and insert snapshot, commit or rollback. Never touch disk before success. Preserve immutable old snapshots and call the same allocator from `save_version_snapshot` after parsing/rendering the assigned body.

```python
version = (session.exec(select(func.max(WorkflowVersionAsset.version)).where(
    WorkflowVersionAsset.workflow_id == definition.workflow_id
)).one() or 0) + 1
stored = definition.model_copy(deep=True, update={"version": version})
body = _render_dsl_body(stored)
# Persist parent/children plus snapshot from stored/body in this transaction.
```

- [ ] **Step 4: Publish only current committed state.** Host worker acquires same-ID coordination around authoritative reload plus registry publication; delayed callbacks reload current DB state rather than blindly publish an old `_SaveResult`. If absent, clear current registry; if newer, publish newer. Three-table reconstruction must be a consistent database snapshot against concurrent replacement: perform it inside same-ID coordination (including server GET/execute reload), or use an equivalent proven transaction snapshot; expire/refresh Session identity-map state before reads. A list first reads IDs and then consistently reconstructs each ID, tolerating concurrent deletion explicitly. Store catches mirror errors after commit, logs `workflow_mirror_sync_failed`, returns warning metadata and intended Path. Delete DB first, then registry clear/mirror removal; retain history and report mirror-delete failure. Add `test_delayed_publication_cannot_resurrect_deleted_definition` with events pausing old completion, deleting, then releasing; repeat with a newer save and assert current version/mirror never decrease. Do not hold a lock while executing the graph.
- [ ] **Step 5: GREEN and gates.** Run targeted integration file, `uv run pytest -m unit`, `make lint`, `make typecheck`. Independent reviewer checks commit failure matrix, advisory lock cleanup and deadlock ordering.
- [ ] **Step 6: Commit.** `git commit -m "fix(workflow): make committed definitions authoritative and versioned"` after staging only task files.

### Task 4: TC-FIX-01-04 — Add single-direction mirror sync

**Files:** Modify `app/workflow/store.py`, `api.py`, `app/core/config.py`; create `tests/unit/workflow/test_sync.py`, `tests/integration/workflow/test_sync_api.py`; extend `tests/unit/workflow/test_api_auth.py`.

**Interfaces:** Implement Task 1 DTO names `WorkflowSyncItem`, `WorkflowSyncReport` in store and `WorkflowSyncRequest` in api. Add `sync_workflow_mirrors(session: Session, workflow_ids: list[str] | None = None, *, dry_run: bool = False) -> WorkflowSyncReport`. Add POST `/workflows/sync` using admin and DB dependencies and dedicated rate-limit key `workflows_sync`. Uses Task 3 same-ID lock and canonical rendering, no registry input.

- [ ] **Step 1: Write failing status/IO tests.** Cover unchanged bytes/mtime with `_atomic_write` spy; missing created/would_create; stale and corrupt bytes updated/would_update; orphan preserved; missing both failed/WORKFLOW_NOT_FOUND; invalid/empty/duplicate IDs; all seven summary counters; unicode mappings and retained list/edge ordering; per-item OSError isolation and overall DB outage 503. Assert zero DB writes/snapshots/registry calls in all sync cases; dry-run never creates even a directory/tempfile. Use `_atomic_write` failure before replace to prove intact previous bytes.

```python
# Place this PostgreSQL-backed case in test_sync_api.py (integration fixtures).
def test_same_hash_does_not_replace(pg_session, mirror_dir, monkeypatch):
    definition = _make_definition()
    save_definition(definition, session=pg_session)
    writes = []
    monkeypatch.setattr(store, "_atomic_write", lambda *args: writes.append(args))
    report = store.sync_workflow_mirrors(pg_session, [definition.workflow_id])
    assert report.ok and report.items[0].status == "unchanged"
    assert writes == []
```

- [ ] **Step 2: RED.** `uv run pytest -m unit tests/unit/workflow/test_sync.py -v`; then integration status/auth/concurrency tests using guarded PostgreSQL fixture.
- [ ] **Step 3: Implement canonical compare and locked replace.** `_render_dsl_body` uses safe_dump with `allow_unicode=True`, `sort_keys=True`, deterministic UTF-8/LF/end newline; never sort lists. Hash actual disk bytes via hashlib, not parsed YAML or newline-normalized text. Under same-ID lock refresh DB identity map, reconstruct three tables, compare, and atomically replace. Existing `body/content_hash` are ignored as authority. Collect sorted union of managed files/current DB IDs for unspecified selection; validate IDs before filesystem access. Preserve orphans, including during normal server boot. Old bidirectional helpers must have no server callers.
- [ ] **Step 4: Wire request DTO/route/envelope.** Pydantic validator rejects empty list and invalid ID patterns and sorts/deduplicates; fields/defaults/statuses match Task 1. Use `run_in_threadpool` around sync. Return report under existing host envelope; sanitize errors. Register static route ahead of conflicting dynamic paths. Add tests of 401/403/429 and validation 422 with real limiter/auth wiring; DB unavailable 503 versus isolated item 200.
- [ ] **Step 5: Lock Review Focus race.** `test_sync_waiting_for_save_reads_latest_version`: hold same-ID advisory lock in connection A, begin sync B, save newer current definition in A, release, assert B writes newest version. Also pause sync/delete race and assert post-delete mirror is absent/orphan only, never a re-registered definition. Assert file outside managed directory unchanged.
- [ ] **Step 6: GREEN/review/commit.** Targeted tests, full unit/lint/typecheck; `git commit -m "feat(workflow): add authoritative one-way mirror sync"`.

### Task 5: TC-FIX-01-05 — Separate DB server bootstrap and lazy compilation

**Files:** Modify `app/main.py`, `app/workflow/registry.py`, `api.py`, `cli.py`, `app/services/agents/workflow_bridge.py` only if its server execution path bypasses authoritative refresh; create `tests/unit/workflow/test_server_bootstrap.py`; extend `test_registry.py`, `test_api.py`, `tests/integration/workflow/test_fix01_persistence.py`.

**Interfaces:** Keep `register_uncompiled(definition: WorkflowDefinition) -> str`, `register_workflow`, `execute_workflow` and offline `build_registry` signatures. `get_workflow_definition(...) -> WorkflowDefinition | None` and `get_uncompiled(...)` return deep copies. Server host initialization enumerates DB IDs and calls load/register_uncompiled without scanning YAML. A private host refresh helper uses Task 3 coordination before execute/publication; registry remains independent of DB.

- [ ] **Step 1: RED tests.** DB-only definition/no YAML loads; disk-only orphan never registers; unknown plugin draft startup makes zero factory/build calls and remains GET/editable; corrupted DB row is identified separately and not hidden by a mirror; total DB outage fails service availability. First compilation fails, dependency fixed, second succeeds (no cached exception). Concurrent first use publishes only complete builds. Save v2 while v1 runnable blocks on an Event; release v1 and assert its output/version stay v1 while new request is v2. Mutate returned definition nested config and prove registry unaffected.

```python
def test_registry_query_is_detached():
    registry = WorkflowRegistry()
    definition = _make_definition().model_copy(update={"config": {"values": [1]}})
    registry.register_uncompiled(definition)
    view = registry.get_workflow_definition(definition.workflow_id)
    assert view is not None
    view.config["values"].append(2)
    assert registry.get_workflow_definition(definition.workflow_id).config == {"values": [1]}
```

- [ ] **Step 2: Run targeted failures.** `uv run pytest -m unit tests/unit/workflow/test_server_bootstrap.py tests/unit/workflow/test_registry.py -v`.
- [ ] **Step 3: Implement host lifecycle.** Remove import-time `build_registry(DEFAULT_CONFIG_DIR)` and lifespan backfill; construct empty registry with existing deps, then load DB definitions in worker at lifespan initialization. Isolate corrupt rows in diagnostics while making DB-wide failure explicit. List/detail/catalog/execute resolve DB content through safe workers; no YAML fallback. Keep offline CLI explicit directory/file compilation behavior. Review workflow_bridge's execution route so host AgentApp execution also refreshes current DB version without importing DB into registry.
- [ ] **Step 4: Harden cache ownership.** Deep copy on registration/query; guard definition/cache maps with existing metadata lock, cache only successful `(id, version)` builds. Prefer per-key compile coordination if compilation outside lock is needed; never add per-workflow run locks. Prevent stale delayed compile publication from changing current version; running callers retain local old build references. Clear current entries/cache on delete while active runs complete through their own references. Keep missing-current execute error and existing compilation error envelope, not 409.
- [ ] **Step 5: GREEN/review/commit.** Include CLI regressions and host integration tests; full unit/lint/typecheck. `git commit -m "fix(workflow): bootstrap from database and isolate lazy compilation"`.

### Task 6: TC-FIX-01-06 — Defensive copy boundaries

**Files:** Modify `app/workflow/var_pool.py`, `graph_builder.py`; extend `tests/unit/workflow/test_var_pool.py`, `test_graph_builder.py`, `nodes/test_python_node.py`, `test_fanout.py`, `test_loop_parallel.py`.

**Interfaces:** All VarPool and build_initial_state signatures frozen. `get/get_or` preserve concrete list/dict types; `set/set_meta/set_state/set_system`, `snapshot`, `iteration_overlay`, `scoped` and `drain` cannot leak mutable ownership. `writer_kind` of derived views stays None.

- [ ] **Step 1: Write RED ownership test.**

```python
def test_nested_values_are_detached_at_every_boundary():
    state = {"nodes__source__outputs": {"value": [{"items": [1]}]}, "sys": {}}
    pool = VarPool(state, writer_key="sink")
    value = pool.get(("nodes", "source", "outputs", "value"))
    pool.set("value", value)
    value[0]["items"].append(2)
    first = pool.drain()
    assert state["nodes__source__outputs"]["value"] == [{"items": [1]}]
    assert first["nodes__sink__outputs"]["value"] == [{"items": [1]}]
    overlay_item = {"items": [3]}
    overlay = pool.iteration_overlay(0, overlay_item).scoped("other")
    overlay_item["items"].append(4)
    assert overlay.get(("sys", "iteration_item")) == {"items": [3]}
    pool.set("value", [{"items": [5]}])
    pool.drain()["nodes__sink__outputs"]["value"][0]["items"].append(6)
    assert first["nodes__sink__outputs"]["value"] == [{"items": [1]}]
```

Add setter variants/meta/state last/add, get_or hit, snapshot mutation, input/config/default deep objects shared across repeated initial states, trusted Python mutation, fan-out two siblings using Barrier, independent parallel iterations mutating shared inputs/config. Retain type identity assertions (`type(value) is list/dict`), assign-only and read-only guard failures; do not require Python object identity with source.
- [ ] **Step 2: RED.** `uv run pytest -m unit tests/unit/workflow/test_var_pool.py tests/unit/workflow/test_graph_builder.py -v`.
- [ ] **Step 3: Implement minimal copies.** Top-level `deepcopy` import. Return `deepcopy(current)` on successful get, copy mutable overlays at construction/derivation, capture copies on writes, copy sys merge and detached drain handoff. Ensure detached pending maps cannot be reused/mutated on later drain. Deep-copy initial input validation result, config and state defaults; preserve secrets resolution and concrete value types. Do not copy every entire state repeatedly when a leaf or boundary copy suffices.
- [ ] **Step 4: GREEN/review/commit.** Run ownership/composition tests then full unit/lint/typecheck; `git commit -m "fix(workflow): isolate mutable variable and run boundaries"`.

### Task 7: TC-FIX-01-07 — Shared pure topology facts

**Files:** Create `app/workflow/topology.py`, `tests/unit/workflow/test_topology.py`; modify `validation.py`, `catalog.py`, `graph_builder.py`; extend `test_validation.py`, `test_validation_refs.py`, `test_catalog.py`.

**Interfaces:** Pure `analyze_topology(defn: WorkflowDefinition) -> TopologyAnalysis`; no node factory or execution. To avoid circular imports, topology produces its own frozen `TopologyIssue(code: str, message: str, path: tuple[str, ...], node_key: str | None)`; validation converts to ValidationIssue. Analysis exposes `issues: tuple[TopologyIssue, ...]`, `outer_nodes: frozenset[str]`, `terminals: frozenset[str]`, `body_owner: Mapping[str, str]`, `bodies: Mapping[str, BodyTopology]`, `joins: tuple[JoinRegion, ...]`, `cycle_entries: Mapping[frozenset[str], str]`, `guaranteed_before: Mapping[str, frozenset[str]]`. `BodyTopology` has `members`, `entry`, `terminal`, ordered `edges`; `JoinRegion` records source, join and branch regions/completion boundaries using the Task 2 verified recipe. These are private immutable records; fields may be refined only consistently across all consumers.

- [ ] **Step 1: RED structure matrix.** Build simple probe-only definitions via existing `make_definition/make_node`. Test shuffled body/node order yields identical entry/terminal/guarantees; missing internal edges produce LOOP_BODY_INVALID; unknown endpoints GRAPH_TOPOLOGY_INVALID; ambiguous crossing joins GRAPH_JOIN_AMBIGUOUS; loop body multi-entry/terminal/cycle/boundary bypass/duplicate owner invalid; plain fan-out LOOP_BODY_FANOUT; all four direct nesting combinations LOOP_NESTING_FORBIDDEN. A single body member needs no edge; explicit condition DAG is valid; subworkflow member is ordinary and never expanded. Each issue asserts exact node/path and to_http_422 serialization.

```python
def test_multimember_body_requires_explicit_edges():
    defn = make_definition(entry_point="batch", nodes=[
        Node(key="batch", type="loop", config={"items": [1], "body": ["a", "b"]}),
        make_node("a"), make_node("b"),
    ], edges=[Edge(source="batch", target="END")])
    report = validate_definition(defn, ValidationContext())
    assert "LOOP_BODY_INVALID" in {issue.code for issue in report.issues}
```

- [ ] **Step 2: RED cycle/projection facts.** SCC entry from entry_point or unique external edge is stable under reordered nodes; multi-entry cycle produces CYCLE_ENTRY_AMBIGUOUS; retain V-22 exit-only outside access. Terminal candidates exclude all body members, include nodes without outgoing edges and explicit END identically. Loop collected may project; body outputs cannot. Preserve conditional edge declaration order and unknown plugin draft validation without instantiation.
- [ ] **Step 3: Implement analysis.** Build node/edge indexes once; validate endpoints/source edge-kind consistency first. Derive body ownership and valid DAG reachability with indegree/topological traversal, unique source/sink, no nesting/fan-out/bypass. Collapse valid body regions to loop nodes in the outer graph. Compute SCCs and unique entries from entry_point/external connections, never list order. On DAG regions derive structured splits/joins and branch completion boundaries per EXP, rejecting non-nested crossing regions. Compute must-have-produced sets by path intersection at exclusive condition merges and by union of completed branch guarantees at proven AND barriers; raw ancestor reachability is insufficient.
- [ ] **Step 4: Integrate all consumers.** Validation creates structured issues before deeper refs; graph builder refuses analysis errors before node factory calls, shares terminal/owner/loop graph facts; catalog uses same owners/effective outputs and MAX_FIELDS_DEPTH=3, no secrets enumeration. Remove duplicate active `_body_owner`, `_terminal_nodes`, `_loop_owners`, list-order cycle entry logic or turn compatibility wrappers into direct delegates. Avoid a validation↔topology import cycle.
- [ ] **Step 5: GREEN/review/commit.** Update existing fixtures affected by the intentional stricter validation in this task: explicit internal edges for multi-member body and rejection assertions for formerly accepted nesting. Do not defer these necessary changes until Task 12 or weaken new validation to keep old tests green. Targeted topology/ref/catalog tests, full unit/lint/typecheck; `git commit -m "refactor(workflow): share topology analysis across validation and compilation"`.

### Task 8: TC-FIX-01-08 — Correct compiled fan-out completion

**Files:** Modify `app/workflow/graph_builder.py`, `nodes/base.py`, `state.py` if EXP requires synthetic channels, `topology.py` only for consumed recipe details; extend `tests/unit/workflow/test_fanout.py`, `test_graph_builder.py`, `nodes/test_base.py`.

**Interfaces:** Consumes Task 7 JoinRegion and Task 2 CLOSED recipe. Preserves `build_graph(...) -> BuildResult`, public DSL, node outputs dictionaries, callbacks, errors and normal condition routing. Task 2 finite budget replaces old base-25 formula implementation here, with additional loop-specific validation in Task 9.

- [ ] **Step 1: Write RED unequal conditional regression.** Use nodes `start → {short, choose}`, `choose → left/right`, `left → long_tail`, `right → long_tail`, `{short,long_tail} → join`, then END. Only choose one branch; join reads short and long_tail and has a counting double. At branch entry short/choose synchronize via Barrier. Assert `join` runs once after both completions, unselected branch count zero, output correct. Parameterize both selections and reverse node declaration order.

```python
assert counts["join"] == 1
assert counts[selected] == 1 and counts[unselected] == 0
assert final["nodes__join__outputs"] == {"left": "short", "right": "complete"}
assert trace.index("long_tail") < trace.index("join")
```

- [ ] **Step 2: Add required combinations.** Two nested structured fan-outs; two outer terminals projecting distinct output fields; loop versus short sibling; repeated activation through supported ordinary cycle with no stale completion tokens; exclusive-only merge never awaits unselected branch. Ambiguous topology rejects before execution. Ordinary chain >25 executes with calculated finite budget. Add RED ordinary-output replacement regression in `nodes/test_base.py`: first activation returns an optional field, next returns `{}`; assert final `nodes__key__outputs == {}` with no stale key. This implements approved decision 15 even when `out.items()` is empty.
- [ ] **Step 3: RED.** `uv run pytest -m unit tests/unit/workflow/test_fanout.py tests/unit/workflow/test_graph_builder.py tests/unit/workflow/nodes/test_base.py -v`.
- [ ] **Step 4: Implement EXP-verified wiring.** For each region replace direct incoming join scheduling with the proven branch-completion recipe; normalize conditional branch exits to one completion boundary before the native AND join, never use global defer=True or wait on all static conditional incoming edges; preserve conditional routers' first-match and no-match policy. Track only activated branch completions for this activation, using synthetic names outside DSL key space. Do not globally rewrite every multi-input node to an AND barrier. Keep real concurrent branches. For output use field-map merge reducer (`return {**left, **right}`) while validation rejects duplicate providers; ordinary node/meta channels still replace complete dictionaries. Ensure the central BaseNode template publishes the complete outputs dictionary including `{}` after the single outputs-contract gate; preserve public signatures, do not add a public VarPool method or per-type bypass. Implement measured recursion cost from Task 2 including synthetic nodes, long acyclic paths and cycles; no arbitrary giant constant.
- [ ] **Step 5: GREEN/review/commit.** Include Task 2 comparison matrix reproduced through GraphBuilder; full unit/lint/typecheck. `git commit -m "fix(workflow): compile structured fanout completion barriers"`.

### Task 9: TC-FIX-01-09 — Explicit conditional loops with local iteration state

**Files:** Modify `app/workflow/nodes/loop_node.py`, `graph_builder.py`, `state.py`; extend `tests/unit/workflow/test_loop_node.py`, `test_loop_parallel.py`, `test_registry_nesting.py`; create tracked `tests/fixtures/workflow/fix01/conditional_loop.yaml`.

**Interfaces:** Keep LoopConfig fields, `LoopNode` public construction, frozen VarPool and NodeDeps runner port. Consume BodyTopology(entry/terminal/edges), Task 2 recipe and budget, Task 6 copies. Collected is `list[dict]` of `{iteration_index: int, outputs: dict[node_key, dict]}` in index order. Subworkflow runner envelope remains `{output, run_id, inner_log_count}`; no new P4 pin/depth features.

- [ ] **Step 1: RED conditional-body test fixture.** Define members choose/left/right/finish with config/body deliberately `[finish,right,choose,left]`; explicit edges choose truthy→left / eq false→right, both→finish. Choose reads iteration index and alternates selection. Finish reads only guaranteed fields, returns done. Run two iterations and assert:

```python
assert [item["iteration_index"] for item in collected] == [0, 1]
assert set(collected[0]["outputs"]) == {"choose", "left", "finish"}
assert set(collected[1]["outputs"]) == {"choose", "right", "finish"}
assert "left" not in collected[1]["outputs"]
assert calls["finish"] == 2
```

Add a body test double checking `pool.has` on previous unselected node is false in the next iteration, not merely absent from aggregation. Failing body does not append a successful iteration.
- [ ] **Step 2: RED boundaries and concurrency.** Do-while evaluates after finish and sees cursor/current finish output; precheck sees only external state and may return collected=[]; empty items has complete loop outputs and calls successor once. Assert business-condition evaluation once per boundary and existing termination priority. Concurrent independent serial loops use separate indices/items, no global sys conflict. Parallel N+1 with raise=true produces LoopLimitExceededError and zero counters; false exactly N calls + one warning; N exactly no warning. Force reverse completion with Events, assert ordered collected; max_concurrency bound applies only to this loop while an outer unrelated branch completes. Per-instance different choices, mutable config/input isolation and output-contract failures all tested.
- [ ] **Step 3: RED task-boundary test.** Inject NodeDeps workflow_runner double executing a separate child loop and returning its envelope. Verify child cursor/outputs do not overwrite parent's index/item or next iteration. Keep same-graph nested loops rejection tests for all serial/parallel combinations. This proves compatibility only, not full P4 semantics.
- [ ] **Step 4: Implement serial recipe.** Wire body via analyzed entry/conditional edges/common terminal, never iterate membership list to decide order. Give each loop/iteration a local view and reset local body output/meta before next round; copy outer input/config. Track executed keys from actual updates and append exactly one completed iteration at terminal. Do not write common global sys iteration values from sibling loops. Evaluate precheck and normal conditions at their correct boundaries, with no duplicate evaluation, and retain limit/items precedence.
- [ ] **Step 5: Implement parallel recipe.** Resolve items once and perform strict > max_iterations precheck before creating any Send. Truncate with `loop_max_iterations_hit` only when >N and raise=false. Each Send invokes the verified compiled conditional body, retains dictionary outputs, validates every node return through the normal BaseNode path, and emits exactly one indexed result. Per-loop semaphore/verified scheduler bound cannot throttle other loops. Finalize waits for actual dispatched count, handles zero, sorts index and replaces full collected rather than adding the full list again. Keep local reducers internal and never expose aggregate list as node output dict. Recompute measured budget using selected body longest path and all actual synthetic costs.
- [ ] **Step 6: GREEN/review/commit.** Update legacy counter fixtures that read their own previous outputs to use the current cursor or explicitly declared state in this task, retaining the original termination assertions. `uv run pytest -m unit tests/unit/workflow/test_loop_node.py tests/unit/workflow/test_loop_parallel.py tests/unit/workflow/test_registry_nesting.py -v`, complete unit/lint/typecheck; `git commit -m "fix(workflow): isolate explicit conditional loop execution"`.

### Task 10: TC-FIX-01-10 — Uniform ref and callable Python save contracts

**Files:** Modify `app/workflow/validation.py`, `value_resolver.py` only if reusable syntax validation is needed, `api.py` only for correct issue projection; extend `tests/unit/workflow/test_validation_refs.py`, `test_validation.py`, `test_value_resolver.py`, `test_api.py`.

**Interfaces:** Preserve `validate_definition(defn, ctx) -> ValidationReport`, `extract_ref_paths(...) -> list[RefPath]`, runtime InvalidRefError/MissingRefError, and Python `main(**resolved)` invocation. Use Task 7 guaranteed-before facts plus per-site evaluation phase, not node ancestry alone.

- [ ] **Step 1: RED invalid-ref position matrix.** Parameterize `{"ref": []}`, `{"ref": "input.x"}`, empty/non-string segments and `${input..x}` across node inputs, nested HTTP body, prompt/messages, edge conditions left/right, loop items/while/exit_when and subworkflow inputs_mapping. Each validation aggregates REF_INVALID with exact DSL path/node/rule and never leaks an exception or original secret value. Ordinary business `{"ref": "literal", "other": 1}` is not a ref object; `$${input..x}` is escaped literal and not an invalid ref.

```python
@pytest.mark.parametrize("bad", [{"ref": []}, {"ref": "input.x"}, {"ref": ["input", ""]}, {"ref": ["input", 1]}])
def test_invalid_ref_is_reported_at_its_site(bad):
    defn = make_definition(nodes=[make_node("a", {"value": bad})])
    report = validate_definition(defn, ValidationContext())
    issue = next(issue for issue in report.issues if issue.code == "REF_INVALID")
    assert issue.path == ("nodes", "0", "inputs", "value")
    assert report.to_http_422()
```

- [ ] **Step 2: RED visibility matrix.** inputs self outputs→REF_NOT_GUARANTEED; post-node edge condition self outputs valid; conditional optional ancestor→REF_NOT_GUARANTEED; fan-out sibling→REF_SIBLING_INVISIBLE; after true join both guaranteed branches readable; normal loop late condition cursor/current mandatory output valid; precheck cursor/body refs→CHECK_BEFORE_FIRST_SCOPE; body scope, graph-cycle entry order and dynamic field depth remain enforced. For all eight new issue codes add API PUT 422 projection and positive valid counterparts, not only validation unit assertions.
- [ ] **Step 3: RED Python callable matrix.** Module-level synchronous main valid; nested main/class main/async main invalid; positional-only, *args, **kwargs invalid; ordinary + keyword-only arguments equal inputs keys valid; defaults do not permit missing input keys. Multiple top-level main, `main = ...`, annotated assignment, augmented assignment, deletion/import rebinding and top-level control-flow obvious rebinding rejected. Literal extra return keys retain the existing save failure; missing keys, wrong value types and dynamic returns remain guarded by central runtime output validation.

```python
@pytest.mark.parametrize("code, valid", [
    ("def main(*, value):\n    return {'result': value}", True),
    ("def main(value, /):\n    return {'result': value}", False),
    ("def outer():\n    def main(value):\n        return {'result': value}", False),
    ("def main(value):\n    return {'result': value}\nmain = 7", False),
    ("def main(value):\n    return {'result': value}\ndef main():\n    return {}", False),
])
def test_main_binding_must_match_the_callable_entry(code, valid):
    node = Node(key="a", type="python", config={"code": code}, inputs={"value": "x"},
                outputs=[FieldDef(key="result", type=FieldType.str)])
    report = validate_definition(make_definition(nodes=[node]), ValidationContext())
    python_errors = [issue for issue in report.issues if issue.code.startswith("PYTHON_")]
    assert bool(python_errors) is not valid
```

- [ ] **Step 4: Implement consistent walking and timing.** Traverse value sites recursively preserving path before syntax extraction; recognize ref dictionaries only with exact key set, catch syntax errors at each site into ValidationIssue and continue siblings. Share resolver syntax checks without removing runtime defense. Use phase-aware guarantees for inputs/edge/late-loop/preloop refs and specific-code precedence. For Python inspect `Module.body` for exactly one FunctionDef main, inspect args/kwonlyargs with no posonly/variadics, scan module-scope binding writes without treating nested unrelated function-local writes as top-level. Keep existing sandbox validation and runtime execute unchanged.
- [ ] **Step 5: GREEN/review/commit.** targeted matrices/API tests then full unit/lint/typecheck; `git commit -m "fix(workflow): validate references and python entrypoints before save"`.

### Task 11: TC-FIX-01-11 — Incremental timestamp migration and explicit history reset

**Files:** Modify `app/models/workflow_definition.py`, `app/models/workflow_run.py`; create `alembic/versions/s6b9d3f0a5c2_workflow_timestamp_alignment.py`, `scripts/reset_workflow_history.py`, `tests/integration/workflow/test_history_reset.py`, `test_workflow_timestamp_migration.py`; modify `alembic/env.py` only if workflow metadata registration is missing. Document operations in `docs/changelog/workflow-reimp/README.md`; update `pyproject.toml` and `uv.lock` if rich is not yet declared/installed (the baseline environment lacks rich).

**Interfaces:** `WorkflowVersionAsset.created_at` aware UTC. Workflow-owned created_at/updated_at/start/end columns match CONTRACT §4.17 TIMESTAMPTZ; do not globally alter BaseModel timestamps for unrelated modules. Script exposes `main() -> int`, private `_preflight(session: Session)`, `_reset_history(session: Session)` and reuses `sync_workflow_mirrors`. CLI `--env development|staging|production|test`, mutually exclusive `--dry-run`/`--apply`, default dry-run. No startup invocation.

- [ ] **Step 1: RED real migration tests.** On disposable PostgreSQL upgrade from current revision, seed definition business fields and UTC-naive timestamps, apply new revision, inspect information_schema/SQLAlchemy column timezone and retrieved UTC instants. Assert no definition rows/tables lost. The new revision depends on actual current head (baseline `r5a8c2e9d4f1`, verify immediately before creating). Upgrade never drops/recreates the three definition tables or deletes history.
- [ ] **Step 2: Implement narrow incremental DDL/ORM.** Add version created_at with aware UTC default and non-null fill; alter workflow timestamps using explicit `existing_column AT TIME ZONE 'UTC'` for legacy timestamp without timezone. Use `DateTime(timezone=True)` in ORM workflow models and aware default_factory, matching DB server default. List exact columns from CONTRACT and inspect schemas in test; avoid changing unrelated model bases.
- [ ] **Step 3: RED reset boundaries.** Seed two current workflows with multiple snapshots/runs/node runs and unrelated User/AgentApp/session sentinel rows. Capture current business model_dump with only version excluded. dry-run counts but changes zero rows/files. Malformed current child row and explicit subworkflow old pin block apply before deletion. Inject failure after historical deletes and assert whole transaction rolls back. Apply yields empty runs/node runs, exactly one version=1 correctly versioned body/hash per current workflow, unchanged business fields and unrelated sentinels, source comment and rebuild-time timestamp. Mirror failure after commit leaves valid DB baseline and reports retryable sync error. Assert second apply is documented destructive, not used for idempotency.

```python
assert after_business == before_business
assert count_rows(session, WorkflowRun) == 0
assert count_rows(session, WorkflowNodeRunAsset) == 0
assert [(row.workflow_id, row.version) for row in versions] == [(key, 1) for key in sorted(before_business)]
assert all(yaml.safe_load(row.body)["version"] == 1 for row in versions)
assert unrelated_after == unrelated_before
```

`count_rows` is a test-local top-level helper using `select(func.count()).select_from(model)`, not production functionality.
- [ ] **Step 4: Implement preflight and apply.** Declare/install rich via `uv add rich` if missing; do not fall back to plain print. Resolve environment before constructing DB connection, print sanitized target identity/counts/expected baseline+mirror counts via rich. Reconstruct every definition through three tables; reject unresolved/malformed rows and report workflow ID/field only. Enumerate explicit subworkflow version pins and block (no silent rebinding). Report affected AgentApp publication fingerprints without editing them. In a maintenance window with workflow writers/executors stopped, transact deletion order node_runs → runs → versions, set each current definition version=1, render/hash from assigned definition, insert immutable baseline with comment identifying reset and common UTC rebuild time. Commit once; rollback all on error. Then reload registry if an in-process registry is provided by the maintenance orchestration, otherwise require/recommend process restart because a standalone script cannot clear another running process's cache. Run shared sync after commit; mirror errors never roll DB back. Verify all postconditions and nonzero exit on failure.
- [ ] **Step 5: Verify isolated commands only.** With guarded disposable DB environment run migration test and reset integration test. Exercise `uv run python scripts/reset_workflow_history.py --env test --dry-run` and `--apply` only against seeded disposable DB after engine target assertion; never target development. Operational docs may show spec's proposed development commands but explicitly require stopped writers and intended target verification.
- [ ] **Step 6: GREEN/review/commit.** all targeted PostgreSQL tests + full unit/lint/typecheck. `git commit -m "fix(workflow): align timestamps and add explicit history rebuild"`.

### Task 12: TC-FIX-01-12 — Tracked examples, handoff and complete acceptance

**Files:** Modify affected tracked YAML under `app/workflow/config/examples/`; extend `tests/fixtures/workflow/fix01/`, `tests/unit/workflow/test_samples.py`, `test_samples_refs.py`, `test_loop_node.py`, `test_loop_parallel.py`, `tests/integration/workflow/test_examples.py`; update CONTRACT/P1/P2/P4/README/EXP documentation and create `docs/changelog/workflow-reimp/fix-01-acceptance.md`.

**Interfaces:** Consumes all predecessor contracts/evidence. Produces test/date/environment/result matrix, all 15 decisions mapped to owned tests, operational sync/reset instructions, and explicit P3–P8 boundaries. No new execution interface or business node.

- [ ] **Step 1: Adjust meaningful fixtures and expectations.** Add explicit body edges to previously implicit multi-member samples. Change old valid direct nesting tests to assert LOOP_NESTING_FORBIDDEN rather than deleting them; add separate task-child-loop compatibility fixture. Counter tests that relied on previous own outputs must use current index or declared state with an allowed test double; do not preserve forbidden cross-iteration output leakage. Keep essential fixtures tracked under tests/fixtures, not ignored config/user. Add YAML conditional body with two branch selections and exposed collected, unequal fan-out with loop branch, and malformed topology/ref fixture companions.
- [ ] **Step 2: Run full required acceptance in guarded environment.**

```bash
uv run pytest -m unit tests/unit/workflow
uv run pytest -m unit
uv run pytest -m integration tests/integration/workflow
uv run pytest -m unit tests/unit/workflow --cov=app.workflow --cov-branch --cov-report=term-missing --cov-report=json:/tmp/workflow-fix01-coverage.json
make lint
make typecheck
git diff --check
```

Do not accidentally run existing API integration fixtures against ambient settings; verify overrides before commands. Measure changed/new line coverage from coverage JSON and branch diff and require ≥80%; report total coverage separately. Run actual CONTRACT §10 `rg` gates, interpreting exit 1 as zero matches rather than an execution failure. Do not run paid LLM evals.
- [ ] **Step 3: Verify all fifteen decisions.** Acceptance report table maps decisions 1–15 from Fix-01 §2 to code/test names, actual commands, outcomes and date; include compiler-composition tests separately from native experiments. Include failure injection results for DB/registry/mirror, multi-session concurrency, all eight new 422 codes, timezone migration and reset apply/dry-run. Record any skipped test with reason; unresolved mandatory skips mean acceptance incomplete.
- [ ] **Step 4: Update truthful documentation.** Remove stale active claims, keep historical records labeled historical; mark DoD items only supported by new evidence. Document POST sync status examples, normal delete/recreate version behavior, manual reset maintenance/restart/sync sequence and publication fingerprint follow-up. P3 audit wiring remains P3; P4 full subworkflow mapping/pinning/depth remains P4; no P5–P8 implementation claim. Explicit conditional body, task boundary and baseline reset are the handoff topics.
- [ ] **Step 5: Whole-branch independent review and correction.** Reviewer reads approved Fix-01 and checks all task diffs/15 decisions, unresolved EXP gates, environment isolation, public signatures, Security/SSRF/provider preservation and Review Focus cases. Fix findings with targeted regression tests, rerun affected checks and then only checks justified by final changes.
- [ ] **Step 6: Commit and report evidence.** `git commit -m "test(workflow): complete fix01 regressions and acceptance handoff"`. Final report includes branch/current commit, tests/coverage, changed behavior, remaining P3–P8 boundaries, and explicitly whether real-target history reset was not performed. Do not merge/push/deploy unless separately requested.

## Plan self-review record

Coverage: Tasks 1/2 implement spec §§3/12; 3/4/5 implement §§4/5/6; 6 implements §7; 7/8 implement §8; 9 implements §9; 10 implements §10; 11 implements §11; 12 implements §§13/14 and tracked handoff. All twelve TC-FIX cards and five Review Focus tests have owners. Budget numeric coefficients are an explicit authorized experiment deliverable, not an assumed finding. Final compiler-private signatures are constrained by that deliverable; every frozen public signature is retained. No production or target-data modification is part of writing this plan.

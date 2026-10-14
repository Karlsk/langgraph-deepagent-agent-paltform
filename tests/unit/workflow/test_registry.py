"""Unit tests for the v2 WorkflowRegistry execute chain (CONTRACT §4.11, spec-p2 TC-P2-03).

Covers: RunResult's new columns, register/query/delete over the
(id, version)-keyed compile cache, the frozen six-step execute order
(version-pinned resolution -> build_initial_state -> recorder.start_run ->
invoke with recursion_limit -> projected output -> recorder.finish_run),
RunContext transparency for nested runs, and the v2-only directory loader.
Zero network / LLM / external services; the probe node type comes from
``test_graph_builder``.
"""

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from app.workflow import dsl
from app.workflow.cli import build_registry
from app.workflow.graph_builder import GraphBuilder, _compiled_budget
from app.workflow.models import ExecutionLog, WorkflowNotFoundError
from app.workflow.nodes.base import RunLogCollectorLike, get_run_collector
from app.workflow.ports import NodeDeps, RunContext, RunRecorder
from app.workflow.registry import (
    RunLogCollector,
    RunResult,
    WorkflowRegistry,
    load_definitions_from_dir,
)
from app.workflow.var_pool import VarPool
from tests.unit.workflow.test_graph_builder import ProbeNode, make_definition, make_node

pytestmark = pytest.mark.unit


def make_log(node_name: str, *, timestamp: datetime | None = None) -> ExecutionLog:
    """Build a minimal ExecutionLog entry for collector/result tests."""
    return ExecutionLog(
        node_name=node_name,
        node_type="probe",
        timestamp=timestamp if timestamp is not None else datetime.now(),
        input_data={},
        output_data={},
        execution_time_ms=1.0,
    )


class _RecordingRecorder(RunRecorder):
    """RunRecorder test double capturing every call (spec-p3 port shape)."""

    def __init__(self) -> None:
        self.started: list[RunContext] = []
        self.finished: list[tuple[str, RunResult]] = []

    def start_run(self, ctx: RunContext) -> None:
        self.started.append(ctx)

    def finish_run(self, run_id: str, result: RunResult) -> None:
        self.finished.append((run_id, result))

    def start_node(self, run_id: str, node_key: str, node_type: str, inputs: dict) -> None:
        pass  # P3 wires per-node recording

    def finish_node(self, run_id: str, node_key: str, outputs: dict | None, error: str | None, meta: Any) -> None:
        pass  # P3 wires per-node recording


# --- RunResult / RunLogCollector -------------------------------------------------


def test_run_result_frozen_duration_and_new_columns() -> None:
    """RunResult is immutable; workflow_version/root_run_id default to 1/'' (v1 shape + two columns)."""
    started = datetime(2026, 9, 23, 12, 0, 0)
    finished = started + timedelta(milliseconds=250)
    result = RunResult(
        workflow_id="wf_test",
        run_id="a" * 32,
        output={"done": True},
        execution_logs=[],
        started_at=started,
        finished_at=finished,
    )
    assert result.duration_ms == pytest.approx(250.0)
    assert result.workflow_version == 1
    assert result.root_run_id == ""
    with pytest.raises(FrozenInstanceError):
        result.workflow_id = "other"  # type: ignore[misc]


def test_collector_add_and_collect_sorted() -> None:
    """collect() returns a timestamp-sorted copy; the internal list is untouched."""
    collector = RunLogCollector(run_id="r1")
    late = make_log("late", timestamp=datetime(2026, 9, 23, 12, 0, 2))
    early = make_log("early", timestamp=datetime(2026, 9, 23, 12, 0, 1))
    collector.add(late)
    collector.add(early)
    sorted_logs = collector.collect()
    assert [log.node_name for log in sorted_logs] == ["early", "late"]
    assert collector.collect() is not sorted_logs


def test_collector_is_run_log_collector_like() -> None:
    """RunLogCollector satisfies the run-scoped collector protocol (H3)."""
    assert isinstance(RunLogCollector(run_id="r1"), RunLogCollectorLike)


# --- register / query / delete ----------------------------------------------------


def test_register_and_get() -> None:
    """register_workflow stores the definition; get/has/list see it before any run."""
    registry = WorkflowRegistry()
    defn = make_definition()
    assert registry.register_workflow(defn) == "wf_test"
    assert registry.has_workflow("wf_test")
    assert registry.list_workflows() == ["wf_test"]
    assert registry.get_workflow("wf_test") is not None
    assert registry.get_workflow_definition("wf_test") == defn
    assert registry.get_workflow_definition("wf_test") is not defn
    assert registry.get_node_by_name("wf_test", "a") is not None
    assert registry.get_registry_stats() == {"workflow_count": 1, "workflow_ids": ["wf_test"], "node_count": 1}


def test_register_with_frozen_defn_keyword_executes() -> None:
    """The documented defn keyword registers a runnable definition."""
    registry = WorkflowRegistry()
    defn = make_definition(
        outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
        result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
    )

    assert registry.register_workflow(defn=defn) == "wf_test"
    assert registry.get_workflow_definition("wf_test") == defn
    result = registry.execute_workflow("wf_test", {})
    assert result.status == "success"
    assert result.output == {"value": "from_a"}


def test_register_uncompiled_executes_lazily_and_caches_the_compile() -> None:
    """register_uncompiled stores the definition only; the first execute compiles once (cache key (id, version))."""
    registry = WorkflowRegistry()
    defn = make_definition(
        outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
        result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
    )
    registry.register_uncompiled(defn)
    assert registry.has_workflow("wf_test")

    builds: list[dsl.WorkflowDefinition] = []
    original = GraphBuilder.build_graph

    def spy(builder: GraphBuilder, d: dsl.WorkflowDefinition, **kwargs: Any) -> Any:
        builds.append(d)
        return original(builder, d, **kwargs)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(GraphBuilder, "build_graph", spy)
        first = registry.execute_workflow("wf_test", {})
        second = registry.execute_workflow("wf_test", {})
    assert first.status == "success"
    assert first.output == {"value": "from_a"}
    assert second.output == {"value": "from_a"}
    assert len(builds) == 1


def test_delete_workflow_drops_definition_and_cached_compiles() -> None:
    """delete_workflow stays the sole deletion entry: definition + every version cache entry."""
    registry = WorkflowRegistry()
    registry.register_workflow(make_definition())
    registry.execute_workflow("wf_test", {})
    assert registry.delete_workflow("wf_test") is True
    assert not registry.has_workflow("wf_test")
    assert registry.get_workflow_definition("wf_test") is None
    with pytest.raises(WorkflowNotFoundError):
        registry.execute_workflow("wf_test", {})
    assert registry.delete_workflow("wf_test") is False


def test_no_unregister_api() -> None:
    """H7 guard: the sole deletion entry is delete_workflow; no unregister_workflow exists."""
    assert hasattr(WorkflowRegistry(), "unregister_workflow") is False


def test_query_lenient_returns_for_unknown_id() -> None:
    """Query APIs other than get/execute return empty values for unknown ids."""
    registry = WorkflowRegistry()
    assert registry.get_workflow_definition("missing") is None
    assert registry.get_node_by_name("missing", "a") is None
    with pytest.raises(WorkflowNotFoundError):
        registry.get_workflow("missing")


# --- version pinning ---------------------------------------------------------------


def test_re_register_new_version_recompiles_and_old_pin_stays_cached() -> None:
    """A bumped version compiles fresh; an explicit old version still runs the cached graph."""
    registry = WorkflowRegistry()
    first = make_definition(
        outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
        result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
    )
    first.version = 1
    registry.register_workflow(first)
    assert registry.execute_workflow("wf_test", {}).output == {"value": "from_a"}

    second = make_definition(
        nodes=[make_node("a", inputs={"value": "v2"})],
        outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
        result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
    )
    second.version = 2
    registry.register_workflow(second)

    latest = registry.execute_workflow("wf_test", {})
    pinned = registry.execute_workflow("wf_test", {}, version=1)
    assert latest.output == {"value": "v2"}
    assert latest.workflow_version == 2
    assert pinned.output == {"value": "from_a"}
    assert pinned.workflow_version == 1


def test_execute_unknown_version_raises() -> None:
    """A version that was never compiled and is not latest is a NotFound, not a silent fallback."""
    registry = WorkflowRegistry()
    registry.register_workflow(make_definition())
    with pytest.raises(WorkflowNotFoundError, match="99"):
        registry.execute_workflow("wf_test", {}, version=99)


def test_register_same_version_drops_stale_cache_entry() -> None:
    """Re-registering under the same version invalidates the cached compile of that key."""
    registry = WorkflowRegistry()
    outputs = [dsl.FieldDef(key="value", type=dsl.FieldType.str)]
    registry.register_workflow(
        make_definition(outputs=outputs, result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}})
    )
    assert registry.execute_workflow("wf_test", {}).output == {"value": "from_a"}
    registry.register_workflow(
        make_definition(
            nodes=[make_node("a", inputs={"value": "fresh"})],
            outputs=outputs,
            result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
        )
    )
    assert registry.execute_workflow("wf_test", {}).output == {"value": "fresh"}


# --- execute chain ------------------------------------------------------------------


def test_execute_returns_projected_run_result() -> None:
    """Success path: projected output, hex run_id, version/root columns, logs cover executed nodes."""
    registry = WorkflowRegistry()
    defn = make_definition(
        nodes=[make_node("a"), make_node("b", inputs={"value": {"ref": ["nodes", "a", "outputs", "value"]}})],
        edges=[dsl.Edge(source="a", target="b"), dsl.Edge(source="b", target="END")],
        outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
        result_bindings={"b": {"value": {"ref": ["nodes", "b", "outputs", "value"]}}},
    )
    registry.register_workflow(defn)
    result = registry.execute_workflow("wf_test", {})
    assert result.status == "success"
    assert result.workflow_id == "wf_test"
    assert len(result.run_id) == 32
    uuid.UUID(result.run_id)
    assert result.root_run_id == result.run_id
    assert result.workflow_version == defn.version
    assert result.duration_ms >= 0
    assert result.output == {"value": "from_a"}
    assert {log.node_name for log in result.execution_logs} == {"a", "b"}


def test_execute_unknown_workflow_raises() -> None:
    """Unknown workflow_id raises WorkflowNotFoundError (CONTRACT §5)."""
    with pytest.raises(WorkflowNotFoundError):
        WorkflowRegistry().execute_workflow("missing", {})


def test_execute_input_contract_violation_fails_the_run() -> None:
    """A payload violating the inputs contract becomes a failed RunResult naming the keys."""
    registry = WorkflowRegistry()
    registry.register_workflow(make_definition(inputs=[dsl.FieldDef(key="q", type=dsl.FieldType.str)]))
    result = registry.execute_workflow("wf_test", {"unexpected": 1})
    assert result.status == "failed"
    assert "missing required input keys" in (result.error_message or "")


def test_execute_failure_returns_failed_result_and_resets_collector() -> None:
    """Node exceptions are caught: status='failed', error_message set, ContextVar reset (S11)."""
    registry = WorkflowRegistry()
    registry.register_workflow(
        make_definition(nodes=[make_node("a", inputs={"value": {"ref": ["nodes", "nope", "outputs", "x"]}})])
    )
    result = registry.execute_workflow("wf_test", {})
    assert result.status == "failed"
    assert "MissingRefError" in (result.error_message or "")
    assert get_run_collector() is None


def test_collector_reset_after_run() -> None:
    """ContextVar must not leak: no collector active after execution (S11)."""
    registry = WorkflowRegistry()
    registry.register_workflow(make_definition())
    registry.execute_workflow("wf_test", {})
    assert get_run_collector() is None


def test_execute_holds_no_per_workflow_run_lock() -> None:
    """TC-P3-07 white-box guard: execution is lock-free; the meta lock guards only the maps."""
    registry = WorkflowRegistry()
    assert not hasattr(registry, "_run_locks")
    assert not hasattr(registry, "_get_run_lock")


def test_recorder_receives_start_and_finish_with_full_context() -> None:
    """Recorder port: start_run before invoke with kind/version/root, finish_run with the result."""
    recorder = _RecordingRecorder()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(make_definition())
    result = registry.execute_workflow("wf_test", {})
    assert len(recorder.started) == 1
    ctx = recorder.started[0]
    assert ctx.run_id == result.run_id
    assert ctx.workflow_id == "wf_test"
    assert ctx.workflow_version == result.workflow_version
    assert ctx.kind == "task"
    assert ctx.trigger == "api"
    assert ctx.root_run_id == result.run_id
    assert recorder.finished == [(result.run_id, result)]


def test_recorder_finishes_even_when_the_run_fails() -> None:
    """A failed run still reaches finish_run so the audit row closes."""
    recorder = _RecordingRecorder()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(make_definition(nodes=[make_node("a", inputs={"value": 7})]))
    result = registry.execute_workflow("wf_test", {})
    assert result.status == "failed"
    assert recorder.finished == [(result.run_id, result)]


def test_run_ctx_passthrough_keeps_caller_fields_and_pins_run_id() -> None:
    """A host-provided run_ctx keeps its run_id/session fields; kind/version come from the defn."""
    recorder = _RecordingRecorder()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(make_definition())
    ctx = RunContext(run_id="f" * 32, workflow_id="wf_test", session_id="sess-1")
    result = registry.execute_workflow("wf_test", {}, run_ctx=ctx)
    assert result.run_id == "f" * 32
    assert result.root_run_id == "f" * 32
    assert recorder.started[0].session_id == "sess-1"
    assert recorder.started[0].kind == "task"
    assert recorder.started[0].workflow_version == 1


def test_run_ctx_root_run_id_is_preserved_not_rewritten() -> None:
    """A pre-set root_run_id (continuation runs) survives the context build."""
    recorder = _RecordingRecorder()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(make_definition())
    ctx = RunContext(run_id="c" * 32, workflow_id="wf_test", root_run_id="r" * 32)
    result = registry.execute_workflow("wf_test", {}, run_ctx=ctx)
    assert result.root_run_id == "r" * 32


def test_secrets_resolve_from_process_env() -> None:
    """Secret refs resolve against os.environ at execute time (V-04 default host keying)."""
    registry = WorkflowRegistry()
    defn = make_definition(
        nodes=[make_node("a", inputs={"value": {"ref": ["secrets", "token"]}})],
        secrets={"token": dsl.SecretRef(env="WF_TEST_TOKEN")},
        outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
        result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
    )
    registry.register_workflow(defn)
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("WF_TEST_TOKEN", "s3cret-value")
        result = registry.execute_workflow("wf_test", {})
    assert result.output == {"value": "s3cret-value"}


def test_missing_secret_source_fails_the_run_without_echoing_values() -> None:
    """A missing env source fails with ConfigError naming the source, never the value."""
    registry = WorkflowRegistry()
    registry.register_workflow(make_definition(secrets={"token": dsl.SecretRef(env="WF_TEST_MISSING_SOURCE")}))
    result = registry.execute_workflow("wf_test", {})
    assert result.status == "failed"
    assert "WF_TEST_MISSING_SOURCE" in (result.error_message or "")


# --- NodeDeps self-injection --------------------------------------------------------


def test_registry_binds_its_own_run_nested_into_deps() -> None:
    """NodeDeps.workflow_runner is the registry's bound _run_nested (self-injection, §4.12)."""
    registry = WorkflowRegistry()
    assert registry._deps.workflow_runner == registry._run_nested  # noqa: SLF001


def test_node_deps_reach_nodes_through_the_builder() -> None:
    """S20: a chat_model_factory injected via NodeDeps reaches the compiled llm node."""
    sentinel = object()
    registry = WorkflowRegistry(deps=NodeDeps(chat_model_factory=sentinel))
    defn = dsl.WorkflowDefinition(
        workflow_id="wf_llm",
        entry_point="ask",
        nodes=[dsl.Node(key="ask", type="llm", inputs={"user_prompt": "hello"})],
        edges=[dsl.Edge(source="ask", target="END")],
    )
    registry.register_workflow(defn)
    node = registry.get_node_by_name("wf_llm", "ask")
    assert node is not None
    assert node.deps is not None
    assert node.deps.chat_model_factory is sentinel
    assert node.deps.workflow_runner == registry._run_nested


# --- load_definitions_from_dir (v2-only) ---------------------------------------------


_DSL_YAML = """schema_version: "2"
workflow_id: {workflow_id}
kind: task
entry_point: start
outputs:
  - key: value
    type: str
nodes:
  - key: start
    type: probe
    inputs:
      value: fixed
    outputs:
      - key: value
        type: str
  - key: result
    type: output
    config: {{}}
    inputs:
      value: {{ref: [nodes, start, outputs, value]}}
    outputs:
      - key: value
        type: str
edges:
  - source: start
    target: result
  - source: result
    target: END
"""


def test_load_definitions_from_dir_v2_only(tmp_path: Path) -> None:
    """Recursive scan of *.yaml/*.yml in file-name order; every file must be schema-2."""
    (tmp_path / "b.yml").write_text(_DSL_YAML.format(workflow_id="wf_b"), encoding="utf-8")
    (tmp_path / "notes.txt").write_text("not a workflow", encoding="utf-8")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "a.yaml").write_text(_DSL_YAML.format(workflow_id="wf_a"), encoding="utf-8")
    definitions = load_definitions_from_dir(tmp_path)
    assert [definition.workflow_id for definition in definitions] == ["wf_a", "wf_b"]
    assert all(definition.schema_version == "2" for definition in definitions)


def test_load_definitions_rejects_non_dsl_file(tmp_path: Path) -> None:
    """A file without schema_version "2" fails fast with the path (v1 loader retired)."""
    (tmp_path / "legacy.yaml").write_text("workflow_id: wf_legacy\nentry_point: n\n", encoding="utf-8")
    with pytest.raises(ValueError, match=str(tmp_path / "legacy.yaml")):
        load_definitions_from_dir(tmp_path)


def test_load_definitions_bad_dsl_file_fails_fast(tmp_path: Path) -> None:
    """A schema-2 file violating the model raises ValueError with the path."""
    bad = tmp_path / "bad_dsl.yaml"
    bad.write_text('schema_version: "2"\nworkflow_id: wf_bad\nentry_point: start\nnodes: []\n', encoding="utf-8")
    with pytest.raises(ValueError, match=str(bad)):
        load_definitions_from_dir(tmp_path)


def test_load_definitions_empty_dir_returns_empty_list(tmp_path: Path) -> None:
    """Empty (or missing) directory yields an empty list."""
    assert load_definitions_from_dir(tmp_path / "nowhere") == []
    assert load_definitions_from_dir(tmp_path) == []


def test_build_registry_forwards_deps(tmp_path: Path) -> None:
    """cli.build_registry wraps the factory into NodeDeps for the composition root (S20)."""
    sentinel = object()
    registry = build_registry(tmp_path, user_dir=tmp_path, chat_model_factory=sentinel)  # type: ignore[arg-type]
    assert registry._deps.chat_model_factory is sentinel  # noqa: SLF001


def test_build_registry_registers_dsl_files(tmp_path: Path) -> None:
    """schema-2 YAMLs land in the registry and are executable end to end."""
    (tmp_path / "demo.yaml").write_text(_DSL_YAML.format(workflow_id="wf_demo"), encoding="utf-8")
    registry = build_registry(tmp_path, user_dir=tmp_path / "no-user-dir")
    assert registry.list_workflows() == ["wf_demo"]
    result = registry.execute_workflow("wf_demo", {})
    assert result.output == {"value": "fixed"}


@pytest.mark.parametrize("eager", [False, True])
def test_registered_definition_and_queries_are_detached(eager: bool) -> None:
    """Caller and query mutations cannot change a registered graph's configuration."""
    registry = WorkflowRegistry()
    definition = make_definition().model_copy(update={"config": {"values": [1]}})
    register = registry.register_workflow if eager else registry.register_uncompiled
    register(definition)
    definition.config["values"].append(2)
    for query in (registry.get_workflow_definition, registry.get_uncompiled):
        view = query("wf_test")
        assert view is not None
        assert view.config == {"values": [1]}
        view.config["values"].append(3)
    assert registry.get_workflow_definition("wf_test").config == {"values": [1]}


def test_unchanged_authoritative_refresh_reuses_successful_compile(monkeypatch: pytest.MonkeyPatch) -> None:
    """Repeated refresh of an unchanged DB definition must not rebuild working nodes."""
    registry = WorkflowRegistry()
    definition = make_definition()
    registry.register_uncompiled(definition)
    builds = []
    original = GraphBuilder.build_graph

    def build(builder: GraphBuilder, definition: dsl.WorkflowDefinition, **kwargs: Any) -> Any:
        builds.append(definition.version)
        return original(builder, definition, **kwargs)

    monkeypatch.setattr(GraphBuilder, "build_graph", build)
    assert registry.execute_workflow("wf_test", {}).status == "success"
    registry.register_uncompiled(definition.model_copy(deep=True))
    assert registry.execute_workflow("wf_test", {}).status == "success"
    assert builds == [1]


def test_failed_compile_can_retry_and_concurrent_first_use_shares_complete_graph(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed build poisons no cache; simultaneous callers see one complete success."""
    registry = WorkflowRegistry()
    registry.register_uncompiled(
        make_definition(
            outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
            result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
        )
    )
    original = GraphBuilder.build_graph
    attempts: list[int] = []
    start = Barrier(4)

    def build(builder: GraphBuilder, definition: dsl.WorkflowDefinition, **kwargs: Any) -> Any:
        attempts.append(definition.version)
        if len(attempts) == 1:
            raise RuntimeError("plugin temporarily unavailable")
        return original(builder, definition, **kwargs)

    def execute() -> RunResult:
        start.wait(timeout=5)
        return registry.execute_workflow("wf_test", {})

    monkeypatch.setattr(GraphBuilder, "build_graph", build)
    with pytest.raises(RuntimeError, match="temporarily unavailable"):
        registry.execute_workflow("wf_test", {})
    assert registry.get_node_by_name("wf_test", "a") is None
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(execute) for _ in range(4)]
        results = [future.result(timeout=10) for future in futures]
    assert all(result.status == "success" and result.output == {"value": "from_a"} for result in results)
    assert attempts == [1, 1]


def test_eager_failed_replacement_keeps_previous_definition_and_graph(monkeypatch: pytest.MonkeyPatch) -> None:
    """Explicit eager registration publishes only a completely built replacement."""
    registry = WorkflowRegistry()
    registry.register_workflow(
        make_definition(
            outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
            result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
        )
    )
    replacement = make_definition().model_copy(update={"version": 2})
    with monkeypatch.context() as changes:
        changes.setattr(GraphBuilder, "build_graph", lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("bad")))
        with pytest.raises(ValueError, match="bad"):
            registry.register_workflow(replacement)
    result = registry.execute_workflow("wf_test", {})
    assert result.workflow_version == 1
    assert result.output == {"value": "from_a"}


def test_resolved_build_keeps_default_created_cycle_budget_after_replacement(monkeypatch: pytest.MonkeyPatch) -> None:
    """A run already resolved before publication keeps its exact older graph ledger."""
    calls: list[str] = []
    execute = ProbeNode.execute

    def observed(node: ProbeNode, pool: VarPool) -> dict[str, Any]:
        calls.append(node.key)
        if node.key == "a":
            return {"round": calls.count("a")}
        return execute(node, pool)

    monkeypatch.setattr(ProbeNode, "execute", observed)
    defn = make_definition(
        max_cycles=10,
        nodes=[
            make_node("a", {}, [dsl.FieldDef(key="round", type=dsl.FieldType.int)]),
            make_node("b"),
            make_node("finish"),
        ],
        outputs=[dsl.FieldDef(key="value")],
        edges=[
            dsl.Edge(
                source="a",
                target="finish",
                condition=dsl.ConditionTree(op="ge", left={"ref": ["nodes", "a", "outputs", "round"]}, right=10),
            ),
            dsl.Edge(source="b", target="a"),
            dsl.Edge(source="finish", target="END"),
        ],
        result_bindings={"finish": {"value": {"ref": ["nodes", "finish", "outputs", "value"]}}},
    )
    recorder = _RecordingRecorder()
    registry = WorkflowRegistry(no_match_policy="default", recorder=recorder)
    registry.register_workflow(defn, default_edges={"a": "b"})
    earlier = registry.get_workflow(defn.workflow_id)

    def replace_after_resolution(ctx: RunContext) -> None:
        recorder.started.append(ctx)
        registry.register_workflow(defn, default_edges={"a": "finish"})

    monkeypatch.setattr(recorder, "start_run", replace_after_resolution)
    outcome = registry.execute_workflow(defn.workflow_id, {})
    assert outcome.status == "success", outcome.error_message
    assert calls.count("a") == 10
    assert outcome.output == {"value": "from_finish"}
    later = registry.get_workflow(defn.workflow_id)
    assert earlier is not later
    # Two variants share an id/version but retain different actual routing graphs.
    with _compiled_budget(earlier):
        assert registry._builder.recursion_limit(defn) == 23
    with _compiled_budget(later):
        assert registry._builder.recursion_limit(defn) == 5
    assert registry._builder.recursion_limit(defn) == 5
    calls.clear()
    assert registry.execute_workflow(defn.workflow_id, {}).status == "success"
    assert calls.count("a") == 1


def test_compiled_budget_binding_resets_after_failure_and_is_thread_local() -> None:
    """Concurrent budget evaluations cannot overwrite or leak a graph binding."""
    small = make_definition()
    large = make_definition(nodes=[make_node("a"), make_node("b")], edges=[dsl.Edge(source="a", target="b")])
    builder = GraphBuilder()
    builds = [builder.build_graph(small), builder.build_graph(large)]
    barrier = Barrier(2)

    def budget(index: int) -> int:
        with _compiled_budget(builds[index].compiled_graph):
            barrier.wait(timeout=5)
            return builder.recursion_limit(small)

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert list(executor.map(budget, [0, 1])) == [2, 3]
    with pytest.raises(RuntimeError, match="failed calculation"):
        with _compiled_budget(builds[1].compiled_graph):
            assert builder.recursion_limit(small) == 3
            raise RuntimeError("failed calculation")
    assert builder.recursion_limit(small) == 2

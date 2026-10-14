"""Immutable selected versions must survive publication and cold compilation."""

from collections.abc import Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from threading import Event
from typing import Any

import pytest
import yaml
from pydantic import ValidationError
from pydantic_core import PydanticSerializationError

from app.workflow.cli import build_registry
from app.workflow.dsl import ConditionOp, ConditionTree, Edge, FieldDef, FieldType, Node, WorkflowDefinition
from app.workflow.models import NestedWorkflowError
from app.workflow.nodes.python_node import PythonNode
from app.workflow.ports import RunContext
from app.workflow.registry import _ACTIVE_DEFINITION, RunResult, WorkflowRegistry
from tests.unit.workflow.p4_fixtures import caller, leaf
from tests.unit.workflow.test_registry_nesting import _RecordingRecorder

pytestmark = pytest.mark.unit


def test_explicit_old_version_survives_new_registration() -> None:
    """Explicit old version survives new registration."""
    registry = WorkflowRegistry()
    registry.register_uncompiled(leaf(version=1, value="old"))
    registry.register_uncompiled(leaf(version=2, value="new"))
    registry.register_workflow(caller(pin=1))
    result = registry.execute_workflow("parent", {})
    assert result.status == "success", result.error_message
    assert result.output == {"value": "old"}


@pytest.mark.parametrize("parallel", [False, True])
def test_one_parent_uses_two_versions_in_distinct_channels(parallel: bool) -> None:
    """One parent uses two versions in distinct channels."""
    parent = caller()
    first = parent.nodes[0]
    first.key = "old"
    second = first.model_copy(deep=True)
    second.key = "new"
    second.config["version"] = 2
    field = FieldDef(key="values", type=FieldType.list)
    end = Node(
        key="finish",
        type="python",
        outputs=[field],
        inputs={
            "old": {"ref": ["nodes", "old", "outputs", "value"]},
            "new": {"ref": ["nodes", "new", "outputs", "value"]},
        },
        config={"sandboxed": False, "code": "def main(old, new):\n    return {'values': [old, new]}"},
    )
    parent.outputs = [field]
    parent.nodes = [first, second, end]
    parent.entry_point = "old"
    parent.edges = [Edge(source="old", target="new"), Edge(source="new", target="finish")]
    if parallel:
        start = leaf().nodes[0].model_copy(deep=True)
        start.key = "start"
        parent.nodes.insert(0, start)
        parent.entry_point = "start"
        parent.edges = [
            Edge(source="start", target="old"),
            Edge(source="start", target="new"),
            Edge(source="old", target="finish"),
            Edge(source="new", target="finish"),
        ]
    parent.nodes.append(
        Node(
            key="result",
            type="output",
            inputs={"values": {"ref": ["nodes", "finish", "outputs", "values"]}},
            outputs=[field.model_copy(deep=True)],
        )
    )
    parent.edges.append(Edge(source="finish", target="result"))
    recorder = _RecordingRecorder()
    registry = WorkflowRegistry(recorder=recorder)
    for definition in (leaf(value="old"), leaf(version=2, value="new"), parent):
        registry.register_uncompiled(definition)
    result = registry.execute_workflow("parent", {})
    assert result.status == "success", result.error_message
    assert result.output == {"values": ["old", "new"]}
    children = [ctx for ctx in recorder.started if ctx.workflow_id == "child"]
    assert sorted(ctx.workflow_version for ctx in children) == [1, 2]
    assert sorted(yaml.safe_load(ctx.definition_snapshot)["version"] for ctx in children) == [1, 2]


def test_unpinned_call_fails_before_child_starts() -> None:
    """Unpinned call fails before child starts."""
    recorder = _RecordingRecorder()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_uncompiled(leaf())
    registry.register_uncompiled(caller(pin=None))
    result = registry.execute_workflow("parent", {})
    assert result.status == "failed"
    assert "pinned version" in (result.error_message or "")
    assert [ctx.workflow_id for ctx in recorder.started] == ["parent"]


@pytest.mark.parametrize("child_id", ["../child", "inner child", "a" * 65])
def test_offline_parent_rejects_invalid_child_id_before_child_business(child_id: str) -> None:
    """Offline registry construction must share the save-time child ID rule."""
    recorder = _RecordingRecorder()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_uncompiled(leaf(child_id))
    registry.register_uncompiled(caller(child_id=child_id))

    with pytest.raises(ValidationError, match="workflow_id"):
        registry.execute_workflow("parent", {})
    assert recorder.started == []


def test_stale_historical_node_contract_uses_selected_child_contract() -> None:
    """Stale historical node contract uses selected child contract."""
    parent = caller()
    parent.nodes[0].outputs = [FieldDef(key="value", type=FieldType.int)]
    registry = WorkflowRegistry()
    registry.register_uncompiled(leaf(value="old"))
    registry.register_workflow(parent)
    result = registry.execute_workflow("parent", {})
    assert result.status == "success", result.error_message
    assert result.output == {"value": "old"}
    assert registry.get_workflow_definition("parent") == parent


def test_active_run_keeps_parent_and_child_facts(monkeypatch: pytest.MonkeyPatch) -> None:
    """Active run keeps parent and child facts."""
    entered, release = Event(), Event()
    registry = WorkflowRegistry()
    parent = caller()
    start = leaf().nodes[0].model_copy(deep=True)
    start.key = "pause"
    parent.nodes.insert(0, start)
    parent.entry_point = "pause"
    parent.edges.insert(0, Edge(source="pause", target="call_child"))
    registry.register_uncompiled(leaf(value="old"))
    registry.register_uncompiled(parent)
    execute = PythonNode.execute

    def block(node: PythonNode, pool: Any) -> dict[str, Any]:
        if node.key == "pause":
            entered.set()
            assert release.wait(5)
        return execute(node, pool)

    monkeypatch.setattr(PythonNode, "execute", block)
    with ThreadPoolExecutor() as executor:
        future = executor.submit(registry.execute_workflow, "parent", {})
        try:
            assert entered.wait(5)
            registry.register_uncompiled(leaf(value="replaced same version"))
            registry.register_uncompiled(leaf(version=2, value="new"))
            registry.register_uncompiled(caller(version=2, pin=2))
        finally:
            release.set()
        result = future.result(5)
    assert result.status == "success", result.error_message
    assert result.output == {"value": "old"}
    assert registry.execute_workflow("parent", {}).output == {"value": "new"}


def test_cli_loads_parent_before_two_child_versions(tmp_path: Path) -> None:
    """Cli loads parent before two child versions."""
    for name, definition in (
        ("a_parent", caller()),
        ("b_old", leaf(value="old")),
        ("c_new", leaf(version=2, value="new")),
    ):
        (tmp_path / f"{name}.yaml").write_text(yaml.safe_dump(definition.model_dump(mode="json")))
    registry = build_registry(tmp_path, user_dir=tmp_path / "missing")
    assert registry.execute_workflow("parent", {}).output == {"value": "old"}


def test_cli_rejects_conflicting_duplicate_version(tmp_path: Path) -> None:
    """Cli rejects conflicting duplicate version."""
    for name, definition in (("a", leaf(value="old")), ("b", leaf(value="conflict"))):
        (tmp_path / f"{name}.yaml").write_text(yaml.safe_dump(definition.model_dump(mode="json")))
    with pytest.raises(ValueError, match="conflicting.*version"):
        build_registry(tmp_path, user_dir=tmp_path / "missing")


def test_historical_outputs_full_contract_and_cache_view_are_isolated() -> None:
    """Historical outputs full contract and cache view are isolated."""
    old = leaf()
    contract = FieldDef(
        key="value",
        type=FieldType.object,
        description="snapshot contract",
        fields=[
            FieldDef(key="name", type=FieldType.str, required=False, default="old", description="nested"),
        ],
    )
    old.outputs = [contract]
    old.nodes[0].outputs = [contract.model_copy(deep=True)]
    old.nodes[1].outputs = [contract.model_copy(deep=True)]
    old.nodes[0].config["code"] = "def main():\n    return {'value': {'name': 'old'}}"
    parent = caller()
    parent.outputs = [contract.model_copy(deep=True)]
    parent.nodes[1].outputs = [contract.model_copy(deep=True)]
    parent.nodes[0].outputs = [FieldDef(key="stale", type=FieldType.str)]
    registry = WorkflowRegistry()
    registry.register_uncompiled(old)
    registry.register_workflow(parent)
    assert registry.execute_workflow("parent", {}).output == {"value": {"name": "old"}}
    compiled = registry.get_node_by_name("parent", "call_child")
    assert compiled is not None and compiled.outputs == [contract]
    original = {("parent", 1): parent.model_copy(deep=True), ("child", 1): old.model_copy(deep=True)}
    facts = {("parent", 1): parent, ("child", 1): old}
    with registry._selected_versions(facts, root=("parent", 1)):
        old.nodes[0].config["code"] = "def main():\n    return {'value': {'name': 'mutated'}}"
        assert registry.execute_workflow("parent", {}).output == {"value": {"name": "old"}}
    assert registry.get_workflow_definition("child") == original[("child", 1)]
    assert registry.get_workflow_definition("parent") == original[("parent", 1)]
    registry.register_uncompiled(leaf(version=2, value="different contract"))
    registry.register_uncompiled(caller(version=2, pin=2))
    assert registry.execute_workflow("parent", {}).output == {"value": "different contract"}
    assert registry.get_node_by_name("parent", "call_child").outputs == leaf().outputs
    with registry._selected_versions(original, root=("parent", 1)):
        assert registry.execute_workflow("parent", {}).output == {"value": {"name": "old"}}
    assert original[("parent", 1)].nodes[0].outputs[0].key == "stale"


@pytest.mark.parametrize("missing", [False, True])
def test_selected_child_contract_is_enforced_by_central_node_gate(missing: bool) -> None:
    """A permissive child node cannot bypass the selected workflow output contract."""
    child = leaf()
    child.nodes[0].outputs = [FieldDef(key="value", type=FieldType.str, required=False)]
    child.nodes[0].config["code"] = (
        "def main():\n    return {}" if missing else "def main():\n    return {'value': 123}"
    )
    parent = caller()
    parent.nodes[0].outputs = []  # Historical empty declarations cannot exempt this call.
    registry = WorkflowRegistry()
    for definition in (child, parent):
        registry.register_uncompiled(definition)
    result = registry.execute_workflow("parent", {})
    assert result.status == "failed"
    assert ("MissingRefError" if missing else "ContractMismatchError") in (result.error_message or "")
    assert "call_child" in (result.error_message or "")


def test_missing_pin_target_does_not_fall_back_to_another_loaded_version() -> None:
    """Loading only child v2 cannot satisfy an explicit v1 reference."""
    recorder = _RecordingRecorder()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_uncompiled(leaf(version=2))
    registry.register_uncompiled(caller(pin=1))
    result = registry.execute_workflow("parent", {})
    assert result.status == "failed"
    assert "version 1 not found" in (result.error_message or "")
    assert [ctx.workflow_id for ctx in recorder.started] == ["parent"]


def test_chat_child_is_rejected_before_child_starts() -> None:
    """Runtime kind checks use the selected snapshot rather than the current kind."""
    recorder = _RecordingRecorder()
    registry = WorkflowRegistry(recorder=recorder)
    child = leaf()
    child.kind = "chat"
    registry.register_uncompiled(child)
    registry.register_uncompiled(leaf(version=2))
    registry.register_uncompiled(caller())
    result = registry.execute_workflow("parent", {})
    assert result.status == "failed"
    assert "WorkflowRuleError" in (result.error_message or "")
    assert [ctx.workflow_id for ctx in recorder.started] == ["parent"]


def test_nested_runner_requires_an_active_parent() -> None:
    """A caller outside an active run gets the nesting error rather than a fabricated context."""
    with pytest.raises(NestedWorkflowError, match="missing active parent"):
        WorkflowRegistry()._run_nested("child", {}, "call_child")


def test_snapshot_serialization_failure_does_not_leak_active_definition() -> None:
    """A failure before run initialization cannot leave the parent ContextVar installed."""
    definition = leaf()
    definition.config["opaque"] = object()
    registry = WorkflowRegistry()
    registry.register_uncompiled(definition)
    with pytest.raises(PydanticSerializationError):
        registry.execute_workflow("child", {})
    assert _ACTIVE_DEFINITION.get() is None


def test_private_explicit_version_cannot_override_parent_pin() -> None:
    """The runner adapter treats the immutable parent pin as authoritative."""
    registry = WorkflowRegistry()
    parent = caller(pin=1)
    token = _ACTIVE_DEFINITION.set(parent)
    try:
        with pytest.raises(NestedWorkflowError, match="configured pinned version"):
            registry._run_nested("child", {}, "call_child", version=2)
    finally:
        _ACTIVE_DEFINITION.reset(token)


def test_selected_fact_identity_mismatch_is_rejected() -> None:
    """A mis-keyed version fact must not masquerade as the requested snapshot."""
    registry = WorkflowRegistry()
    with pytest.raises(ValueError, match="identity mismatch"):
        with registry._selected_versions({("child", 2): leaf(version=1)}, root=("child", 2)):
            pytest.fail("invalid selection entered")


def _default_routed_child(*, version: int = 1) -> WorkflowDefinition:
    """Use a shared terminal so route assertions measure actual executed nodes."""
    child = leaf(version=version)
    child.nodes = [leaf(value=key).nodes[0].model_copy(update={"key": key}) for key in ("a", "b", "c", "finish")]
    child.entry_point = "a"
    child.edges = [
        Edge(source="a", target="b", condition=ConditionTree(op=ConditionOp.eq, left=1, right=2)),
        Edge(source="b", target="finish"),
        Edge(source="c", target="finish"),
        Edge(source="finish", target="END"),
    ]
    child.nodes.append(
        Node(
            key="result",
            type="output",
            inputs={"value": {"ref": ["nodes", "finish", "outputs", "value"]}},
            outputs=[FieldDef(key="value")],
        )
    )
    child.edges[-1].target = "result"
    child.edges.append(Edge(source="result", target="END"))
    return child


def test_old_version_cold_compile_keeps_its_default_route() -> None:
    """A later version's default branch cannot redirect a cold old version."""
    registry = WorkflowRegistry(no_match_policy="default")
    old = _default_routed_child()
    registry.register_workflow(old, default_edges={"a": "b"})
    with registry._selected_versions({("child", 1): old}, root=("child", 1)):
        registry.register_workflow(_default_routed_child(version=2), default_edges={"a": "c"})
        registry._compiled.clear()  # Simulate a cold compile cache, retaining loaded facts.
        result = registry.execute_workflow("child", {})
    assert result.status == "success", result.error_message
    assert result.workflow_version == 1
    assert [log.node_name for log in result.execution_logs] == ["a", "b", "finish"]
    # Version ownership remains correct even without an already-entered scope.
    registry._compiled.clear()
    result = registry.execute_workflow("child", {}, version=1)
    assert [log.node_name for log in result.execution_logs] == ["a", "b", "finish"]
    assert [log.node_name for log in registry.execute_workflow("child", {}).execution_logs] == ["a", "c", "finish"]


def test_active_parent_keeps_default_route_across_same_version_refresh(monkeypatch: pytest.MonkeyPatch) -> None:
    """An eager same-body replacement cannot swap the child's selected compiled route."""
    recorder = _RecordingRecorder()
    registry = WorkflowRegistry(no_match_policy="default", recorder=recorder)
    child = _default_routed_child()
    registry.register_workflow(child, default_edges={"a": "b"})
    registry.register_workflow(caller())
    start = recorder.start_run
    results: list[RunResult] = []

    def publish(ctx: RunContext) -> None:
        start(ctx)
        if ctx.workflow_id == "parent":
            registry.register_workflow(child, default_edges={"a": "c"})

    monkeypatch.setattr(recorder, "start_run", publish)
    monkeypatch.setattr(recorder, "finish_run", lambda run_id, result: results.append(result))
    assert registry.execute_workflow("parent", {}).status == "success"
    first = next(result for result in results if result.workflow_id == "child")
    assert first.workflow_version == 1
    assert [log.node_name for log in first.execution_logs] == ["a", "b", "finish"]
    results.clear()
    assert registry.execute_workflow("parent", {}).status == "success"
    second = next(result for result in results if result.workflow_id == "child")
    assert [log.node_name for log in second.execution_logs] == ["a", "c", "finish"]


def test_definition_and_compile_options_are_selected_atomically(monkeypatch: pytest.MonkeyPatch) -> None:
    """A competing same-version publication cannot split definition/option selection."""
    registry = WorkflowRegistry(no_match_policy="default")
    old = _default_routed_child()
    updated = old.model_copy(deep=True)
    next(node for node in updated.nodes if node.key == "finish").config["code"] = (
        "def main():\n    return {'value': 'refreshed'}"
    )
    registry.register_workflow(old, default_edges={"a": "b"})
    selection_reached, publication_attempted = Event(), Event()
    selection = registry._selected_versions

    @contextmanager
    def observed_selection(
        definitions: Mapping[tuple[str, int], WorkflowDefinition], *, root: tuple[str, int]
    ) -> Iterator[None]:
        selection_reached.set()
        assert publication_attempted.wait(5)
        with selection(definitions, root=root):
            yield

    def publish() -> None:
        assert selection_reached.wait(5)
        # If the selection lock has already been released, publish before it
        # captures options. Otherwise release the observer to finish capture.
        available = registry._meta_lock.acquire(blocking=False)
        if available:
            try:
                registry.register_workflow(updated, default_edges={"a": "c"})
            finally:
                registry._meta_lock.release()
                publication_attempted.set()
        else:
            publication_attempted.set()
            registry.register_workflow(updated, default_edges={"a": "c"})

    monkeypatch.setattr(registry, "_selected_versions", observed_selection)
    with ThreadPoolExecutor() as executor:
        update = executor.submit(publish)
        first = registry.execute_workflow("child", {})
        update.result(5)
    assert first.status == "success", first.error_message
    assert first.output == {"value": "finish"}
    assert [log.node_name for log in first.execution_logs] == ["a", "b", "finish"]
    second = registry.execute_workflow("child", {})
    assert second.output == {"value": "refreshed"}
    assert [log.node_name for log in second.execution_logs] == ["a", "c", "finish"]


def test_default_route_scope_restores_outer_options_after_exception() -> None:
    """Nested selection exit restores old options, then later runs use the refresh."""
    registry = WorkflowRegistry(no_match_policy="default")
    child = _default_routed_child()
    edges = {"a": "b"}
    registry.register_workflow(child, default_edges=edges)
    edges["a"] = "c"  # Registered options must be detached from caller data.
    facts = {("child", 1): child}
    with registry._selected_versions(facts, root=("child", 1)):
        registry.register_workflow(child, default_edges={"a": "c"})
        with pytest.raises(RuntimeError, match="scope exit"):
            with registry._selected_versions(facts, root=("child", 1)):
                inner = registry.execute_workflow("child", {})
                assert [log.node_name for log in inner.execution_logs] == ["a", "c", "finish"]
                raise RuntimeError("scope exit")
        outer = registry.execute_workflow("child", {})
        assert [log.node_name for log in outer.execution_logs] == ["a", "b", "finish"]
    next_run = registry.execute_workflow("child", {})
    assert [log.node_name for log in next_run.execution_logs] == ["a", "c", "finish"]

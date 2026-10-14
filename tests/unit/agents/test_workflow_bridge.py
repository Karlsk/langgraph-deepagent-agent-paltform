"""Unit tests for the workflow registry bridge (spec-01 Phase 2).

The bridge is a host-level seam (``app/services/agents/workflow_bridge.py``)
that hands the process-wide ``WorkflowRegistry`` to ``WorkflowAppRuntime``,
which is built inside ``get_runtime`` with no request/app context. The
engine layer must never hold this global; the host layer owns it.
"""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from threading import Barrier
from typing import Any

import pytest

from app.services.agents import workflow_bridge
from app.workflow.dsl import FieldDef, FieldType, Node, WorkflowDefinition
from app.workflow.models import WorkflowNotFoundError
from app.workflow.nodes.python_node import PythonNode
from app.workflow.registry import WorkflowRegistry
from tests.unit.workflow.p4_fixtures import bind_result, caller, leaf

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def _reset_bridge(monkeypatch: pytest.MonkeyPatch) -> object:
    """Isolate each test: clear the bridge before and after."""
    workflow_bridge.reset_workflow_registry()
    # Host selection tests replace DB reads; keep their lock seam equally offline.
    monkeypatch.setattr(workflow_bridge, "_workflow_lock", lambda *_: nullcontext())
    yield
    workflow_bridge.reset_workflow_registry()


def test_get_registry_unset_raises() -> None:
    """Before injection, get_workflow_registry raises RuntimeError."""
    with pytest.raises(RuntimeError):
        workflow_bridge.get_workflow_registry()


def test_set_then_get_returns_same_instance() -> None:
    """After injection, the same registry instance is returned."""
    registry = WorkflowRegistry()
    workflow_bridge.set_workflow_registry(registry)
    assert workflow_bridge.get_workflow_registry() is registry


def test_reset_clears_registry() -> None:
    """reset_workflow_registry drops the instance (test isolation)."""
    workflow_bridge.set_workflow_registry(WorkflowRegistry())
    workflow_bridge.reset_workflow_registry()
    with pytest.raises(RuntimeError):
        workflow_bridge.get_workflow_registry()


@pytest.mark.parametrize("intermediate", [False, True])
@pytest.mark.parametrize("cache", ["stale", "absent", "deleted"])
def test_host_binds_each_refreshed_selection(monkeypatch: pytest.MonkeyPatch, intermediate: bool, cache: str) -> None:
    """Publication during descendant refresh cannot redirect execution to an unvisited branch."""
    field = FieldDef(key="value", type=FieldType.int)

    def leaf(key: str, value: int) -> WorkflowDefinition:
        definition = WorkflowDefinition(
            workflow_id=key,
            entry_point="a",
            outputs=[field],
            nodes=[
                Node(
                    key="a",
                    type="python",
                    config={"sandboxed": False, "code": f"def main():\n    return {{'value': {value}}}"},
                    outputs=[field],
                )
            ],
        )
        bind_result(definition, source="a", bindings={"value": {"ref": ["nodes", "a", "outputs", "value"]}})
        return definition

    def caller(key: str, child: str) -> WorkflowDefinition:
        definition = WorkflowDefinition(
            workflow_id=key,
            entry_point="call",
            outputs=[field],
            nodes=[
                Node(
                    key="call",
                    type="subworkflow",
                    config={"workflow_id": child, "version": 1, "inputs_mapping": {}},
                    outputs=[field],
                )
            ],
        )
        bind_result(definition, source="call", bindings={"value": {"ref": ["nodes", "call", "outputs", "value"]}})
        return definition

    parent = caller("parent", "middle" if intermediate else "old_child")
    middle = caller("middle", "old_child")
    old = leaf("old_child", 7)
    current = leaf("new_child", 2).model_copy(update={"version": 2})
    changed = (middle if intermediate else parent).model_copy(deep=True, update={"version": 2})
    changed.nodes[0].config["workflow_id"] = "new_child"
    changed.nodes[0].config["version"] = 2
    registry = WorkflowRegistry()
    if cache != "absent":
        registry.register_uncompiled(leaf("new_child", 1))
    definitions = {
        "parent": parent,
        "middle": middle,
        "old_child": old,
        "new_child": None if cache == "deleted" else current,
    }
    reads: list[str] = []

    def refresh(session: Any, target: WorkflowRegistry, key: str) -> WorkflowDefinition | None:
        assert key == "parent"  # Descendants never use mutable current rows.
        reads.append(key)
        definition = definitions[key]
        assert definition is not None
        target.register_uncompiled(definition)
        return definition

    def snapshot(session: Any, key: str, version: int) -> WorkflowDefinition:
        reads.append(f"{key}@{version}")
        if key == "old_child":
            registry.register_uncompiled(changed)
            definitions[changed.workflow_id] = changed
        return {("middle", 1): middle, ("old_child", 1): old, ("new_child", 2): current}[(key, version)]

    monkeypatch.setattr(workflow_bridge, "_refresh_current_definition", refresh)
    monkeypatch.setattr(workflow_bridge, "_load_version_definition", snapshot)
    result = workflow_bridge._execute_current_workflow(None, registry, "parent", {})
    assert result.status == "success", result.error_message
    assert result.output == {"value": 7}
    assert result.workflow_version == 1
    assert reads == (["parent", "middle@1", "old_child@1"] if intermediate else ["parent", "old_child@1"])
    assert registry.get_workflow_definition(changed.workflow_id).version == 2
    reads.clear()
    next_run = workflow_bridge._execute_current_workflow(None, registry, "parent", {})
    assert next_run.status == "success", next_run.error_message
    assert next_run.output == {"value": 7 if intermediate else 2}
    assert reads == (["parent", "middle@1", "old_child@1"] if intermediate else ["parent", "new_child@2"])


def test_selected_versions_are_registry_specific_nested_and_reset() -> None:
    """Scope nesting and exceptional exit cannot leak an old selection into later calls."""
    first, second = WorkflowRegistry(), WorkflowRegistry()
    field = FieldDef(key="value", type=FieldType.int)
    old = WorkflowDefinition(
        workflow_id="leaf",
        entry_point="a",
        outputs=[field],
        nodes=[
            Node(
                key="a",
                type="python",
                config={"sandboxed": False, "code": "def main():\n    return {'value': 1}"},
                outputs=[field],
            )
        ],
    )
    bind_result(old, source="a", bindings={"value": {"ref": ["nodes", "a", "outputs", "value"]}})
    new = old.model_copy(deep=True, update={"version": 2})
    new.nodes[0].config["code"] = "def main():\n    return {'value': 2}"
    first.register_uncompiled(old)
    first.execute_workflow("leaf", {})  # Existing explicit cached-version semantics.
    first.register_uncompiled(new)
    second.register_uncompiled(new)
    with pytest.raises(RuntimeError, match="scope_exit"):
        with first._selected_versions({("leaf", 1): old}, root=("leaf", 1)):
            assert first.execute_workflow("leaf", {}).output == {"value": 1}
            assert second.execute_workflow("leaf", {}).output == {"value": 2}
            with first._selected_versions({("leaf", 1): old, ("leaf", 2): new}, root=("leaf", 2)):
                assert first.execute_workflow("leaf", {}).output == {"value": 2}
                assert first.execute_workflow("leaf", {}, version=1).output == {"value": 1}
            assert first.execute_workflow("leaf", {}).output == {"value": 1}
            with first._selected_versions({}, root=("leaf", 1)):
                with pytest.raises(WorkflowNotFoundError):
                    first.execute_workflow("leaf", {})
            raise RuntimeError("scope_exit")
    assert first.execute_workflow("leaf", {}).output == {"value": 2}
    assert first.get_workflow_definition("leaf").version == 2


def test_selected_child_propagates_through_parallel_send(monkeypatch: pytest.MonkeyPatch) -> None:
    """Parallel body child invocations keep the refreshed tree across worker contexts."""
    field = FieldDef(key="value", type=FieldType.int)
    child = WorkflowDefinition(
        workflow_id="child",
        entry_point="a",
        outputs=[field],
        nodes=[
            Node(
                key="a",
                type="python",
                config={"sandboxed": False, "code": "def main():\n    return {'value': 7}"},
                outputs=[field],
            )
        ],
    )
    bind_result(child, source="a", bindings={"value": {"ref": ["nodes", "a", "outputs", "value"]}})
    parent = WorkflowDefinition(
        workflow_id="parent",
        entry_point="batch",
        outputs=[FieldDef(key="collected", type=FieldType.list)],
        nodes=[
            Node(key="batch", type="loop", config={"body": ["call"], "items": [1, 2], "parallel": True}),
            Node(
                key="call",
                type="subworkflow",
                config={"workflow_id": "child", "version": 1, "inputs_mapping": {}},
                outputs=[field],
            ),
        ],
    )
    bind_result(parent, source="batch", bindings={"collected": {"ref": ["nodes", "batch", "outputs", "collected"]}})
    new = child.model_copy(deep=True, update={"version": 2})
    new.nodes[0].config["code"] = "def main():\n    return {'value': 99}"
    registry = WorkflowRegistry()

    def refresh(session: Any, target: WorkflowRegistry, key: str) -> WorkflowDefinition:
        definition = parent if key == "parent" else child
        target.register_uncompiled(definition)
        if key == "child":
            target.register_uncompiled(new)
        return definition

    def snapshot(session: Any, key: str, version: int) -> WorkflowDefinition:
        assert (key, version) == ("child", 1)
        registry.register_uncompiled(new)
        return child

    monkeypatch.setattr(workflow_bridge, "_refresh_current_definition", refresh)
    monkeypatch.setattr(workflow_bridge, "_load_version_definition", snapshot)
    result = workflow_bridge._execute_current_workflow(None, registry, "parent", {})
    assert result.status == "success", result.error_message
    assert result.output == {
        "collected": [
            {"iteration_index": 0, "outputs": {"call": {"value": 7}}},
            {"iteration_index": 1, "outputs": {"call": {"value": 7}}},
        ]
    }
    assert registry.execute_workflow("child", {}).output == {"value": 99}


def test_concurrent_invocations_keep_independent_current_selections(monkeypatch: pytest.MonkeyPatch) -> None:
    """Two overlapping run scopes never exchange selected definitions or hold invocation locks."""
    field = FieldDef(key="value", type=FieldType.int)
    old = WorkflowDefinition(
        workflow_id="leaf",
        entry_point="a",
        outputs=[field],
        nodes=[
            Node(
                key="a",
                type="python",
                config={"sandboxed": False, "code": "def main():\n    return {'value': 1}"},
                outputs=[field],
            )
        ],
    )
    bind_result(old, source="a", bindings={"value": {"ref": ["nodes", "a", "outputs", "value"]}})
    new = old.model_copy(deep=True, update={"version": 2})
    new.nodes[0].config["code"] = "def main():\n    return {'value': 2}"
    registry = WorkflowRegistry()
    registry.register_uncompiled(new)
    barrier = Barrier(2)
    execute = PythonNode.execute

    def synchronized(node: PythonNode, pool: Any) -> dict[str, Any]:
        barrier.wait(timeout=5)
        return execute(node, pool)

    def run(definition: WorkflowDefinition) -> dict[str, Any]:
        with registry._selected_versions(
            {("leaf", definition.version): definition}, root=("leaf", definition.version)
        ):
            result = registry.execute_workflow("leaf", {})
            assert result.status == "success", result.error_message
            return result.output

    monkeypatch.setattr(PythonNode, "execute", synchronized)
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(run, definition) for definition in (old, new)]
        assert [future.result(timeout=10) for future in futures] == [{"value": 1}, {"value": 2}]
    assert registry.get_workflow_definition("leaf").version == 2


def test_host_caches_successful_snapshot_compilations(monkeypatch: pytest.MonkeyPatch) -> None:
    """Repeated host runs reuse successful child compiles without publishing historical facts."""
    parent, child = caller(), leaf()
    registry = WorkflowRegistry()
    registry.register_uncompiled(parent)
    monkeypatch.setattr(workflow_bridge, "_refresh_current_definition", lambda *_: parent)
    monkeypatch.setattr(workflow_bridge, "_load_version_definition", lambda *_: child)
    build = registry._builder.build_graph
    compiled: list[str] = []

    def observed(definition: WorkflowDefinition, **kwargs: Any) -> Any:
        compiled.append(definition.workflow_id)
        return build(definition, **kwargs)

    monkeypatch.setattr(registry._builder, "build_graph", observed)
    for _ in range(2):
        assert workflow_bridge._execute_current_workflow(None, registry, "parent", {}).output == {"value": "v1"}
    assert compiled == ["parent", "child"]
    assert not registry.has_workflow("child")


def test_snapshot_loading_finishes_under_lock_before_business_invocation(monkeypatch: pytest.MonkeyPatch) -> None:
    """Snapshot reads share the root read scope; business code starts after release."""
    parent, child = caller(), leaf()
    registry = WorkflowRegistry()
    active = False

    @contextmanager
    def lock(*args: Any) -> Iterator[None]:
        nonlocal active
        active = True
        try:
            yield
        finally:
            active = False

    def refresh(*args: Any) -> WorkflowDefinition:
        assert active
        registry.register_uncompiled(parent)
        return parent

    def snapshot(*args: Any) -> WorkflowDefinition:
        assert active
        return child

    execute = PythonNode.execute

    def business(node: PythonNode, pool: Any) -> dict[str, Any]:
        assert not active
        return execute(node, pool)

    monkeypatch.setattr(workflow_bridge, "_workflow_lock", lock)
    monkeypatch.setattr(workflow_bridge, "_refresh_current_definition", refresh)
    monkeypatch.setattr(workflow_bridge, "_load_version_definition", snapshot)
    monkeypatch.setattr(PythonNode, "execute", business)
    result = workflow_bridge._execute_current_workflow(None, registry, "parent", {})
    assert result.status == "success", result.error_message
    assert result.output == {"value": "v1"}
    assert not active


def test_pinned_host_selects_immutable_root_and_child_before_execution(monkeypatch: pytest.MonkeyPatch) -> None:
    """A changed current root and child cannot redirect an explicit historical App pin."""
    parent, child = caller(), leaf()
    parent.kind = "chat"
    parent.status = "published"
    registry = WorkflowRegistry()
    workflow_bridge.set_workflow_registry(registry)
    reads = []
    selected = []

    class FakeSession:
        def __enter__(self) -> Any:
            return self

        def __exit__(self, *args: Any) -> None:
            return None

    def load_root(session: Any, key: str, version: int) -> tuple[WorkflowDefinition, str]:
        reads.append((key, version))
        return parent, "hash"

    def load_child(session: Any, key: str, version: int) -> WorkflowDefinition:
        reads.append((key, version))
        return child

    @contextmanager
    def select_versions(definitions: Any, *, root: Any) -> Iterator[None]:
        selected.append((definitions, root))
        yield

    sentinel = object()
    monkeypatch.setattr(workflow_bridge, "Session", lambda *_: FakeSession())
    monkeypatch.setattr(workflow_bridge, "_load_published_chat_snapshot", load_root, raising=False)
    monkeypatch.setattr(workflow_bridge, "_load_version_definition", load_child)
    monkeypatch.setattr(registry, "_selected_versions", select_versions)
    monkeypatch.setattr(registry, "execute_workflow", lambda *args, **kwargs: sentinel)
    result = workflow_bridge.execute_pinned_host_workflow("parent", 1, {"query": "hello", "history": []})
    assert result is sentinel
    assert reads == [("parent", 1), ("child", 1)]
    assert selected[0][1] == ("parent", 1)
    assert set(selected[0][0]) == {("parent", 1), ("child", 1)}

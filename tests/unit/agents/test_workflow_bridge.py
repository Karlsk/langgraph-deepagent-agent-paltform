"""Unit tests for the workflow registry bridge (spec-01 Phase 2).

The bridge is a host-level seam (``app/services/agents/workflow_bridge.py``)
that hands the process-wide ``WorkflowRegistry`` to ``WorkflowAppRuntime``,
which is built inside ``get_runtime`` with no request/app context. The
engine layer must never hold this global; the host layer owns it.
"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any

import pytest

from app.services.agents import workflow_bridge
from app.workflow.dsl import FieldDef, FieldType, Node, WorkflowDefinition
from app.workflow.models import WorkflowNotFoundError
from app.workflow.nodes.python_node import PythonNode
from app.workflow.registry import WorkflowRegistry

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def _reset_bridge() -> object:
    """Isolate each test: clear the bridge before and after."""
    workflow_bridge.reset_workflow_registry()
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
        return WorkflowDefinition(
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

    def caller(key: str, child: str) -> WorkflowDefinition:
        return WorkflowDefinition(
            workflow_id=key,
            entry_point="call",
            outputs=[field],
            nodes=[
                Node(
                    key="call",
                    type="subworkflow",
                    config={"workflow_id": child, "inputs_mapping": {}},
                    outputs=[field],
                )
            ],
        )

    parent = caller("parent", "middle" if intermediate else "old_child")
    middle = caller("middle", "old_child")
    old = leaf("old_child", 7)
    current = leaf("new_child", 2).model_copy(update={"version": 2})
    changed = (middle if intermediate else parent).model_copy(deep=True, update={"version": 2})
    changed.nodes[0].config["workflow_id"] = "new_child"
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
        reads.append(key)
        definition = definitions[key]
        if definition is None:
            target.delete_workflow(key)
        else:
            target.register_uncompiled(definition)
        if key == "old_child":
            target.register_uncompiled(changed)
            definitions[changed.workflow_id] = changed
        return definition

    monkeypatch.setattr(workflow_bridge, "_refresh_current_definition", refresh)
    result = workflow_bridge._execute_current_workflow(None, registry, "parent", {})
    assert result.status == "success", result.error_message
    assert result.output == {"value": 7}
    assert result.workflow_version == 1
    assert reads == (["parent", "middle", "old_child"] if intermediate else ["parent", "old_child"])
    assert registry.get_workflow_definition(changed.workflow_id).version == 2
    reads.clear()
    next_run = workflow_bridge._execute_current_workflow(None, registry, "parent", {})
    assert reads == (["parent", "middle", "new_child"] if intermediate else ["parent", "new_child"])
    if cache == "deleted":
        assert next_run.status == "failed"
        assert not registry.has_workflow("new_child")
    else:
        assert next_run.status == "success", next_run.error_message
        assert next_run.output == {"value": 2}


def test_selected_definitions_are_registry_specific_nested_and_reset() -> None:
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
    new = old.model_copy(deep=True, update={"version": 2})
    new.nodes[0].config["code"] = "def main():\n    return {'value': 2}"
    first.register_uncompiled(old)
    first.execute_workflow("leaf", {})  # Existing explicit cached-version semantics.
    first.register_uncompiled(new)
    second.register_uncompiled(new)
    with pytest.raises(RuntimeError, match="scope_exit"):
        with first._selected_definitions({"leaf": old}):
            assert first.execute_workflow("leaf", {}).output == {"value": 1}
            assert second.execute_workflow("leaf", {}).output == {"value": 2}
            with first._selected_definitions({"leaf": new}):
                assert first.execute_workflow("leaf", {}).output == {"value": 2}
                assert first.execute_workflow("leaf", {}, version=1).output == {"value": 1}
            assert first.execute_workflow("leaf", {}).output == {"value": 1}
            with first._selected_definitions({}):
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
    parent = WorkflowDefinition(
        workflow_id="parent",
        entry_point="batch",
        outputs=[FieldDef(key="collected", type=FieldType.list)],
        nodes=[
            Node(key="batch", type="loop", config={"body": ["call"], "items": [1, 2], "parallel": True}),
            Node(
                key="call", type="subworkflow", config={"workflow_id": "child", "inputs_mapping": {}}, outputs=[field]
            ),
        ],
    )
    new = child.model_copy(deep=True, update={"version": 2})
    new.nodes[0].config["code"] = "def main():\n    return {'value': 99}"
    registry = WorkflowRegistry()

    def refresh(session: Any, target: WorkflowRegistry, key: str) -> WorkflowDefinition:
        definition = parent if key == "parent" else child
        target.register_uncompiled(definition)
        if key == "child":
            target.register_uncompiled(new)
        return definition

    monkeypatch.setattr(workflow_bridge, "_refresh_current_definition", refresh)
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
        with registry._selected_definitions({"leaf": definition}):
            result = registry.execute_workflow("leaf", {})
            assert result.status == "success", result.error_message
            return result.output

    monkeypatch.setattr(PythonNode, "execute", synchronized)
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(run, definition) for definition in (old, new)]
        assert [future.result(timeout=10) for future in futures] == [{"value": 1}, {"value": 2}]
    assert registry.get_workflow_definition("leaf").version == 2

"""Example-directory smoke tests (spec-p2: registry is a unified container).

The shipped example YAMLs are hand-written schema-2 DSL documents. Since the
unified container landed, ``build_registry`` eagerly registers AND compiles
each example, so they are listable, resolvable and their entry-point node is
instantiated. LLM/HTTP samples stop before execution; the Fix-01 Python-only
samples run through the real compiler and registry. Zero external HTTP/LLM calls.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from app.workflow.cli import build_registry
from app.workflow.dsl import load_dsl_from_yaml
from app.workflow.graph_builder import GraphBuilder, build_initial_state
from app.workflow.nodes.python_node import PythonNode
from app.workflow.var_pool import VarPool
from app.workflow.models import WorkflowNotFoundError

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("isolated_user_workflow_dir")]

EXAMPLES_DIR = Path(__file__).resolve().parents[3] / "app" / "workflow" / "config" / "examples"

EXAMPLE_IDS = ["condition_branch_demo", "demo_http", "demo_minimal", "fix01_conditional_loop", "fix01_unequal_fanout"]


@pytest.fixture()
def examples_registry():
    """Registry built from the shipped example YAMLs (no user dir)."""
    return build_registry(EXAMPLES_DIR, user_dir=EXAMPLES_DIR / "absent")


def test_examples_directory_registers_and_compiles_all_examples(examples_registry) -> None:
    """All tracked examples live in the unified container, eagerly compiled."""
    assert sorted(examples_registry.list_workflows()) == EXAMPLE_IDS
    for workflow_id in EXAMPLE_IDS:
        assert examples_registry.has_workflow(workflow_id) is True
        # Uncompiled view aliases the same store: the saved definition is readable
        assert examples_registry.get_uncompiled(workflow_id) is not None


def test_examples_expose_dsl_definitions(examples_registry) -> None:
    """The registered definitions keep their declared kind and entry point."""
    for workflow_id in EXAMPLE_IDS:
        definition = examples_registry.get_uncompiled(workflow_id)
        assert definition is not None
        assert definition.schema_version == "2"
        assert definition.kind == "task"
        assert definition.entry_point in {node.key for node in definition.nodes}


def test_examples_entry_point_node_is_instantiated(examples_registry) -> None:
    """Eager compilation leaves the entry-point node instance resolvable."""
    for workflow_id in EXAMPLE_IDS:
        definition = examples_registry.get_uncompiled(workflow_id)
        assert definition is not None
        assert examples_registry.get_node_by_name(workflow_id, definition.entry_point) is not None


def test_unknown_workflow_id_is_not_executable(examples_registry) -> None:
    """An id that was never registered refuses execution instead of guessing."""
    with pytest.raises(WorkflowNotFoundError):
        examples_registry.execute_workflow("not_a_registered_example", {})


@pytest.mark.parametrize("name", ["conditional_loop.yaml", "unequal_fanout.yaml"])
@pytest.mark.parametrize("parallel", [False, True])
def test_fix01_examples_execute_selected_paths_and_join_once(
    name: str, parallel: bool, monkeypatch: pytest.MonkeyPatch, examples_registry
) -> None:
    """Tracked YAML executes only selected members; unequal branch joins once."""
    source_dir = (
        EXAMPLES_DIR if name == "conditional_loop.yaml" else Path(__file__).parents[2] / "fixtures/workflow/fix01"
    )
    definition = load_dsl_from_yaml(source_dir / name)
    definition.nodes[0].config["parallel"] = parallel
    calls: Counter[str] = Counter()
    execute = PythonNode.execute

    def observed(node: PythonNode, pool: VarPool) -> dict[str, Any]:
        calls[node.key] += 1
        return execute(node, pool)

    monkeypatch.setattr(PythonNode, "execute", observed)
    builder = GraphBuilder()
    graph = builder.build_graph(definition).compiled_graph
    final = graph.invoke(
        build_initial_state(definition, {}, secrets_env={}), {"recursion_limit": builder.recursion_limit(definition)}
    )
    output = final["output"]
    collected = output["collected"] if name == "conditional_loop.yaml" else output["summary"]["collected"]
    assert collected == [
        {
            "iteration_index": 0,
            "outputs": {
                "choose": {"use_left": True},
                "left": {"value": {"nested": []}},
                "finish": {"done": False, "selected": True},
            },
        },
        {
            "iteration_index": 1,
            "outputs": {
                "choose": {"use_left": False},
                "right": {"value": {"nested": []}},
                "finish": {"done": True, "selected": False},
            },
        },
    ]
    assert calls["choose"] == calls["finish"] == 2
    assert calls["left"] == calls["right"] == 1
    if name == "unequal_fanout.yaml":
        assert calls["seed"] == calls["short"] == calls["join"] == 1
        assert output["summary"]["label"] == "short complete"
    # Also exercise the shipped default through the actual registry boundary.
    result = examples_registry.execute_workflow(definition.workflow_id, {})
    assert result.status == "success" and result.output == output

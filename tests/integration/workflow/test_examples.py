"""Example-directory smoke tests (spec-p2: registry is a unified container).

The shipped example YAMLs are hand-written schema-2 DSL documents. Since the
unified container landed, ``build_registry`` eagerly registers AND compiles
each example, so they are listable, resolvable and their entry-point node is
instantiated — execution itself needs LLM credentials, so these smoke tests
stop short of invoking an example graph. Zero network, zero LLM calls.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.workflow.cli import build_registry
from app.workflow.models import WorkflowNotFoundError

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("isolated_user_workflow_dir")]

EXAMPLES_DIR = Path(__file__).resolve().parents[3] / "app" / "workflow" / "config" / "examples"

EXAMPLE_IDS = ["condition_branch_demo", "demo_http", "demo_minimal"]


@pytest.fixture()
def examples_registry():
    """Registry built from the shipped example YAMLs (no user dir)."""
    return build_registry(EXAMPLES_DIR, user_dir=EXAMPLES_DIR / "absent")


def test_examples_directory_registers_and_compiles_all_three(examples_registry) -> None:
    """All three examples live in the unified container, eagerly compiled."""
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

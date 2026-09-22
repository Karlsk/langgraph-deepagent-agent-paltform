"""Example-directory smoke tests (spec-p1: samples are DSL documents, not v1 graphs).

The shipped example YAMLs are hand-written in schema-2 DSL, so ``build_registry``
routes them into the uncompiled set: they are listable and readable but have no
compiled graph yet. The v1 execution chain stays in place until spec-p2 replaces
it, so executing an uncompiled example must fail loudly rather than silently
running a stale graph. Zero network, zero LLM calls.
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


def test_examples_directory_registers_all_three_as_uncompiled(examples_registry) -> None:
    """All three examples parse as DSL and land in the uncompiled set."""
    assert sorted(examples_registry.list_uncompiled()) == EXAMPLE_IDS
    assert examples_registry.list_workflows() == []


def test_examples_expose_dsl_definitions(examples_registry) -> None:
    """The uncompiled definitions keep their declared kind and entry point."""
    for workflow_id in EXAMPLE_IDS:
        definition = examples_registry.get_uncompiled(workflow_id)
        assert definition is not None
        assert definition.schema_version == "2"
        assert definition.kind == "task"
        assert definition.entry_point in {node.key for node in definition.nodes}


@pytest.mark.parametrize("workflow_id", EXAMPLE_IDS)
def test_uncompiled_example_is_not_executable(examples_registry, workflow_id: str) -> None:
    """Saved-as-DSL but not compiled: execution refuses instead of falling back."""
    assert examples_registry.has_workflow(workflow_id) is False
    with pytest.raises(WorkflowNotFoundError):
        examples_registry.execute_workflow(workflow_id, {})

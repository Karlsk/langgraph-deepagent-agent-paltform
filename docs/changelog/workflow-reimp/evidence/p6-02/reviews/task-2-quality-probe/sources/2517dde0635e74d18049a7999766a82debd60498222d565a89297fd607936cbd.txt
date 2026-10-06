"""P3 audit context defaults remain detached across runs and nodes."""

import pytest

from app.workflow.ports import NodeMeta, RunContext

pytestmark = pytest.mark.unit


def test_node_metadata_instances_are_isolated() -> None:
    """One node's warning cannot leak into a peer."""
    first, second = NodeMeta(), NodeMeta()
    first.meta["warnings"] = ["loop_max_iterations_hit"]
    assert second.meta == {}


def test_run_input_instances_are_isolated() -> None:
    """One run's input cannot leak into a peer."""
    left = RunContext(run_id="left", workflow_id="wf")
    right = RunContext(run_id="right", workflow_id="wf")
    left.input_data["item"] = "first-only"
    assert right.input_data == {}

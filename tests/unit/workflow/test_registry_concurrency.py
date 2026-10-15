"""Overlapping executions keep the selected graph and audit identity pinned."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
import yaml

from app.workflow import dsl
from app.workflow.ports import RunContext
from app.workflow.registry import WorkflowRegistry
from app.workflow.snippet_models import _snippet_wire
from tests.unit.workflow.test_graph_builder import make_definition, make_node
from tests.unit.workflow.test_registry_recorder import Recorder

pytestmark = pytest.mark.unit


def test_same_workflow_overlaps_while_rebuild_preserves_each_snapshot() -> None:
    """Two blocked starts allow hot rebuild while retaining the old complete YAML."""
    rendezvous = Barrier(3)
    released = Barrier(3)

    class PausedRecorder(Recorder):
        def start_run(self, ctx: RunContext) -> None:
            super().start_run(ctx)
            rendezvous.wait(timeout=10)
            released.wait(timeout=10)

    recorder = PausedRecorder()
    registry = WorkflowRegistry(recorder=recorder)
    definition = make_definition(
        outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
        result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
    )
    registry.register_workflow(definition)
    with ThreadPoolExecutor(max_workers=2) as workers:
        futures = [workers.submit(registry.execute_workflow, "wf_test", {}) for _ in range(2)]
        rendezvous.wait(timeout=10)
        updated = definition.model_copy(
            deep=True,
            update={
                "version": 2,
                "nodes": [make_node("a", {"value": "new"}), definition.nodes[1].model_copy(deep=True)],
            },
        )
        registry.register_workflow(updated)
        released.wait(timeout=10)
        results = [future.result(timeout=10) for future in futures]
    assert all(result.output == {"value": "from_a"} and result.workflow_version == 1 for result in results)
    assert len({ctx.run_id for ctx in recorder.started}) == 2
    assert all(yaml.safe_load(ctx.definition_snapshot)["version"] == 1 for ctx in recorder.started)
    assert all(
        yaml.safe_load(ctx.definition_snapshot)["nodes"][0]["inputs"]["value"] == "from_a" for ctx in recorder.started
    )
    assert all(
        yaml.safe_load(ctx.definition_snapshot) == _snippet_wire(definition) for ctx in recorder.started
    )
    assert len(recorder.nodes) == len(recorder.ends) == 4

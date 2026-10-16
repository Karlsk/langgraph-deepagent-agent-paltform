"""Spec 04 uses declaration order and existing authored-result admission rules."""

import pytest
from fastapi.testclient import TestClient

from tests.unit.workflow import test_api_validation as api_fixtures
from tests.unit.workflow.p4_fixtures import leaf
from tests.unit.workflow.test_graph_builder import compile_and_run, make_definition, make_node
from app.workflow.dsl import ConditionTree, Edge

pytestmark = pytest.mark.unit
client = api_fixtures.client


@pytest.mark.parametrize(
    "reverse,first,second",
    [(False, {"value": "from_first"}, {}), (True, {}, {"value": "from_second"})],
)
def test_reordering_matching_branches_changes_the_executed_path(reverse: bool, first: dict, second: dict) -> None:
    """Run the real compiled graph with local probe nodes and two explicitly authored comparisons."""
    edges = [
        Edge(
            source="check",
            target=target,
            condition=ConditionTree(op="eq", left={"ref": ["nodes", "check", "outputs", "status"]}, right="ok"),
        )
        for target in ("first", "second")
    ]
    definition = make_definition(
        entry_point="check",
        nodes=[make_node("check", inputs={"status": "ok"}), make_node("first"), make_node("second")],
        edges=list(reversed(edges)) if reverse else edges,
    )
    final = compile_and_run(definition)
    assert final["nodes__first__outputs"] == first
    assert final["nodes__second__outputs"] == second


@pytest.mark.parametrize("endpoint", ["preview", "save"])
@pytest.mark.parametrize(
    "scenario,code",
    [
        ("empty_task", "KIND_OUTPUTS_REQUIRED"),
        ("missing_provider", "OUTPUT_BINDING_INVALID"),
        ("chat_no_answer", "ANSWER_OUTLET_MISSING"),
    ],
)
def test_missing_authored_result_is_rejected_without_synthesizing_an_outlet(
    client: TestClient, endpoint: str, scenario: str, code: str
) -> None:
    """Both actual API admission paths reject an absent result and leave no saved document."""
    raw = leaf("spec04_result").model_dump(mode="json")
    raw["nodes"] = raw["nodes"][:1]
    raw["edges"] = [{"source": raw["nodes"][0]["key"], "target": "END", "condition": None, "label": None}]
    if scenario != "missing_provider":
        raw["outputs"] = []
    if scenario == "chat_no_answer":
        raw["kind"] = "chat"
        raw["inputs"] = []
    response = (
        client.post("/workflows/validate", json={"definition": raw})
        if endpoint == "preview"
        else client.put("/workflows/spec04_result", json=raw)
    )
    assert response.status_code == 422, response.text
    assert code in {issue["code"] for issue in response.json()["data"]["metadata"]["issues"]}
    assert client.get("/workflows/spec04_result").status_code == 404

"""Chat query is a reserved ref and catalog entry only for chat definitions."""

from __future__ import annotations

import pytest

from app.workflow.catalog import build_catalog
from app.workflow.dsl import Edge, Node, WorkflowDefinition
from app.workflow.validation import ValidationContext, check_refs
from tests.unit.workflow.test_graph_builder import make_definition

pytestmark = pytest.mark.unit


def _definition(kind: str, ref: list[str]) -> WorkflowDefinition:
    definition = make_definition(
        nodes=[Node(key="ask", type="llm", inputs={"user_prompt": {"ref": ref}})],
        edges=[Edge(source="ask", target="END")],
    )
    return definition.model_copy(update={"kind": kind})


def test_chat_query_is_catalogued_and_referenceable() -> None:
    """Only chat adds the implicit string query to the input catalog."""
    definition = _definition("chat", ["input", "query"])
    assert [(entry.path, entry.type) for entry in build_catalog(definition).input] == [(["input", "query"], "str")]
    assert check_refs(definition, ValidationContext()) == []


def test_task_query_is_not_implicitly_catalogued_or_referenceable() -> None:
    """Task input remains governed solely by its declared field contract."""
    definition = _definition("task", ["input", "query"])
    assert build_catalog(definition).input == []
    assert [issue.code for issue in check_refs(definition, ValidationContext())] == ["REF_NOT_FOUND"]


def test_chat_query_does_not_expose_subfields_or_other_input_keys() -> None:
    """The reserved query is a scalar and history stays outside the input pool."""
    expected = (
        (["input", "query", "extra"], "REF_DEPTH_EXCEEDED"),
        (["input", "history"], "REF_NOT_FOUND"),
    )
    for ref, code in expected:
        definition = _definition("chat", ref)
        assert [issue.code for issue in check_refs(definition, ValidationContext())] == [code]

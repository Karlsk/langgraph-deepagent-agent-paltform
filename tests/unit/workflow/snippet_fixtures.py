"""Isolated raw drafts and actual committed-fact contexts for snippet tests."""

from typing import Any

from tests.unit.workflow.p4_fixtures import bind_result
from app.workflow.dsl import WorkflowDefinition
from app.workflow.validation import ValidationContext, WorkflowMeta
from tests.unit.workflow.semantic_plugins import register_semantic_plugins


def ordinary_definition() -> dict[str, Any]:
    """Ordinary definition."""
    register_semantic_plugins("future_plugin")
    return {
        "schema_version": "2",
        "workflow_id": "source",
        "entry_point": "before",
        "inputs": [{"key": "data", "type": "object", "default": {"value": "private"}, "fields": [{"key": "value"}]}],
        "config": {"opaque": {"value": "host_value"}},
        "state": {"counter": {"type": "int", "default": 0, "reducer": "last"}},
        "secrets": {"token": {"env": "PRIVATE_HOST_SECRET"}},
        "nodes": [
            {"key": "before", "type": "future_plugin", "outputs": [{"key": "value"}]},
            {
                "key": "copy",
                "type": "future_plugin",
                "inputs": {"data": {"ref": ["nodes", "before", "outputs", "value"]}},
                "config": {"opaque": "$${nodes.before.outputs.value}", "default": None},
                "outputs": [{"key": "absent"}, {"key": "null", "default": None}],
            },
            {"key": "after", "type": "future_plugin"},
        ],
        "edges": [
            {"source": "before", "target": "copy"},
            {"source": "copy", "target": "after"},
            {"source": "after", "target": "END"},
        ],
        "ui_layout": {
            "nodes": {
                "copy": {"x": 10, "y": 20, "extra": {"default": None}},
                "before": {"x": 0, "y": 0},
                "after": {"x": 320, "y": 180},
            },
            "viewport": {"zoom": 1},
        },
    }


def loop_definition() -> dict[str, Any]:
    """Loop definition."""
    draft = ordinary_definition()
    draft["nodes"] = [
        draft["nodes"][0],
        {"key": "loop", "type": "loop", "config": {"body": ["body_a", "body_b"], "items": [1, 2]}},
        {
            "key": "body_b",
            "type": "future_plugin",
            "inputs": {
                "item": {"ref": ["sys", "iteration_item"]},
                "a": {"ref": ["nodes", "body_a", "outputs", "value"]},
            },
        },
        {"key": "body_a", "type": "future_plugin", "outputs": [{"key": "value"}]},
        draft["nodes"][2],
    ]
    draft["edges"] = [
        {"source": "before", "target": "loop"},
        {"source": "body_a", "target": "body_b", "label": "internal"},
        {"source": "loop", "target": "after"},
        {"source": "after", "target": "END"},
    ]
    draft["ui_layout"] = {
        "nodes": {
            "before": {"x": 0, "y": 0},
            "loop": {"x": 100, "y": 20, "extra": {"collapsed": False}},
            "body_b": {"x": 240, "y": 140},
            "body_a": {"x": 120, "y": 100},
            "after": {"x": 400, "y": 20},
        },
        "viewport": {"zoom": 0.8},
    }
    return draft


def pinned_subworkflow_context() -> ValidationContext:
    """Pinned subworkflow context."""
    child = WorkflowDefinition.model_validate(
        {
            "workflow_id": "child",
            "version": 2,
            "entry_point": "work",
            "outputs": [{"key": "value"}],
            "nodes": [{"key": "work", "type": "future_plugin", "outputs": [{"key": "value"}]}],
        }
    )
    bind_result(child, source="work", bindings={"value": {"ref": ["nodes", "work", "outputs", "value"]}})
    return ValidationContext(
        known_workflows={"child": WorkflowMeta(workflow_id="child", kind="task", versions=[2])},
        workflow_versions={"child": {2: child}},
    )

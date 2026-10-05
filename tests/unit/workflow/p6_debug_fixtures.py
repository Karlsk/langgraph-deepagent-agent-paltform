"""Pure reusable DSL examples for temporary node debug tests."""

from typing import Any

from app.workflow.dsl import Edge, FieldDef, FieldType, Node, WorkflowDefinition


def debug_python(key: str = "emit", value: Any = "value") -> Node:
    """Build a pure Python identity node with an explicit output contract."""
    return Node(
        key=key,
        type="python",
        inputs={"value": value},
        config={"code": 'def main(value):\n    return {"value": value}', "sandboxed": True},
        outputs=[FieldDef(key="value", type=FieldType.json)],
    )


def debug_definition(value: Any = "value", *, fields: list[FieldDef] | None = None) -> WorkflowDefinition:
    """Build a root without a final output requirement for target-only checks."""
    return WorkflowDefinition(
        workflow_id="debug_sample",
        entry_point="emit",
        nodes=[debug_python(value=value)],
        inputs=fields or [],
        outputs=[],
    )


def debug_body(value: Any, *, mode: str = "foreach") -> WorkflowDefinition:
    """Build a legal single-member foreach or while body."""
    config: dict[str, Any] = {"body": ["emit"]}
    if mode == "foreach":
        config["items"] = []
    else:
        config.update({"while": {"op": "truthy", "left": True}, "max_iterations": 3})
    return WorkflowDefinition(
        workflow_id="debug_body",
        entry_point="repeat",
        nodes=[Node(key="repeat", type="loop", config=config), debug_python(value=value)],
        edges=[Edge(source="repeat", target="END")],
    )


def debug_nested_json(depth: int) -> Any:
    """Build finite nested lists without depending on Python recursion."""
    value: Any = "leaf"
    for _ in range(depth):
        value = [value]
    return value

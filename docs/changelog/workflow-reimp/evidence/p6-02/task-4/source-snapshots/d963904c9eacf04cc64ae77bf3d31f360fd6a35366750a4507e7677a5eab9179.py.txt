"""Pure workflow definition builders for P4 unit tests."""

from app.workflow.dsl import Edge, FieldDef, FieldType, Node, WorkflowDefinition


def leaf(workflow_id: str = "child", *, version: int = 1, value: str = "v1") -> WorkflowDefinition:
    """Build a task workflow with one literal-producing Python node."""
    field = FieldDef(key="value", type=FieldType.str)
    return WorkflowDefinition(
        workflow_id=workflow_id,
        version=version,
        entry_point="emit",
        outputs=[field],
        nodes=[
            Node(
                key="emit",
                type="python",
                inputs={},
                outputs=[field],
                config={"code": f"def main():\n    return {{'value': {value!r}}}", "sandboxed": False},
            )
        ],
        edges=[Edge(source="emit", target="END")],
    )


def caller(
    workflow_id: str = "parent",
    *,
    child_id: str = "child",
    version: int = 1,
    pin: int | None = 1,
    timeout: int = 600,
) -> WorkflowDefinition:
    """Build a task workflow that calls a pinned child version."""
    field = FieldDef(key="value", type=FieldType.str)
    return WorkflowDefinition(
        workflow_id=workflow_id,
        version=version,
        entry_point="call_child",
        outputs=[field],
        nodes=[
            Node(
                key="call_child",
                type="subworkflow",
                outputs=[field],
                config={"workflow_id": child_id, "version": pin, "inputs_mapping": {}, "timeout": timeout},
            )
        ],
        edges=[Edge(source="call_child", target="END")],
    )


def mapping_child() -> WorkflowDefinition:
    """Child contract used by shared recursive-reference fixture cases."""
    child = leaf()
    child.inputs = [FieldDef(key="payload", type=FieldType.list)]
    return child


def historical_output_consumer() -> WorkflowDefinition:
    """Old pinned child claiming its selected descendant produces list messages."""
    child = caller("child", child_id="grandchild")
    child.nodes[0].outputs[0].type = FieldType.list
    child.nodes.append(
        Node(key="consume", type="llm", inputs={"messages": {"ref": ["nodes", "call_child", "outputs", "value"]}})
    )
    child.edges = [Edge(source="call_child", target="consume"), Edge(source="consume", target="END")]
    child.outputs = [FieldDef(key="response", type=FieldType.str)]
    return child

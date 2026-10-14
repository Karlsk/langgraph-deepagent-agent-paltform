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
            ),
            Node(
                key="result",
                type="output",
                inputs={"value": {"ref": ["nodes", "emit", "outputs", "value"]}},
                outputs=[field.model_copy(deep=True)],
            ),
        ],
        edges=[Edge(source="emit", target="result"), Edge(source="result", target="END")],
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
            ),
            Node(
                key="result",
                type="output",
                inputs={"value": {"ref": ["nodes", "call_child", "outputs", "value"]}},
                outputs=[field.model_copy(deep=True)],
            ),
        ],
        edges=[Edge(source="call_child", target="result"), Edge(source="result", target="END")],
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
    child.nodes = [child.nodes[0]]
    child.nodes.append(
        Node(key="consume", type="llm", inputs={"messages": {"ref": ["nodes", "call_child", "outputs", "value"]}})
    )
    child.edges = [Edge(source="call_child", target="consume"), Edge(source="consume", target="END")]
    child.outputs = [FieldDef(key="response", type=FieldType.str)]
    child.nodes[1].inputs["user_prompt"] = "consume"
    bind_result(child, source="consume", bindings={"response": {"ref": ["nodes", "consume", "outputs", "response"]}})
    return child


def bind_result(defn: WorkflowDefinition, *, source: str, bindings: dict) -> None:
    """Build an explicit formal result at the selected test exit."""
    defn.nodes = [node for node in defn.nodes if node.type != "output"]
    defn.nodes.append(
        Node(key="result", type="output", inputs=bindings, outputs=[f.model_copy(deep=True) for f in defn.outputs])
    )
    defn.edges = [edge for edge in defn.edges if edge.source != source or edge.target != "END"]
    defn.edges.extend([Edge(source=source, target="result"), Edge(source="result", target="END")])

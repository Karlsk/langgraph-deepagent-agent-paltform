"""Final review regressions through validation and the actual workflow compiler."""

from threading import Event
from typing import Any
from langchain_core.messages import AIMessage
from app.workflow.ports import NodeDeps

import pytest
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import MemorySaver

from app.workflow.dsl import ConditionTree, Edge, FieldDef, FieldType, Node, WorkflowDefinition
from app.workflow.graph_builder import GraphBuilder, build_initial_state
from app.workflow.loop_config import LoopConfig as SharedLoopConfig
from app.workflow.nodes.loop_node import LoopConfig as PublicLoopConfig
from app.workflow.state import create_state
from app.workflow.nodes.base import BaseNode
from app.workflow.nodes.factory import register_node_type
from app.workflow.validation import ValidationContext, validate_definition
from app.workflow.var_pool import VarPool
from tests.unit.workflow.semantic_plugins import register_semantic_plugins
from tests.unit.workflow.p4_fixtures import bind_result
from tests.unit.workflow.test_graph_builder import ProbeNode, make_node

pytestmark = pytest.mark.unit
VALUE = FieldDef(key="value", type=FieldType.int, required=False)


def alias_definition(case: str) -> WorkflowDefinition:
    """Each output alias names provider a, at a hand-selected execution phase."""
    register_semantic_plugins("unknown_plugin")
    a = make_node("a", {"value": 7}, [VALUE])
    b = make_node("b", {"other": {"ref": ["output", "value"]}}, [FieldDef(key="other", type=FieldType.int)])
    root = make_node("root", {})
    edges = [Edge(source="a", target="END", condition=ConditionTree(op="truthy", left=False))]
    if case == "self":
        a.inputs = {"value": {"ref": ["output", "value"]}}
        nodes, edges, entry = [a], [], "a"
    elif case == "future":
        nodes, entry = [b, a], "b"
        edges = [Edge(source="b", target="a")]
    elif case == "sibling":
        nodes, entry = [root, a, b], "root"
        edges = [Edge(source="root", target="a"), Edge(source="root", target="b")]
    elif case == "optional":
        nodes, entry = [root, a, b], "root"
        edges += [
            Edge(source="root", target="a", condition=ConditionTree(op="truthy", left=True)),
            Edge(source="root", target="b", condition=ConditionTree(op="truthy", left=False)),
            Edge(source="a", target="b", condition=ConditionTree(op="truthy", left=True)),
        ]
    elif case == "cycle":
        nodes, entry = [b, a], "b"
        edges += [
            Edge(source="b", target="a"),
            Edge(source="a", target="b", condition=ConditionTree(op="truthy", left=True)),
        ]
    else:
        nodes, entry = [a, b], "a"
        edges += [
            Edge(source="a", target="b", condition=ConditionTree(op="truthy", left={"ref": ["output", "value"]}))
        ]
    nodes.append(Node(key="chat_reply", type="llm", is_answer=True, inputs={"user_prompt": "reply"}))
    return WorkflowDefinition(
        workflow_id="output_alias", kind="chat", entry_point=entry, nodes=nodes, edges=edges, outputs=[VALUE]
    )


@pytest.mark.parametrize(
    ("case", "code"),
    [
        ("self", "REF_NOT_GUARANTEED"),
        ("future", "REF_DOWNSTREAM"),
        ("sibling", "REF_SIBLING_INVISIBLE"),
        ("optional", "REF_NOT_GUARANTEED"),
        ("cycle", "REF_DOWNSTREAM"),
    ],
)
def test_output_alias_has_provider_timing(case: str, code: str) -> None:
    """Changing root spelling cannot admit a future, sibling, skipped or stale value."""
    definition = alias_definition(case)
    issues = validate_definition(definition, ValidationContext()).issues
    assert [(issue.code, issue.path) for issue in issues if issue.code != "NODE_CONFIG_INVALID"] == [
        (
            code,
            (
                "nodes",
                "0" if case in {"self", "future", "cycle"} else "2",
                "inputs",
                "value" if case == "self" else "other",
            ),
        )
    ]
    assert "output.value" in issues[0].message


def test_formal_result_alias_is_available_to_its_end_condition() -> None:
    """A formal output can read its own completed binding in an END condition."""
    definition = WorkflowDefinition(
        workflow_id="output_alias",
        entry_point="a",
        nodes=[Node(key="a", type="output", inputs={"value": 7}, outputs=[VALUE])],
        outputs=[VALUE],
        edges=[
            Edge(source="a", target="END", condition=ConditionTree(op="truthy", left={"ref": ["output", "value"]}))
        ],
    )
    assert validate_definition(definition, ValidationContext()).ok
    final = (
        GraphBuilder()
        .build_graph(definition)
        .compiled_graph.invoke(build_initial_state(definition, {}, secrets_env={}))
    )
    assert final["output"] == {"value": 7}


TRUE_VALUES = [True, 1, 1.0, "1", "true", "TRUE", "True", "t", "T", "yes", "YES", "y", "Y", "on", "ON", b"true"]
FALSE_VALUES = [False, 0, 0.0, "0", "false", "FALSE", "False", "f", "F", "no", "NO", "n", "N", "off", "OFF", b"false"]


@pytest.mark.parametrize("parallel", TRUE_VALUES + FALSE_VALUES)
def test_loop_boolean_coercions_compile_and_execute(parallel: Any) -> None:
    """All Pydantic bool spellings reach the same channel/compiler/runtime recipe."""
    definition = WorkflowDefinition(
        workflow_id="coercion",
        entry_point="batch",
        nodes=[
            Node(key="batch", type="loop", config={"body": ["a"], "items": [1], "parallel": parallel}),
            make_node("a", {"value": 7}, [VALUE]),
            Node(
                key="result",
                type="output",
                inputs={"collected": {"ref": ["nodes", "batch", "outputs", "collected"]}},
                outputs=[FieldDef(key="collected", type=FieldType.list)],
            ),
        ],
        edges=[Edge(source="batch", target="result")],
        outputs=[FieldDef(key="collected", type=FieldType.list)],
    )
    assert validate_definition(definition, ValidationContext()).ok
    builder = GraphBuilder()
    final = builder.build_graph(definition).compiled_graph.invoke(
        build_initial_state(definition, {}, secrets_env={}), {"recursion_limit": builder.recursion_limit(definition)}
    )
    assert final["output"] == {"collected": [{"iteration_index": 0, "outputs": {"a": {"value": 7}}}]}


@pytest.mark.parametrize("precheck", TRUE_VALUES + FALSE_VALUES)
def test_loop_precheck_uses_normalized_phase(precheck: Any) -> None:
    """False-like strings permit late cursor refs; true-like forms forbid them."""
    is_true = precheck in TRUE_VALUES
    definition = WorkflowDefinition(
        workflow_id="precheck",
        entry_point="batch",
        nodes=[
            Node(
                key="batch",
                type="loop",
                config={
                    "body": ["a"],
                    "items": [1, 2],
                    "check_before_first": precheck,
                    "exit_when": {"op": "eq", "left": {"ref": ["sys", "iteration_index"]}, "right": 0},
                },
            ),
            make_node("a", {"value": 7}, [VALUE]),
            Node(
                key="result",
                type="output",
                inputs={"collected": {"ref": ["nodes", "batch", "outputs", "collected"]}},
                outputs=[FieldDef(key="collected", type=FieldType.list)],
            ),
        ],
        edges=[Edge(source="batch", target="result")],
        outputs=[FieldDef(key="collected", type=FieldType.list)],
    )
    issues = validate_definition(definition, ValidationContext()).issues
    if is_true:
        assert [issue.code for issue in issues] == ["CHECK_BEFORE_FIRST_SCOPE"]
        definition.nodes[0].config["exit_when"] = {"op": "truthy", "left": True}
    else:
        assert not issues
    builder = GraphBuilder()
    final = builder.build_graph(definition).compiled_graph.invoke(
        build_initial_state(definition, {}, secrets_env={}), {"recursion_limit": builder.recursion_limit(definition)}
    )
    assert final["output"]["collected"] == (
        [] if is_true else [{"iteration_index": 0, "outputs": {"a": {"value": 7}}}]
    )


@pytest.mark.parametrize("key", ["parallel", "check_before_first"])
@pytest.mark.parametrize("value", [[], {}, "not_a_bool", 2, None])
def test_loop_invalid_bool_is_structured(key: str, value: Any) -> None:
    """Invalid bool values stay save issues, never exceptions from scope assembly."""
    definition = WorkflowDefinition(
        workflow_id="invalid",
        entry_point="batch",
        nodes=[Node(key="batch", type="loop", config={"body": ["a"], "items": [1], key: value}), make_node("a", {})],
        outputs=[FieldDef(key="collected", type=FieldType.list)],
    )
    bind_result(
        definition, source="batch", bindings={"collected": {"ref": ["nodes", "batch", "outputs", "collected"]}}
    )
    issues = validate_definition(definition, ValidationContext()).issues
    assert [(issue.code, issue.path) for issue in issues if issue.code != "NODE_CONFIG_INVALID"] == [
        ("LOOP_CONFIG_INVALID", ("nodes", "0", "config", key))
    ]


class ClearingNode(BaseNode):
    """Return a field once, then omit it; drive the real cycle through metadata."""

    def __init__(
        self, key: str, config: dict[str, Any], inputs: Any = None, outputs: Any = None, deps: Any = None
    ) -> None:
        """Use the ordinary node wrapper and contract checks."""
        super().__init__(key, "final_clear", config, outputs, deps)

    def validate_config(self) -> None:
        pass

    def execute(self, pool: VarPool) -> dict[str, Any]:
        count = pool.get_or(("nodes", self.key, "meta", "count"), 0) + 1
        pool.set_meta("count", count)
        return {"value": 7} if count == 1 else dict(self.config.get("last", {}))


class _ReplyModel:
    def invoke(self, messages: Any, config: Any = None) -> AIMessage:
        return AIMessage(content="ready")


def _chat_projection_definition(definition: WorkflowDefinition) -> WorkflowDefinition:
    """Qualify projection regressions as current chat graphs with a real text outlet."""
    definition.kind = "chat"
    entry = definition.entry_point
    definition.nodes.extend(
        [
            Node(
                key="chat_start",
                type="python",
                config={"code": 'def main():\n    return {"ready": True}'},
                outputs=[FieldDef(key="ready", type=FieldType.bool)],
            ),
            Node(
                key="reply",
                type="llm",
                config={"provider_ref": "offline/reply"},
                inputs={"user_prompt": "ready"},
                is_answer=True,
            ),
        ]
    )
    definition.entry_point = "chat_start"
    definition.edges.extend([Edge(source="chat_start", target=entry), Edge(source="chat_start", target="reply")])
    return definition


@pytest.mark.parametrize("last", [{}, {"other": True}])
@pytest.mark.parametrize("parallel_peer", [False, True])
def test_terminal_projection_replaces_owned_fields_across_checkpoint(
    last: dict[str, Any], parallel_peer: bool
) -> None:
    """A cyclic producer clears its keys without losing a distinct terminal's fields."""
    register_node_type("final_clear", ClearingNode)
    a = Node(
        key="a",
        type="final_clear",
        config={"last": last},
        outputs=[VALUE, FieldDef(key="other", type=FieldType.bool, required=False)],
    )
    edges = [
        Edge(
            source="a",
            target="a",
            condition=ConditionTree(op="lt", left={"ref": ["nodes", "a", "meta", "count"]}, right=2),
        ),
        Edge(
            source="a",
            target="END",
            condition=ConditionTree(op="ge", left={"ref": ["nodes", "a", "meta", "count"]}, right=2),
        ),
    ]
    nodes = [a]
    outputs = [VALUE]
    if parallel_peer:
        nodes += [make_node("root", {}), make_node("peer", {"kept": "yes"})]
        edges += [Edge(source="root", target="a"), Edge(source="root", target="peer")]
        outputs += [FieldDef(key="kept")]
    definition = WorkflowDefinition(
        workflow_id="clear",
        entry_point="root" if parallel_peer else "a",
        nodes=nodes,
        edges=edges,
        outputs=outputs,
        max_cycles=2,
    )
    definition = _chat_projection_definition(definition)
    assert validate_definition(definition, ValidationContext()).ok
    builder = GraphBuilder(deps=NodeDeps(chat_model_factory=lambda *_: _ReplyModel()))
    graph = builder.build_graph(definition).compiled_graph
    graph.checkpointer = MemorySaver()
    config: RunnableConfig = {
        "configurable": {"thread_id": "clear"},
        "recursion_limit": builder.recursion_limit(definition),
    }
    first = graph.invoke(
        build_initial_state(definition, {"query": "hello", "history": []}, secrets_env={}),
        config,
        interrupt_after=["a"],
    )
    assert first["output"]["value"] == 7
    final = graph.invoke(None, config)
    assert final["nodes__a__outputs"] == last
    expected = {"kept": "yes"} if parallel_peer else {}
    assert final["output"] == expected
    assert graph.get_state(config).values["output"] == expected


def test_projection_pending_clear_survives_failed_peer_resume(monkeypatch: pytest.MonkeyPatch) -> None:
    """A serialized pending clear is replayed after another parallel writer fails."""
    register_node_type("final_clear", ClearingNode)
    a = Node(key="a", type="final_clear", outputs=[VALUE])
    nodes = [make_node("root", {}), a, make_node("delay", {}), make_node("peer", {"kept": "yes"})]
    edges = [
        Edge(source="root", target="a"),
        Edge(source="root", target="delay"),
        Edge(source="delay", target="peer"),
        Edge(
            source="a",
            target="a",
            condition=ConditionTree(op="lt", left={"ref": ["nodes", "a", "meta", "count"]}, right=2),
        ),
        Edge(
            source="a",
            target="END",
            condition=ConditionTree(op="ge", left={"ref": ["nodes", "a", "meta", "count"]}, right=2),
        ),
    ]
    definition = WorkflowDefinition(
        workflow_id="pending_clear",
        entry_point="root",
        nodes=nodes,
        edges=edges,
        outputs=[VALUE, FieldDef(key="kept")],
        max_cycles=2,
    )
    definition = _chat_projection_definition(definition)
    assert validate_definition(definition, ValidationContext()).ok
    original_peer = ProbeNode.execute
    original_clear = ClearingNode.execute
    executions: list[str] = []
    failed = False
    clear_saved = Event()

    def peer(node: ProbeNode, pool: VarPool) -> dict[str, Any]:
        nonlocal failed
        if node.key == "peer" and not failed:
            failed = True
            assert clear_saved.wait(5)
            raise ValueError("peer_paused")
        return original_peer(node, pool)

    def clear(node: ClearingNode, pool: VarPool) -> dict[str, Any]:
        executions.append(node.key)
        return original_clear(node, pool)

    monkeypatch.setattr(ProbeNode, "execute", peer)
    monkeypatch.setattr(ClearingNode, "execute", clear)
    builder = GraphBuilder(deps=NodeDeps(chat_model_factory=lambda *_: _ReplyModel()))
    graph = builder.build_graph(definition).compiled_graph
    saver = MemorySaver()
    persist_writes = saver.put_writes

    def observe_writes(config: Any, writes: Any, task_id: str, task_path: str = "") -> None:
        persist_writes(config, writes, task_id, task_path)
        if any(channel == "output" and value == [["value"], {}] for channel, value in writes):
            clear_saved.set()

    monkeypatch.setattr(saver, "put_writes", observe_writes)
    graph.checkpointer = saver
    config: RunnableConfig = {
        "configurable": {"thread_id": "pending"},
        "recursion_limit": builder.recursion_limit(definition),
    }
    with pytest.raises(ValueError, match="peer_paused"):
        graph.invoke(build_initial_state(definition, {"query": "hello", "history": []}, secrets_env={}), config)
    checkpoint = saver.get_tuple(config)
    assert checkpoint is not None
    assert checkpoint.checkpoint["channel_values"]["output"] == {"value": 7}
    assert any(channel == "output" and value == [["value"], {}] for _, channel, value in checkpoint.pending_writes), (
        checkpoint.pending_writes
    )
    final = graph.invoke(None, config)
    assert final["output"] == {"kept": "yes"}
    assert executions == ["a", "a"]
    assert graph.get_state(config).values["output"] == {"kept": "yes"}
    assert create_state(definition).model_validate(final).model_dump()["output"] == {"kept": "yes"}


def test_loop_public_model_remains_the_shared_parser() -> None:
    """The frozen import remains the same class used by state and validation."""
    assert PublicLoopConfig is SharedLoopConfig
    assert PublicLoopConfig.model_validate({"body": ["a"], "items": [], "parallel": "true"}).parallel is True

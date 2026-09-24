"""Unit tests for the variable catalog builder (spec-p2 TC-P2-13, CONTRACT §4.6).

The catalog is the frontend variable picker's only data source (spec-p2 §10):
full ref paths per entry, the node type's **effective** outputs contract
(declared wins, empty falls back to the frozen defaults), ``type: json`` left
unexpanded (§3.4 blackbox), nesting capped at ``MAX_FIELDS_DEPTH``, loop body
members marked ``scope=loop_body`` with their owning loop, and no ``secrets``
section (R5: the picker must never enumerate credential keys).

Shape decisions closed 2026-09-24: full ref paths; ``sys.iteration_*`` listed
only when the definition contains a loop node; react ``tools`` gets no catalog
section (CONTRACT §12-6); ``NodeCatalog.meta`` lists ``finished_at`` only.
Zero network / zero LLM / zero external services.
"""

from __future__ import annotations

from typing import Any

import pytest

from app.workflow.catalog import _SYS_TYPES, CatalogEntry, NodeCatalog, VariableCatalog, build_catalog
from app.workflow.dsl import ConditionOp, ConditionTree, Edge, FieldDef, FieldType, Node, StateVar, WorkflowDefinition
from app.workflow.topology import analyze_topology
from app.workflow.validation import (
    MAX_FIELDS_DEPTH,
    SYS_BOOTSTRAP_KEYS,
    SYS_CHAT_KEYS,
    SYS_LOOP_KEYS,
)

pytestmark = pytest.mark.unit


def _field(key: str, type_: FieldType = FieldType.str, **kwargs: Any) -> FieldDef:
    return FieldDef(key=key, type=type_, **kwargs)


def _node(key: str, type_: str, outputs: list[FieldDef] | None = None, config: dict[str, Any] | None = None) -> Node:
    return Node(key=key, type=type_, config=config or {}, outputs=outputs or [])


def _defn(
    nodes: list[Node],
    *,
    kind: str = "task",
    inputs: list[FieldDef] | None = None,
    config: dict[str, Any] | None = None,
    state: dict[str, StateVar] | None = None,
    entry_point: str | None = None,
) -> WorkflowDefinition:
    return WorkflowDefinition(
        workflow_id="catalog_probe",
        kind=kind,  # pyright: ignore[reportArgumentType]
        entry_point=entry_point or nodes[0].key,
        inputs=inputs or [],
        config=config or {},
        state=state or {},
        nodes=nodes,
    )


def _paths(entries: list[CatalogEntry]) -> list[list[str]]:
    return [entry.path for entry in entries]


def _types(entries: list[CatalogEntry]) -> dict[str, str]:
    return {".".join(entry.path): entry.type for entry in entries}


class TestSysSection:
    """``sys`` is a closed key set — the catalog lists exactly what refs may use."""

    def test_task_kind_exposes_only_the_bootstrap_keys(self) -> None:
        catalog = build_catalog(_defn([_node("step", "probe")]))
        assert _paths(catalog.sys) == [["sys", "trace_id"], ["sys", "run_id"], ["sys", "started_at"]]
        assert set(_types(catalog.sys).values()) == {"str"}

    def test_chat_kind_adds_the_history_keys(self) -> None:
        """V-12: sys.history / sys.history_text exist for kind=chat only."""
        catalog = build_catalog(_defn([_node("step", "probe")], kind="chat"))
        assert _types(catalog.sys) == {
            "sys.trace_id": "str",
            "sys.run_id": "str",
            "sys.started_at": "str",
            "sys.history": "list",
            "sys.history_text": "str",
        }

    def test_loop_definition_adds_the_iteration_cursor_keys(self) -> None:
        loop = _node("loop1", "loop", config={"body": ["step"], "items": {"ref": ["input", "items"]}})
        catalog = build_catalog(_defn([loop, _node("step", "probe")]))
        assert ["sys", "iteration_index"] in _paths(catalog.sys)
        assert ["sys", "iteration_item"] in _paths(catalog.sys)
        assert _types(catalog.sys)["sys.iteration_index"] == "int"

    def test_definition_without_a_loop_omits_the_cursor_keys(self) -> None:
        """Clarified 2026-09-24: the cursor keys are loop-conditional, not always on."""
        catalog = build_catalog(_defn([_node("step", "probe")]))
        assert "sys.iteration_index" not in _types(catalog.sys)
        assert "sys.iteration_item" not in _types(catalog.sys)


class TestInputConfigState:
    """The three host-owned roots keep the ref rules of §3.4 / V-19."""

    def test_input_fields_expand_to_the_declared_depth(self) -> None:
        defn = _defn(
            [_node("step", "probe")],
            inputs=[
                _field("query"),
                _field(
                    "user",
                    FieldType.object,
                    fields=[_field("name"), _field("age", FieldType.int)],
                ),
            ],
        )
        catalog = build_catalog(defn)
        assert _paths(catalog.input) == [
            ["input", "query"],
            ["input", "user"],
            ["input", "user", "name"],
            ["input", "user", "age"],
        ]
        assert _types(catalog.input)["input.user.age"] == "int"

    def test_expansion_stops_at_the_frozen_depth_cap(self) -> None:
        """MAX_FIELDS_DEPTH is the ref ceiling, so the catalog must not exceed it."""
        deep = _field(
            "a",
            FieldType.object,
            fields=[
                _field(
                    "b",
                    FieldType.object,
                    fields=[
                        _field(
                            "c",
                            FieldType.object,
                            fields=[_field("d", FieldType.object, fields=[_field("e")])],
                        )
                    ],
                )
            ],
        )
        catalog = build_catalog(_defn([_node("step", "probe")], inputs=[deep]))
        assert _paths(catalog.input) == [
            ["input", "a"],
            ["input", "a", "b"],
            ["input", "a", "b", "c"],
        ]
        assert len(catalog.input[-1].path) == MAX_FIELDS_DEPTH + 1  # root segment + 3 levels

    def test_json_field_is_a_blackbox(self) -> None:
        """§3.4 hard rule 2: a json field is passable as a whole, never sub-pathed."""
        defn = _defn([_node("fetch", "http")])
        catalog = build_catalog(defn)
        response_paths = [path for path in _paths(catalog.nodes["fetch"].outputs) if path[-1] == "response"]
        assert response_paths == [["nodes", "fetch", "outputs", "response"]]
        assert _types(catalog.nodes["fetch"].outputs)["nodes.fetch.outputs.response"] == "json"

    def test_config_exposes_top_level_keys_only(self) -> None:
        """``_check_flat_root``: config values are host-owned, only the key is a contract."""
        defn = _defn([_node("step", "probe")], config={"threshold": 3, "targets": {"a": 1}})
        catalog = build_catalog(defn)
        assert _paths(catalog.config) == [["config", "threshold"], ["config", "targets"]]
        assert set(_types(catalog.config).values()) == {"json"}

    def test_state_entries_carry_type_and_reducer(self) -> None:
        """§4.6: the state section annotates the reducer (V-19/V-20 write semantics)."""
        defn = _defn(
            [_node("step", "probe")],
            state={
                "rounds": StateVar(type=FieldType.int, default=0),
                "seen": StateVar(type=FieldType.list, reducer="add"),
            },
        )
        catalog = build_catalog(defn)
        assert _paths(catalog.state) == [["state", "rounds"], ["state", "seen"]]
        assert _types(catalog.state) == {"state.rounds": "int", "state.seen": "list"}
        assert catalog.state[0].description == "reducer=last"
        assert catalog.state[1].description == "reducer=add"


class TestNodeSection:
    """Per-node contracts, meta and loop scoping."""

    def test_undeclared_outputs_fall_back_to_the_type_defaults(self) -> None:
        catalog = build_catalog(_defn([_node("ask", "llm")]))
        assert _paths(catalog.nodes["ask"].outputs) == [
            ["nodes", "ask", "outputs", "response"],
            ["nodes", "ask", "outputs", "model"],
            ["nodes", "ask", "outputs", "tokens"],
            ["nodes", "ask", "outputs", "tokens", "in"],
            ["nodes", "ask", "outputs", "tokens", "out"],
            ["nodes", "ask", "outputs", "tokens", "total"],
        ]
        assert catalog.nodes["ask"].kind == "llm"

    def test_declared_outputs_win_over_the_defaults(self) -> None:
        """Mirrors ``effective_outputs``: a non-empty declaration replaces the defaults."""
        node = _node("ask", "llm", outputs=[_field("answer"), _field("score", FieldType.float)])
        catalog = build_catalog(_defn([node]))
        assert _paths(catalog.nodes["ask"].outputs) == [
            ["nodes", "ask", "outputs", "answer"],
            ["nodes", "ask", "outputs", "score"],
        ]

    def test_unknown_node_type_has_no_default_contract(self) -> None:
        """Plugin types are unconstrained (R4): the catalog lists nothing rather than guessing."""
        catalog = build_catalog(_defn([_node("custom", "probe")]))
        assert catalog.nodes["custom"].outputs == []
        assert catalog.nodes["custom"].kind == "probe"

    def test_meta_lists_finished_at_only(self) -> None:
        """Clarified 2026-09-24: ``finished_at`` is the only meta key refs may use."""
        catalog = build_catalog(_defn([_node("step", "probe")]))
        assert catalog.nodes["step"].meta == [
            CatalogEntry(path=["nodes", "step", "meta", "finished_at"], type="str")
        ]

    def test_loop_body_members_are_scoped_to_their_loop(self) -> None:
        """spec-p2 §10: body outputs are only pickable inside the body."""
        loop = _node("loop1", "loop", config={"body": ["inner"], "items": {"ref": ["input", "items"]}})
        catalog = build_catalog(_defn([loop, _node("inner", "probe"), _node("tail", "probe")]))
        assert catalog.nodes["inner"].scope == "loop_body"
        assert catalog.nodes["inner"].loop_key == "loop1"
        assert catalog.nodes["loop1"].scope == "global"
        assert catalog.nodes["loop1"].loop_key is None
        assert catalog.nodes["tail"].scope == "global"

    def test_nested_body_member_reports_the_innermost_loop(self) -> None:
        outer = _node("outer", "loop", config={"body": ["inner_loop"], "items": {"ref": ["input", "a"]}})
        inner = _node("inner_loop", "loop", config={"body": ["deep"], "items": {"ref": ["input", "b"]}})
        catalog = build_catalog(_defn([outer, inner, _node("deep", "probe")]))
        assert catalog.nodes["inner_loop"].loop_key == "outer"
        assert catalog.nodes["deep"].loop_key == "inner_loop"

    def test_loop_node_exposes_collected(self) -> None:
        """V-08: ``nodes.<loop>.outputs.collected`` is the only product leaving a body."""
        loop = _node("loop1", "loop", config={"body": ["inner"], "items": {"ref": ["input", "items"]}})
        catalog = build_catalog(_defn([loop, _node("inner", "probe")]))
        assert _paths(catalog.nodes["loop1"].outputs) == [["nodes", "loop1", "outputs", "collected"]]

    def test_react_node_exposes_no_tool_inventory(self) -> None:
        """CONTRACT §12-6 closed: the catalog is a variable catalog, not a tool registry."""
        catalog = build_catalog(_defn([_node("agent", "react")]))
        node_catalog = catalog.nodes["agent"]
        assert node_catalog.kind == "react"
        assert set(NodeCatalog.model_fields) == {"key", "kind", "outputs", "meta", "scope", "loop_key"}
        assert _paths(node_catalog.outputs) == [
            ["nodes", "agent", "outputs", "result"],
            ["nodes", "agent", "outputs", "messages"],
        ]


class TestCatalogShape:
    """The frozen §4.6 model surface and wire readiness."""

    def test_sections_are_frozen_and_exclude_secrets(self) -> None:
        """R5/H6: no credential keys are ever enumerated for the picker."""
        assert set(VariableCatalog.model_fields) == {"sys", "input", "config", "state", "nodes"}
        catalog = build_catalog(_defn([_node("step", "probe")]))
        assert "secrets" not in catalog.model_dump(mode="json")

    def test_catalog_is_json_serializable_for_the_wire(self) -> None:
        catalog = build_catalog(_defn([_node("step", "probe")], inputs=[_field("query")]))
        dumped = catalog.model_dump(mode="json")
        assert dumped["input"] == [{"path": ["input", "query"], "type": "str", "description": ""}]
        assert dumped["nodes"]["step"]["scope"] == "global"
        assert dumped["nodes"]["step"]["loop_key"] is None

    def test_sys_type_table_matches_the_validation_closed_set(self) -> None:
        """Drift lock: the catalog may only type keys ``check_refs`` accepts as sys refs."""
        assert set(_SYS_TYPES) == SYS_BOOTSTRAP_KEYS | SYS_CHAT_KEYS | SYS_LOOP_KEYS


def test_fix01_catalog_scope_uses_explicit_body_facts_for_unknown_drafts() -> None:
    """Conditional body membership stays stable when node/member lists move."""
    defn = _defn(
        [
            _node("finish", "uninstalled_plugin", outputs=[_field("result")]),
            _node("right", "subworkflow", config={"workflow_id": "unloaded_child"}),
            _node("batch", "loop", config={"body": ["finish", "right", "choose", "left"], "items": [1]}),
            _node("choose", "uninstalled_plugin"),
            _node("left", "uninstalled_plugin"),
        ],
        entry_point="batch",
    )
    defn.edges = [
        Edge(source="choose", target="left", condition=ConditionTree(op=ConditionOp.truthy, left=True)),
        Edge(source="choose", target="right", condition=ConditionTree(op=ConditionOp.truthy, left=False)),
        Edge(source="left", target="finish"),
        Edge(source="right", target="finish"),
    ]
    facts = analyze_topology(defn)
    assert facts.issues == ()
    catalog = build_catalog(defn)
    assert catalog.nodes["batch"].scope == "global"
    for key in ("choose", "left", "right", "finish"):
        assert catalog.nodes[key].scope == "loop_body"
        assert catalog.nodes[key].loop_key == facts.body_owner[key] == "batch"
    assert _paths(catalog.nodes["finish"].outputs) == [["nodes", "finish", "outputs", "result"]]
    defn.nodes.reverse()
    defn.nodes[2].config["body"].reverse()
    assert build_catalog(defn).nodes == catalog.nodes

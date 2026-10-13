"""Read-only snippet admission distinguishes blocked structure from editable drafts."""

from copy import deepcopy
from typing import Any

import pytest

from app.workflow.snippet import _prepare_snippet
from app.workflow.snippet_models import SnippetBinding, SnippetLimits, _snippet_wire
from app.workflow.validation import ValidationContext
from tests.unit.workflow.snippet_fixtures import loop_definition, pinned_subworkflow_context

from tests.unit.workflow.semantic_plugins import register_semantic_plugins

pytestmark = pytest.mark.unit


def target() -> dict[str, Any]:
    """A real empty editable target has no fabricated entry or node."""
    return {"workflow_id": "target", "entry_point": "", "nodes": [], "edges": []}


def document(nodes: list[dict[str, Any]] | None = None, edges: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Untrusted minimal wire document."""
    register_semantic_plugins("future_plugin")
    return {
        "format": "workflow-snippet",
        "snippet_version": 1,
        "schema_version": "2",
        "source": {"workflow_id": "source", "kind": "task"},
        "nodes": nodes if nodes is not None else [{"key": "copy", "type": "future_plugin"}],
        "edges": edges or [],
        "layout": {},
        "dependencies": [],
    }


def prepare(
    draft: dict[str, Any],
    snippet: dict[str, Any],
    pairs: list[tuple[list[str], list[str]]] | None = None,
    ctx: ValidationContext | None = None,
    limits: SnippetLimits | None = None,
) -> Any:
    """Call the pure entry with actual typed bindings and committed facts."""
    return _prepare_snippet(
        draft,
        snippet=snippet,
        bindings=tuple(SnippetBinding(source=a, target=b) for a, b in pairs or []),
        ctx=ctx or ValidationContext(),
        limits=limits or SnippetLimits(),
    )


def external(path: list[str], *, input_key: str = "value", node_type: str = "future_plugin") -> dict[str, Any]:
    """One actual read plus a deliberately non-authoritative source type hint."""
    snippet = document([{"key": "copy", "type": node_type, "inputs": {input_key: {"ref": path}}}])
    snippet["dependencies"] = [
        {"path": path, "type": "str", "fields": None, "uses": [["nodes", "0", "inputs", input_key]]}
    ]
    return snippet


def codes(report: Any) -> set[str]:
    """Read diagnostic codes without depending on private report internals."""
    return {issue.code for issue in report.issues}


def test_draft_classification_uses_cause_not_code() -> None:
    """Empty entry is editable while an actual illegal endpoint blocks."""
    valid = prepare(target(), document())
    assert valid.ready_to_apply and valid.report.ok
    assert "ENTRY_MISSING" in codes(valid.draft_report)
    assert "KIND_OUTPUTS_REQUIRED" in codes(valid.draft_report)
    invalid = document(edges=[{"source": "copy", "target": "missing"}])
    rejected = prepare(target(), invalid)
    assert not rejected.ready_to_apply and rejected.prepared is None
    assert "GRAPH_TOPOLOGY_INVALID" in codes(rejected.report)


def test_missing_bindings_returns_no_patch() -> None:
    """Same-name declaration cannot silently authorize an unfilled binding."""
    draft = target()
    draft["inputs"] = [{"key": "data"}]
    result = prepare(draft, external(["input", "data"]))
    assert not result.ready_to_apply and result.prepared is None
    assert result.remaining_dependencies == [["input", "data"]]
    assert codes(result.report) == {"SNIPPET_BINDING_MISSING"}


@pytest.mark.parametrize("mutation", ["delete", "extra", "fake_use", "fake_type"])
def test_metadata_cannot_hide_real_dependencies(mutation: str) -> None:
    """Only actual paths and positions can create requirements or type obligations."""
    draft = target()
    draft["inputs"] = [{"key": "data", "type": "int"}]
    snippet = external(["input", "source"], input_key="url", node_type="http")
    if mutation == "delete":
        snippet["dependencies"] = []
    elif mutation == "extra":
        snippet["dependencies"].append({"path": ["input", "other"], "type": None, "fields": None, "uses": []})
    elif mutation == "fake_use":
        snippet["dependencies"][0]["uses"] = [["nodes", "0", "inputs", "unused"]]
    else:
        snippet["dependencies"][0]["type"] = "int"
    result = prepare(draft, snippet, [(["input", "source"], ["input", "data"])])
    assert not result.ready_to_apply and result.prepared is None
    if mutation in {"delete", "extra"}:
        assert not result.report.ok
    else:
        assert "REF_TYPE_INCOMPATIBLE" in codes(result.report)
        assert result.requirements[0].uses == [["nodes", "0", "inputs", "url"]]


@pytest.mark.parametrize(
    "destination,expected",
    [
        (["input", "absent"], "REF_NOT_FOUND"),
        (["input", "black", "child"], "JSON_BLACKBOX_PATH"),
        (["state", "n", "child"], "REF_DEPTH_EXCEEDED"),
        (["sys", "history"], "REF_NOT_FOUND"),
        (["sys", "iteration_index"], "REF_LOOP_SCOPE"),
    ],
)
def test_bindings_validate_full_path_type_and_sys_scope(destination: list[str], expected: str) -> None:
    """Formal target existence, blackbox and cursor rules remain blockers."""
    draft = target()
    draft["inputs"] = [{"key": "black", "type": "json"}]
    draft["state"] = {"n": {"type": "int", "default": 0}}
    result = prepare(draft, external(["input", "original"]), [(["input", "original"], destination)])
    assert expected in codes(result.report)
    assert result.prepared is None


@pytest.mark.parametrize(
    "pairs",
    [
        ([(["input", "original"], ["sys", "trace_id"])] * 2),
        [(["input", "extra"], ["sys", "trace_id"])],
        [(["sys", "trace_id"], ["input", "data"])],
    ],
)
def test_duplicate_extra_and_generated_binding_sources_are_rejected(pairs: list[tuple[list[str], list[str]]]) -> None:
    """No duplicate, invented or generated read may be rebound."""
    result = prepare(target(), external(["input", "original"]), pairs)
    assert "SNIPPET_BINDING_INVALID" in codes(result.report)
    assert result.prepared is None


def test_sys_target_is_a_read_and_secret_candidates_contain_no_values() -> None:
    """Bootstrap sys reads are legal and secret metadata excludes host source names."""
    draft = target()
    draft["secrets"] = {"token": {"env": "PRIVATE_ENV_NAME"}}
    draft["config"] = {"api": "private_value"}
    result = prepare(draft, external(["input", "original"]), [(["input", "original"], ["sys", "trace_id"])])
    assert result.ready_to_apply
    variables = [_snippet_wire(item) for item in result.variables]
    assert {
        "path": ["secrets", "token"],
        "type": None,
        "fields": None,
        "scope": "global",
        "loop_key": None,
    } in variables
    assert "PRIVATE_ENV_NAME" not in str(variables) and "private_value" not in str(variables)
    assert len([item for item in variables if item["path"] == ["sys", "trace_id"]]) == 1


def test_binding_target_is_not_renamed_twice_in_prepared_patch() -> None:
    """The full orchestrator distinguishes existing fetch from copied fetch."""
    draft = target()
    draft["entry_point"] = "fetch"
    draft["nodes"] = [{"key": "fetch", "type": "future_plugin", "outputs": [{"key": "response"}]}]
    snippet = document(
        [
            {"key": "fetch", "type": "future_plugin", "outputs": [{"key": "response"}]},
            {
                "key": "use",
                "type": "future_plugin",
                "inputs": {
                    "internal": {"ref": ["nodes", "fetch", "outputs", "response"]},
                    "external": {"ref": ["input", "fetch"]},
                },
            },
        ],
        [{"source": "fetch", "target": "use", "label": "fetch"}],
    )
    snippet["dependencies"] = [
        {"path": ["input", "fetch"], "type": "str", "fields": None, "uses": [["nodes", "1", "inputs", "external"]]}
    ]
    result = prepare(draft, snippet, [(["input", "fetch"], ["nodes", "fetch", "outputs", "response"])])
    assert result.ready_to_apply, result.report
    assert result.key_mapping == {"fetch": "fetch_copy", "use": "use"}
    assert result.prepared.nodes[1].inputs == {
        "internal": {"ref": ["nodes", "fetch_copy", "outputs", "response"]},
        "external": {"ref": ["nodes", "fetch", "outputs", "response"]},
    }
    assert result.prepared.edges[0].label == "fetch"
    assert "REF_SIBLING_INVISIBLE" in codes(result.draft_report)


def test_original_keys_reserved_suffix_skips_and_length_limit() -> None:
    """Later original keys are reserved before allocating conflicting copies."""
    draft = target()
    draft["nodes"] = [{"key": key, "type": "future_plugin"} for key in ["fetch", "fetch_copy_2", "x" * 128]]
    snippet = document([{"key": key, "type": "future_plugin"} for key in ["fetch", "fetch_copy", "x" * 128]])
    result = prepare(draft, snippet)
    assert result.ready_to_apply
    assert result.key_mapping["fetch"] == "fetch_copy_3"
    assert result.key_mapping["fetch_copy"] == "fetch_copy"
    assert result.key_mapping["x" * 128] == "x" * 123 + "_copy"
    assert all(len(key) <= 128 for key in result.key_mapping.values())


def test_uuid_key_conflict_receives_fresh_uuid() -> None:
    """Uuid keys cannot take the ``_copy`` suffix; conflicts get a fresh uuid4."""
    import re

    node_key = "3b241101-e2bb-4255-8caf-4136c566a962"
    draft = target()
    draft["nodes"] = [{"key": node_key, "type": "future_plugin"}]
    snippet = document([{"key": node_key, "type": "future_plugin"}])
    result = prepare(draft, snippet)
    assert result.ready_to_apply
    renamed = result.key_mapping[node_key]
    assert renamed != node_key
    assert renamed != f"{node_key}_copy"
    assert re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", renamed)
    assert result.prepared.nodes[0].key == renamed


def test_parent_and_child_paths_require_independent_bindings() -> None:
    """A parent binding cannot imply its child's redirect."""
    draft = target()
    draft["inputs"] = [{"key": "data", "type": "object", "fields": [{"key": "leaf"}]}]
    snippet = external(["input", "old"])
    snippet["nodes"][0]["inputs"]["child"] = {"ref": ["input", "old", "leaf"]}
    snippet["dependencies"].append({"path": ["input", "old", "leaf"], "type": "str", "fields": None, "uses": []})
    result = prepare(draft, snippet, [(["input", "old"], ["input", "data"])])
    assert result.remaining_dependencies == [["input", "old", "leaf"]]
    assert result.prepared is None
    complete = prepare(
        draft, snippet, [(["input", "old"], ["input", "data"]), (["input", "old", "leaf"], ["input", "data", "leaf"])]
    )
    assert complete.ready_to_apply
    assert complete.prepared.nodes[0].inputs["child"] == {"ref": ["input", "data", "leaf"]}


def test_internal_downstream_and_cross_body_are_blockers() -> None:
    """Detached editing cannot legalize internal downstream or loop boundary reads."""
    snippet = document(
        [
            {"key": "a", "type": "future_plugin", "inputs": {"bad": {"ref": ["nodes", "b", "outputs", "value"]}}},
            {"key": "b", "type": "future_plugin", "outputs": [{"key": "value"}]},
        ],
        [{"source": "a", "target": "b"}],
    )
    result = prepare(target(), snippet)
    assert "REF_DOWNSTREAM" in codes(result.report) and result.prepared is None
    snippet = document(
        [
            {"key": "loop", "type": "loop", "config": {"body": ["body"], "items": []}},
            {"key": "body", "type": "future_plugin", "outputs": [{"key": "value"}]},
            {"key": "use", "type": "future_plugin", "inputs": {"bad": {"ref": ["nodes", "body", "outputs", "value"]}}},
        ]
    )
    result = prepare(target(), snippet)
    assert "REF_LOOP_SCOPE" in codes(result.report) and result.prepared is None


def test_prepare_never_upgrades_pin_and_checks_target_cycle() -> None:
    """Existing pins are stable and target ID participates in child cycle proof."""
    ctx = pinned_subworkflow_context()
    snippet = document(
        [
            {
                "key": "call",
                "type": "subworkflow",
                "config": {"workflow_id": "child", "version": 2, "inputs_mapping": {}},
            }
        ]
    )
    result = prepare(target(), snippet, ctx=ctx)
    assert result.ready_to_apply and result.prepared.nodes[0].config["version"] == 2
    assert result.prepared.nodes[0].outputs[0].key == "value"
    missing = deepcopy(snippet)
    del missing["nodes"][0]["config"]["version"]
    rejected = prepare(target(), missing, ctx=ctx)
    assert "SUBWORKFLOW_CONFIG_INVALID" in codes(rejected.report) and rejected.prepared is None
    cyclic_target = target()
    cyclic_target["workflow_id"] = "child"
    cyclic = prepare(cyclic_target, snippet, ctx=ctx)
    assert "NEST_CYCLE" in codes(cyclic.report) and cyclic.prepared is None


def test_hash_raw_presence_order_and_readonly_inputs() -> None:
    """Canonical hashes preserve original input semantics and copies isolate callers."""
    draft = target()
    snippet = document(
        [
            {
                "key": "copy",
                "type": "future_plugin",
                "config": {"code": "${nodes.copy.outputs.x}", "static": "$${input.x}"},
                "outputs": [{"key": "absent"}, {"key": "null", "default": None}],
            }
        ]
    )
    snippet["layout"] = {"copy": {"x": 10, "y": 20, "extra": {"a": []}}}
    ctx = ValidationContext()
    originals = deepcopy((draft, snippet, ctx.model_dump()))
    result = prepare(draft, snippet, ctx=ctx)
    assert result.ready_to_apply
    assert result.target_hash == "8238da44894135ce990c8e1c7f5d585dca467f2bad09bb51856bed480ea096fd"
    assert result.target_hash == prepare(dict(reversed(list(draft.items()))), snippet).target_hash
    wire = _snippet_wire(result.prepared)
    assert "default" not in wire["nodes"][0]["outputs"][0]
    assert wire["nodes"][0]["outputs"][1]["default"] is None
    changed = deepcopy(snippet)
    changed["nodes"][0]["outputs"][0]["default"] = None
    assert prepare(draft, changed).snippet_hash != result.snippet_hash
    changed = deepcopy(snippet)
    changed["nodes"][0]["outputs"].reverse()
    assert prepare(draft, changed).snippet_hash != result.snippet_hash
    assert result.prepared.nodes[0].config == snippet["nodes"][0]["config"]
    result.prepared.layout["copy"]["extra"]["a"].append("mutation")
    assert (draft, snippet, ctx.model_dump()) == originals


@pytest.mark.parametrize(
    "limits",
    [SnippetLimits(nodes=1), SnippetLimits(graph_nodes=1), SnippetLimits(graph_edges=1), SnippetLimits(json_depth=2)],
)
def test_candidate_and_snippet_capacity_is_checked(limits: SnippetLimits) -> None:
    """Preparation rejects over-capacity inputs before returning any partial patch."""
    snippet = document(
        [{"key": "a", "type": "future_plugin"}, {"key": "b", "type": "future_plugin"}],
        [{"source": "a", "target": "b"}, {"source": "b", "target": "a"}],
    )
    result = prepare(target(), snippet, limits=limits)
    assert "SNIPPET_LIMIT_EXCEEDED" in codes(result.report) and result.prepared is None


def test_target_unrelated_bad_python_node_is_draft() -> None:
    """An unrelated malformed Python body remains a target draft diagnostic."""
    draft = target()
    draft["nodes"] = [{"key": "bad", "type": "python", "config": {"code": "pass"}}]
    result = prepare(draft, document())
    assert result.ready_to_apply and "PYTHON_MAIN_MISSING" in codes(result.draft_report)


def test_template_reads_at_same_site_validate_each_binding() -> None:
    """A missing second placeholder cannot conceal an invalid filled first one."""
    snippet = external(["input", "one"])
    snippet["nodes"][0]["inputs"]["value"] = "${input.one}/${input.two}"
    snippet["dependencies"].append({"path": ["input", "two"], "type": None, "fields": None, "uses": []})
    result = prepare(target(), snippet, [(["input", "one"], ["input", "absent"])])
    assert "REF_NOT_FOUND" in codes(result.report)
    assert result.remaining_dependencies == [["input", "two"]]
    assert result.prepared is None


def test_binding_cannot_target_new_patch_node() -> None:
    """External reads bind to the target workflow, not copied declarations."""
    snippet = external(["input", "old"])
    snippet["nodes"][0]["outputs"] = [{"key": "value"}]
    result = prepare(target(), snippet, [(["input", "old"], ["nodes", "copy", "outputs", "value"])])
    assert "SNIPPET_BINDING_INVALID" in codes(result.report)
    assert result.prepared is None


@pytest.mark.parametrize("name", ["workflow_id", "entry_point"])
def test_missing_required_target_component_returns_report(name: str) -> None:
    """Missing required DSL fields cannot escape as an unexpected exception."""
    draft = target()
    del draft[name]
    result = prepare(draft, document())
    assert "DSL_SHAPE_INVALID" in codes(result.report) and result.prepared is None


def test_unused_deep_target_declaration_is_draft_with_bounded_catalog() -> None:
    """An unrelated invalid declaration cannot crash variable metadata projection."""
    draft = target()
    draft["inputs"] = [
        {
            "key": "a",
            "type": "object",
            "fields": [
                {"key": "b", "type": "object", "fields": [{"key": "c", "type": "object", "fields": [{"key": "d"}]}]}
            ],
        }
    ]
    result = prepare(draft, document())
    assert result.ready_to_apply and "FIELDS_DEPTH_INVALID" in codes(result.draft_report)
    assert ["input", "a", "b", "c", "d"] not in [variable.path for variable in result.variables]


def test_condition_branch_cannot_manufacture_internal_guarantee() -> None:
    """Real component sources cannot bypass optional-producer guarantees."""
    snippet = document(
        [
            {"key": "split", "type": "future_plugin"},
            {"key": "producer", "type": "future_plugin", "outputs": [{"key": "value"}]},
            {
                "key": "join",
                "type": "future_plugin",
                "inputs": {"v": {"ref": ["nodes", "producer", "outputs", "value"]}},
            },
        ],
        [
            {"source": "split", "target": "producer", "condition": {"op": "eq", "left": True, "right": True}},
            {"source": "split", "target": "join", "condition": {"op": "eq", "left": False, "right": True}},
            {"source": "producer", "target": "join"},
        ],
    )
    result = prepare(target(), snippet)
    assert "REF_NOT_GUARANTEED" in codes(result.report) and result.prepared is None


def test_unconnected_internal_components_cannot_read_each_other() -> None:
    """The component proof never turns disconnected producers into ancestors."""
    snippet = document(
        [
            {"key": "a", "type": "future_plugin", "outputs": [{"key": "value"}]},
            {"key": "b", "type": "future_plugin", "inputs": {"v": {"ref": ["nodes", "a", "outputs", "value"]}}},
        ]
    )
    result = prepare(target(), snippet)
    assert "REF_SIBLING_INVISIBLE" in codes(result.report) and result.prepared is None


def test_missing_binding_does_not_inspect_same_named_child_provider() -> None:
    """An unbound source path cannot request a same-named target child snapshot."""
    draft = target()
    draft["nodes"] = [
        {
            "key": "old",
            "type": "subworkflow",
            "config": {"workflow_id": "unavailable", "version": 1, "inputs_mapping": {}},
        }
    ]
    result = prepare(draft, external(["nodes", "old", "outputs", "value"]))
    assert codes(result.report) == {"SNIPPET_BINDING_MISSING"}
    assert "SUBWORKFLOW_NOT_FOUND" in codes(result.draft_report)
    assert result.prepared is None


def test_target_variable_list_does_not_offer_new_patch_nodes() -> None:
    """The external binding picker cannot offer a copied node as a target."""
    snippet = document([{"key": "copy", "type": "future_plugin", "outputs": [{"key": "value"}]}])
    result = prepare(target(), snippet)
    assert result.ready_to_apply
    assert not any(variable.path[0] == "nodes" for variable in result.variables)


def test_used_deep_target_declaration_is_blocker() -> None:
    """Binding to a declaration makes its invalid depth a necessary proof failure."""
    draft = target()
    draft["inputs"] = [
        {
            "key": "a",
            "type": "object",
            "fields": [
                {"key": "b", "type": "object", "fields": [{"key": "c", "type": "object", "fields": [{"key": "d"}]}]}
            ],
        }
    ]
    result = prepare(draft, external(["input", "original"]), [(["input", "original"], ["input", "a"])])
    assert "FIELDS_DEPTH_INVALID" in codes(result.report) and result.prepared is None


def test_loop_rewrite_preserves_static_config_and_condition_labels() -> None:
    """The complete loop copy remaps structural body and only declared value sites."""
    draft = target()
    draft["nodes"] = [{"key": "loop", "type": "future_plugin"}, {"key": "body", "type": "future_plugin"}]
    draft["inputs"] = [{"key": "items", "type": "list"}]
    snippet = document(
        [
            {
                "key": "loop",
                "type": "loop",
                "config": {
                    "body": ["body"],
                    "items": {"ref": ["input", "items"]},
                    "exit_when": {
                        "op": "eq",
                        "left": {"ref": ["nodes", "body", "outputs", "value"]},
                        "right": "${config.limit}",
                    },
                },
            },
            {
                "key": "body",
                "type": "future_plugin",
                "inputs": {"cursor": {"ref": ["sys", "iteration_index"]}},
                "outputs": [{"key": "value", "type": "int"}],
                "config": {"static": "${nodes.body.outputs.value}"},
            },
        ]
    )
    snippet["layout"] = {"loop": {"x": 1, "y": 2}, "body": {"x": 5, "y": 8}}
    snippet["dependencies"] = [
        {"path": ["input", "items"], "type": "list", "fields": None, "uses": []},
        {"path": ["config", "limit"], "type": None, "fields": None, "uses": []},
    ]
    result = prepare(
        draft, snippet, [(["input", "items"], ["input", "items"]), (["config", "limit"], ["sys", "trace_id"])]
    )
    assert result.ready_to_apply, result.report
    assert result.prepared.nodes[0].config["body"] == ["body_copy"]
    assert result.prepared.nodes[0].config["exit_when"]["left"] == {"ref": ["nodes", "body_copy", "outputs", "value"]}
    assert result.prepared.nodes[0].config["exit_when"]["right"] == "${sys.trace_id}"
    assert result.prepared.nodes[1].config == {"static": "${nodes.body.outputs.value}"}
    assert result.prepared.layout == {"loop_copy": {"x": 1, "y": 2}, "body_copy": {"x": 5, "y": 8}}
    assert any(
        variable.path == ["sys", "iteration_index"] and variable.loop_key == "loop_copy"
        for variable in result.variables
    )


def test_formal_entry_inside_arm_keeps_old_split_inactive() -> None:
    """The default topology path never activates a detached old parallel split."""
    draft = target()
    draft["entry_point"] = "left"
    draft["nodes"] = [
        {"key": "split", "type": "future_plugin"},
        {"key": "left", "type": "future_plugin"},
        {"key": "right", "type": "future_plugin", "outputs": [{"key": "value"}]},
        {"key": "join", "type": "future_plugin", "inputs": {"value": {"ref": ["nodes", "right", "outputs", "value"]}}},
    ]
    draft["edges"] = [
        {"source": "split", "target": "left"},
        {"source": "split", "target": "right"},
        {"source": "left", "target": "join"},
        {"source": "right", "target": "join"},
    ]
    result = prepare(draft, document())
    assert result.ready_to_apply and "REF_NOT_GUARANTEED" in codes(result.draft_report)


def test_used_chat_memory_rule_is_blocker() -> None:
    """Reading history requires its formal chat memory rule to be valid."""
    draft = target()
    draft["kind"] = "chat"
    draft["features"] = {"memory": {"enabled": True, "strategy": "window", "window": 0}}
    result = prepare(draft, external(["input", "old"]), [(["input", "old"], ["sys", "history"])])
    assert "MEMORY_WINDOW_INVALID" in codes(result.report) and result.prepared is None


def test_all_same_named_namespaces_bind_independently() -> None:
    """Internal rename never supplies a redirect for same-named globals."""
    draft = target()
    draft["nodes"] = [{"key": "fetch", "type": "future_plugin"}]
    draft["inputs"] = [{"key": "fetch"}]
    draft["config"] = {"fetch": "private"}
    draft["state"] = {"fetch": {"type": "str", "default": "private"}}
    draft["secrets"] = {"fetch": {"env": "PRIVATE"}}
    snippet = document(
        [
            {
                "key": "fetch",
                "type": "future_plugin",
                "inputs": {root: {"ref": [root, "fetch"]} for root in ["input", "config", "state", "secrets"]},
            }
        ]
    )
    snippet["dependencies"] = [
        {"path": [root, "fetch"], "type": None, "fields": None, "uses": []}
        for root in ["input", "config", "state", "secrets"]
    ]
    result = prepare(
        draft, snippet, [([root, "fetch"], [root, "fetch"]) for root in ["input", "config", "state", "secrets"]]
    )
    assert result.ready_to_apply and result.key_mapping == {"fetch": "fetch_copy"}
    assert result.prepared.nodes[0].inputs == snippet["nodes"][0]["inputs"]


def test_empty_target_valid_chain_keeps_real_entry_draft() -> None:
    """Actual copied edges prove internals while the real empty entry stays editable."""
    snippet = document(
        [
            {"key": "a", "type": "future_plugin", "outputs": [{"key": "value"}]},
            {"key": "b", "type": "future_plugin", "inputs": {"v": {"ref": ["nodes", "a", "outputs", "value"]}}},
        ],
        [{"source": "a", "target": "b"}],
    )
    result = prepare(target(), snippet)
    assert result.ready_to_apply and result.report.ok
    assert {"ENTRY_MISSING", "REF_NOT_GUARANTEED"} <= codes(result.draft_report)
    assert [node.key for node in result.prepared.nodes] == ["a", "b"]
    assert result.prepared.edges[0].source == "a" and result.prepared.edges[0].target == "b"


def test_parallel_component_join_uses_formal_barrier_guarantees() -> None:
    """Real component fan-out guarantees both independently completed arms at join."""
    snippet = document(
        [
            {"key": "split", "type": "future_plugin"},
            {"key": "a", "type": "future_plugin", "outputs": [{"key": "value"}]},
            {"key": "b", "type": "future_plugin", "outputs": [{"key": "value"}]},
            {
                "key": "join",
                "type": "future_plugin",
                "inputs": {
                    "a": {"ref": ["nodes", "a", "outputs", "value"]},
                    "b": {"ref": ["nodes", "b", "outputs", "value"]},
                },
            },
        ],
        [
            {"source": "split", "target": "a"},
            {"source": "split", "target": "b"},
            {"source": "a", "target": "join"},
            {"source": "b", "target": "join"},
        ],
    )
    result = prepare(target(), snippet)
    assert result.ready_to_apply, result.report


def test_ambiguous_component_cycle_cannot_borrow_natural_source_proof() -> None:
    """Component mode preserves formal unique-cycle-entry refusal."""
    snippet = document(
        [{"key": key, "type": "future_plugin"} for key in ["a", "b"]],
        [{"source": "a", "target": "b"}, {"source": "b", "target": "a"}],
    )
    result = prepare(target(), snippet)
    assert "CYCLE_ENTRY_AMBIGUOUS" in codes(result.report) and result.prepared is None


@pytest.mark.parametrize("field,value", [("format", "other"), ("snippet_version", True), ("schema_version", "1")])
def test_unknown_format_version_is_rejected(field: str, value: Any) -> None:
    """Strict format gates cannot be bypassed by a previously exported envelope."""
    snippet = document()
    snippet[field] = value
    result = prepare(target(), snippet)
    assert "SNIPPET_FORMAT_UNSUPPORTED" in codes(result.report) and result.prepared is None


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), "\ud800"])
def test_non_json_values_return_safe_report(bad: Any) -> None:
    """Nonfinite or invalid Unicode config values cannot escape during hashing."""
    snippet = document()
    snippet["nodes"][0]["config"] = {"bad": bad}
    result = prepare(target(), snippet)
    assert "DSL_SHAPE_INVALID" in codes(result.report) and result.prepared is None


def test_invalid_internal_reference_is_report_not_exception() -> None:
    """Malformed actual reference syntax remains a blocker even without bindings."""
    snippet = document([{"key": "copy", "type": "future_plugin", "inputs": {"bad": {"ref": []}}}])
    result = prepare(target(), snippet)
    assert "REF_INVALID" in codes(result.report) and result.prepared is None


def test_required_child_closure_capacity_and_pin_context_isolation() -> None:
    """Pinned child facts are counted, preserved and never selected by latest version."""
    ctx = pinned_subworkflow_context()
    before = deepcopy(ctx.model_dump())
    snippet = document(
        [
            {
                "key": "call",
                "type": "subworkflow",
                "config": {"workflow_id": "child", "version": 2, "inputs_mapping": {}},
            }
        ]
    )
    result = prepare(target(), snippet, ctx=ctx, limits=SnippetLimits(graph_nodes=1))
    assert "SNIPPET_LIMIT_EXCEEDED" in codes(result.report) and result.prepared is None
    assert ctx.model_dump() == before
    result = prepare(target(), snippet, ctx=ctx)
    assert result.ready_to_apply
    result.prepared.nodes[0].outputs[0].key = "mutation"
    assert ctx.model_dump() == before


def test_bound_subworkflow_input_mapping_uses_actual_child_type() -> None:
    """Mapping read types come from pinned child inputs, not source hints."""
    ctx = pinned_subworkflow_context()
    ctx.workflow_versions["child"][2].inputs = [ctx.workflow_versions["child"][2].outputs[0].model_copy()]
    draft = target()
    draft["inputs"] = [{"key": "number", "type": "int"}]
    snippet = document(
        [
            {
                "key": "call",
                "type": "subworkflow",
                "config": {
                    "workflow_id": "child",
                    "version": 2,
                    "inputs_mapping": {"value": {"ref": ["input", "old"]}},
                },
            }
        ]
    )
    snippet["dependencies"] = [{"path": ["input", "old"], "type": "str", "fields": None, "uses": []}]
    result = prepare(draft, snippet, [(["input", "old"], ["input", "number"])], ctx=ctx)
    assert "REF_TYPE_INCOMPATIBLE" in codes(result.report) and result.prepared is None


def test_unrelated_very_deep_declaration_does_not_escape_projection() -> None:
    """Even invalid unused declaration chains only produce bounded draft metadata."""
    draft = target()
    field: dict[str, Any] = {"key": "leaf"}
    for key in ["d", "c", "b", "a"]:
        field = {"key": key, "type": "object", "fields": [field]}
    draft["inputs"] = [field]
    result = prepare(draft, document())
    assert result.ready_to_apply and "FIELDS_DEPTH_INVALID" in codes(result.draft_report)
    a = next(variable for variable in result.variables if variable.path == ["input", "a"])
    assert a.fields[0].fields[0].fields is None


@pytest.mark.parametrize(
    "original,expected",
    [
        (["unknown", "key"], "REF_NOT_FOUND"),
        (["input"], "REF_NOT_FOUND"),
        (["config"], "REF_NOT_FOUND"),
        (["secrets"], "REF_NOT_FOUND"),
        (["nodes", "old"], "REF_NOT_FOUND"),
        (["nodes", "old", "inputs", "key"], "REF_NOT_FOUND"),
        (["state", "old", "child"], "REF_DEPTH_EXCEEDED"),
        (["sys", "history", "child"], "REF_DEPTH_EXCEEDED"),
        (["sys", "imaginary"], "REF_NOT_FOUND"),
    ],
)
def test_binding_cannot_launder_universally_invalid_original_path(original: list[str], expected: str) -> None:
    """Redirecting an impossible original path cannot convert it to a legal read."""
    result = prepare(target(), external(original), [(original, ["sys", "trace_id"])])
    assert expected in codes(result.report) and result.prepared is None


def test_original_shape_does_not_infer_source_kind_or_declarations() -> None:
    """Nested task inputs, flat host namespaces and free meta preserve formal tolerance."""
    originals = [
        ["input", "query", "field"],
        ["config", "host", "field"],
        ["secrets", "host", "field"],
        ["nodes", "old", "meta", "free", "field"],
    ]
    for original in originals:
        result = prepare(target(), external(original), [(original, ["sys", "trace_id"])])
        assert result.ready_to_apply, result.report


@pytest.mark.parametrize("template", ["${input.one}/${input.two}", "${input.two}/${input.one}"])
@pytest.mark.parametrize("target_declared", [False, True])
def test_filled_binding_equal_to_missing_original_keeps_its_own_proof(template: str, target_declared: bool) -> None:
    """Missing original input.two cannot erase filled input.one -> input.two."""
    draft = target()
    if target_declared:
        draft["inputs"] = [{"key": "two", "type": "str"}]
    snippet = external(["input", "one"])
    snippet["nodes"][0]["inputs"]["value"] = template
    snippet["dependencies"].append({"path": ["input", "two"], "type": None, "fields": None, "uses": []})
    before = deepcopy((draft, snippet))
    result = prepare(draft, snippet, [(["input", "one"], ["input", "two"])])
    assert result.remaining_dependencies == [["input", "two"]]
    assert "SNIPPET_BINDING_MISSING" in codes(result.report)
    assert ("REF_NOT_FOUND" in codes(result.report)) is (not target_declared)
    assert not result.ready_to_apply and result.prepared is None
    assert (draft, snippet) == before


@pytest.mark.parametrize("node_type", ["future_plugin", "python"])
@pytest.mark.parametrize("kind", ["chat", "task"])
def test_copied_answer_marker_uses_actual_target_kind_and_node_offset(node_type: str, kind: str) -> None:
    """Copied non-LLM/react markers block only where the formal chat rule applies."""
    draft = {**target(), "kind": kind, "nodes": [{"key": "copy", "type": "future_plugin"}]}
    copied: dict[str, Any] = {"key": "copy", "type": node_type, "is_answer": True}
    if node_type == "python":
        copied["config"] = {"code": "def main():\n    return {}"}
        copied["outputs"] = [{"key": "result", "required": False}]
    snippet = document([copied])
    snippet["source"]["kind"] = "task" if kind == "chat" else "chat"
    before = deepcopy((draft, snippet))
    result = prepare(draft, snippet)
    marker = ("nodes", "1", "is_answer")
    if kind == "chat":
        assert not result.ready_to_apply and result.prepared is None
        assert any(issue.code == "ANSWER_OUTLET_INVALID" and issue.path == marker for issue in result.report.issues)
        assert not any(issue.path == marker for issue in result.draft_report.issues)
    else:
        assert result.ready_to_apply and result.report.ok
        assert result.prepared.nodes[0].is_answer is True
    assert result.key_mapping == {"copy": "copy_copy"}
    assert (draft, snippet) == before


@pytest.mark.parametrize("existing_marker", [False, True])
def test_unmarked_copy_keeps_root_and_existing_answer_diagnostics_as_draft(existing_marker: bool) -> None:
    """Unmarked copied components remain importable despite old/global chat issues."""
    draft = {
        **target(),
        "kind": "chat",
        "nodes": [{"key": "old", "type": "future_plugin", "is_answer": existing_marker}],
    }
    if existing_marker:
        draft["outputs"] = [{"key": "answer", "type": "int"}]
    result = prepare(draft, document())
    assert result.ready_to_apply and result.report.ok
    if existing_marker:
        assert any(issue.path == ("nodes", "0", "is_answer") for issue in result.draft_report.issues)
        assert any(issue.path == ("outputs", "0") for issue in result.draft_report.issues)
    else:
        assert "ANSWER_OUTLET_MISSING" in codes(result.draft_report)


def scope_document(case: str) -> dict[str, Any]:
    """Actual copied value positions, deliberately misleading incoming uses metadata."""
    if case == "ordinary":
        return external(["input", "old"])
    loop = {"key": "loop", "type": "loop", "config": {"body": ["body"], "items": [1]}}
    body = {"key": "body", "type": "future_plugin", "inputs": {"value": {"ref": ["input", "old"]}}}
    nodes: list[dict[str, Any]] = [loop, body]
    edges: list[dict[str, Any]] = []
    paths = [["input", "old"]]
    if case == "edge":
        body["inputs"] = {}
        nodes.append({"key": "last", "type": "future_plugin"})
        loop["config"]["body"].append("last")
        edges.append({"source": "body", "target": "last", "condition": {"op": "truthy", "left": {"ref": paths[0]}}})
    elif case in {"boundary", "prebody", "prebody_false", "items"}:
        body["inputs"] = {}
        if case == "items":
            loop["config"]["items"] = {"ref": paths[0]}
        else:
            loop["config"]["exit_when"] = {"op": "truthy", "left": {"ref": paths[0]}}
            if case in {"prebody", "prebody_false"}:
                loop["config"]["check_before_first"] = True if case == "prebody" else "false"
    elif case == "whilebody":
        loop["config"] = {"body": ["body"], "while": {"op": "truthy", "left": True}, "max_iterations": 2}
    elif case == "mixed":
        nodes.append({"key": "outside", "type": "future_plugin", "inputs": {"value": {"ref": paths[0]}}})
    elif case == "separate":
        paths.append(["input", "outer"])
        nodes.append({"key": "outside", "type": "future_plugin", "inputs": {"value": {"ref": paths[1]}}})
    elif case == "multiple":
        body["inputs"]["again"] = "${input.old}:${input.old}"
    elif case == "two_loops":
        nodes.extend([
            {"key": "second", "type": "loop", "config": {"body": ["second_body"], "items": [2]}},
            {"key": "second_body", "type": "future_plugin", "inputs": {"value": {"ref": paths[0]}}},
        ])
    snippet = document(nodes, edges)
    snippet["dependencies"] = [{"path": path, "type": None, "fields": None, "uses": [["nodes", "999", "inputs", "forged"]]} for path in paths]
    return snippet


def test_binding_candidates_exclude_foreign_body_but_keep_global_pending_paths() -> None:
    """I1 exact trigger: a displayed target body output cannot become a pasted outside read."""
    draft = loop_definition()
    result = prepare(draft, scope_document("ordinary"))
    assert result.remaining_dependencies == [["input", "old"]]
    assert not any(variable.scope == "loop_body" for variable in result.variables)
    assert any(variable.path == ["nodes", "before", "outputs", "value"] for variable in result.variables)
    rejected = prepare(draft, scope_document("ordinary"), [(["input", "old"], ["nodes", "body_a", "outputs", "value"])])
    assert "REF_LOOP_SCOPE" in codes(rejected.report) and rejected.prepared is None
    accepted = prepare(draft, scope_document("ordinary"), [(["input", "old"], ["nodes", "before", "outputs", "value"])])
    assert accepted.ready_to_apply and "REF_SIBLING_INVISIBLE" in codes(accepted.draft_report)


@pytest.mark.parametrize("case", ["body", "edge", "boundary", "prebody", "prebody_false", "items", "whilebody", "mixed", "separate", "multiple", "two_loops"])
def test_cursor_candidates_follow_rebuilt_all_use_phase_and_copied_owners(case: str) -> None:
    """Current overlays remain available exactly where every use can read them."""
    draft = loop_definition()
    snippet = scope_document(case)
    result = prepare(draft, snippet)
    assert codes(result.report) == {"SNIPPET_BINDING_MISSING"}
    assert all("999" not in location for requirement in result.requirements for location in requirement.uses)
    assert not any(variable.path[:2] in [["nodes", "body_a"], ["nodes", "body_b"]] for variable in result.variables)
    cursors = {(tuple(variable.path), variable.loop_key) for variable in result.variables if variable.path[:1] == ["sys"] and variable.scope == "loop_body"}
    eligible = case not in {"prebody", "items", "mixed"}
    owners = {"loop_copy", "second"} if case == "two_loops" else {"loop_copy"}
    names = {"iteration_index"} if case == "whilebody" else {"iteration_index", "iteration_item"}
    expected = {(("sys", name), owner) for name in names for owner in owners} if eligible else set()
    assert cursors == expected
    if eligible and case != "separate":
        accepted = prepare(draft, snippet, [(["input", "old"], ["sys", "iteration_index"])])
        assert accepted.ready_to_apply, accepted.report
    else:
        pairs = [(["input", "old"], ["sys", "iteration_index"])]
        if case == "separate":
            pairs.append((["input", "outer"], ["sys", "iteration_index"]))
        rejected = prepare(draft, snippet, pairs)
        assert not rejected.ready_to_apply and rejected.prepared is None
        assert codes(rejected.report) & {"REF_LOOP_SCOPE", "CHECK_BEFORE_FIRST_SCOPE"}

"""One current output contract across HTTP, compilation, snapshots and local tools."""

import hashlib
import inspect
from collections.abc import Generator
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.models.provider import Provider, ModelConfig
from app.services.llm import llm_store
from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowNodeAsset, WorkflowVersionAsset
from app.services.workflow.node_debug import _execute_node_debug
from app.workflow import api, graph_builder, store, validation
from app.workflow.catalog import build_catalog
from app.workflow.dsl import Edge, FieldDef, FieldType, Node, WorkflowDefinition
from app.workflow.models import ConfigError, WorkflowValidationError
from app.workflow.node_configs import LLMConfig
from app.workflow.nodes.llm_node import build_chat_client
from app.workflow.node_types import check_node_static
from app.workflow.ports import NodeDeps
from app.workflow.registry import WorkflowRegistry
from app.workflow.snippet import _export_snippet
from app.workflow.snippet_models import SnippetLimits, _snippet_wire
from app.workflow.validation import ValidationContext, validate_definition
from tests.unit.workflow import test_api as http_fixtures
from tests.unit.workflow.test_single_node_execution import prepare
from tests.unit.workflow.test_registry_recorder import Recorder
from tests.unit.workflow.test_snippet_prepare import prepare as prepare_snippet

pytestmark = [pytest.mark.unit, pytest.mark.usefixtures("isolated_user_workflow_dir")]


@pytest.fixture()
def database_engine() -> Generator[Engine, None, None]:
    """Use the existing owned in-memory database setup."""
    yield from http_fixtures.db_engine.__wrapped__()


@pytest.fixture()
def client(tmp_path: Path, database_engine: Engine) -> Generator[TestClient, None, None]:
    """Exercise the real authenticated router and transaction adapter."""
    yield from http_fixtures.save_client.__wrapped__(tmp_path, database_engine)


def definition(*, unrelated_bad: bool = False) -> WorkflowDefinition:
    """Build an inferred formal result from a declared object field."""
    value = FieldDef(key="data", type="object", fields=[FieldDef(key="title"), FieldDef(key="count", type="int")])
    nodes = [
        Node(
            key="work",
            type="python",
            config={"code": "def main(): return {'data': {'title': 'quoted \\\"summary\\\"', 'count': 0}}"},
            outputs=[value],
        ),
        Node(
            key="out",
            type="output",
            inputs={"summary": {"ref": ["nodes", "work", "outputs", "data", "title"]}, "count": 0},
        ),
    ]
    if unrelated_bad:
        nodes.append(Node(key="bad", type="llm", config={"temperature": 99}))
    return WorkflowDefinition(
        workflow_id="formal_admission",
        entry_point="work",
        nodes=nodes,
        edges=[Edge(source="work", target="out"), Edge(source="out", target="END")],
    )


def test_checker_and_context_have_one_current_signature() -> None:
    """Snapshot identity remains a product feature; static rules do not take a legacy mode."""
    assert set(inspect.signature(check_node_static).parameters) == {"node"}
    assert "node_admission" not in ValidationContext.model_fields


def test_direct_validation_infers_flow_schema_before_structure_without_mutation() -> None:
    """A task with formal bindings needs no manually duplicated result declaration."""
    raw = definition()
    before = raw.model_dump_json()
    assert validate_definition(raw, ValidationContext()).ok
    assert raw.model_dump_json() == before


def test_preview_and_put_return_identical_normalized_contract_and_zero_preview_writes(
    client: TestClient, database_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Preview is read-only; committed mirrors and hashed snapshots contain the same schema."""
    raw = definition().model_dump(mode="json")
    with monkeypatch.context() as guard:
        guard.setattr(Session, "commit", lambda *_: pytest.fail("preview wrote the database"))
        response = client.post("/workflows/validate", json={"definition": raw})
    assert response.status_code == 200, response.text
    preview = response.json()["data"]["definition"]
    assert [f["key"] for f in preview["outputs"]] == ["summary", "count"]
    assert [(field["key"], field["type"]) for field in preview["nodes"][1]["outputs"]] == [
        (field["key"], field["type"]) for field in preview["outputs"]
    ]
    assert "default" not in preview["nodes"][1]["outputs"][1]
    assert preview["outputs"][1]["default"] is None
    with Session(database_engine) as session:
        assert session.exec(select(WorkflowVersionAsset)).all() == []
        assert session.exec(select(WorkflowDefinitionAsset)).all() == []
    saved = client.put("/workflows/formal_admission", json=raw)
    assert saved.status_code == 200, saved.text
    body = saved.json()["data"]
    assert body["outputs"] == preview["outputs"] and body["nodes"] == preview["nodes"]
    with Session(database_engine) as session:
        current = session.exec(select(WorkflowDefinitionAsset)).one()
        version = session.exec(select(WorkflowVersionAsset)).one()
        assert current.body == version.body
        assert version.body_hash == hashlib.sha256(version.body.encode()).hexdigest()
        payload = yaml.safe_load(version.body)
        assert payload["nodes"] == body["nodes"] and payload["outputs"] == body["outputs"]
        nodes = session.exec(select(WorkflowNodeAsset).where(WorkflowNodeAsset.name == "out")).all()
        assert nodes[0].outputs == body["nodes"][1]["outputs"]
        registry = WorkflowRegistry()
        registry.register_uncompiled(store.load_definition(session, raw["workflow_id"]))
        selected = {(raw["workflow_id"], 1): store._load_version_definition(session, raw["workflow_id"], 1)}
        for _ in range(2):
            with registry._selected_versions(selected, root=(raw["workflow_id"], 1)):
                result = registry.execute_workflow(raw["workflow_id"], {})
                assert result.status == "success", result.error_message
                assert result.output == {"summary": 'quoted "summary"', "count": 0}
        assert session.exec(select(WorkflowVersionAsset)).one().body == version.body


def test_save_reload_and_snapshot_preserve_input_default_presence(client: TestClient, database_engine: Engine) -> None:
    """An optional unset input must not become an explicit null when preview is saved and reloaded."""
    raw = definition().model_dump(mode="json")
    raw["inputs"] = [
        {"key": "unset", "required": False},
        {"key": "explicit", "type": "json", "required": False, "default": None},
        {"key": "count", "type": "int", "required": False, "default": 0},
        {"key": "flag", "type": "bool", "required": False, "default": False},
    ]
    preview = client.post("/workflows/validate", json={"definition": raw})
    assert preview.status_code == 200
    response = client.put("/workflows/formal_admission", json=raw)
    assert response.status_code == 200, response.text
    saved = response.json()["data"]
    assert "default" not in saved["inputs"][0]
    assert saved["inputs"][1]["default"] is None
    assert saved["inputs"][2]["default"] == 0 and saved["inputs"][3]["default"] is False
    assert saved["inputs"] == preview.json()["data"]["definition"]["inputs"]
    loaded = client.get("/workflows/formal_admission")
    assert loaded.status_code == 200
    assert loaded.json()["data"]["inputs"] == saved["inputs"]
    with Session(database_engine) as session:
        current = session.exec(select(WorkflowDefinitionAsset)).one()
        snapshot = session.exec(select(WorkflowVersionAsset)).one()
        assert current.inputs == yaml.safe_load(current.body)["inputs"] == saved["inputs"]
        assert snapshot.body == current.body


def test_build_cannot_bypass_reserved_generation_parameter_admission(monkeypatch: pytest.MonkeyPatch) -> None:
    """Illegal model assembly is rejected before constructing clients or nodes."""
    raw = definition()
    raw.nodes[0] = Node(
        key="work",
        type="llm",
        inputs={"user_prompt": "hello"},
        config={"extra_params": {"api_key": "sk-do-not-forward"}},
    )
    raw.nodes[1].inputs = {"summary": {"ref": ["nodes", "work", "outputs", "response"]}, "count": 0}
    monkeypatch.setattr(graph_builder, "create_node", lambda *_a, **_k: pytest.fail("bad config reached the factory"))
    with pytest.raises(WorkflowValidationError, match="NODE_PARAMETER_UNSUPPORTED"):
        graph_builder.GraphBuilder().build_graph(raw)


def test_output_debug_uses_real_runnable_and_only_target_audit_despite_unrelated_errors() -> None:
    """Output binds its supplied source value without executing source or unrelated nodes."""
    raw = definition(unrelated_bad=True)
    execution = prepare(
        raw, key="out", bindings=[{"path": ["nodes", "work", "outputs", "data", "title"], "value": 'debug "value"'}]
    )
    result = _execute_node_debug(execution, deps=NodeDeps(), max_nesting_depth=3)
    assert result.status == "success", result.error
    assert result.outputs == {"summary": 'debug "value"', "count": 0}
    assert [(n.node_key, n.node_type) for n in result.nodes] == [("out", "output")]


@pytest.mark.parametrize("selection", [("out",), ("work", "out")])
def test_output_snippet_normalizes_its_selected_contract_without_unrelated_scope(selection: tuple[str, ...]) -> None:
    """Selected formal bindings keep internal refs or external requirements as appropriate."""
    raw = definition(unrelated_bad=True).model_dump(mode="json")
    raw["outputs"] = [{"key": "unrelated_unfinished"}]
    result = _export_snippet(raw, node_keys=selection, ctx=ValidationContext(), limits=SnippetLimits())
    assert result.report.ok and result.snippet is not None, result.report
    out = next(node for node in result.snippet.nodes if node.type == "output")
    assert [field.key for field in out.outputs] == ["summary", "count"]
    assert len(result.snippet.dependencies) == (1 if selection == ("out",) else 0)


@pytest.mark.parametrize(
    "extra",
    [
        {"api_key": "sk-forbidden"},
        {"base_url": "https://wrong.invalid"},
        {"model": "wrong"},
        {"max_retries": 9},
        {"profile": {"structured_output": True}},
        {"max_tokens": 0, "max_completion_tokens": 0},
        {"top_p": 2},
    ],
)
def test_resource_parameters_are_rejected_instead_of_silently_filtered(extra: dict) -> None:
    """A workflow must not run using a resource whose declared assembly options are invalid."""
    provider = Provider(name="offline", type="openai", auth_config={"api_key": "owned-offline"})
    model = ModelConfig(provider_id=1, name="local", model_id="offline", extra_params=extra)
    with pytest.raises(ValueError, match="parameter"):
        llm_store.build_chat_model(provider, model, workflow_overrides={})


def test_node_budget_override_wins_over_valid_resource_sdk_alias(monkeypatch: pytest.MonkeyPatch) -> None:
    """Aliases in different layers represent the same budget, governed by override priority."""
    received: dict = {}
    monkeypatch.setattr(llm_store, "ChatOpenAI", lambda **kwargs: received.update(kwargs) or received)
    provider = Provider(name="offline", type="openai", auth_config={"api_key": "owned-offline"})
    model = ModelConfig(provider_id=1, name="local", model_id="offline", extra_params={"max_completion_tokens": 512})
    llm_store.build_chat_model(provider, model, workflow_overrides={"max_tokens": 0})
    assert received["max_completion_tokens"] == 0
    assert "max_completion_tokens" not in received["model_kwargs"]


def test_chat_structured_llm_is_rejected_in_full_build_debug_and_snippet() -> None:
    """Current chat remains a textual Answer and cannot opt into task structured generation."""
    raw = WorkflowDefinition(
        workflow_id="chat_mode",
        kind="chat",
        entry_point="reply",
        nodes=[
            Node(
                key="reply",
                type="llm",
                is_answer=True,
                config={"output_mode": "structured", "business_schema": [{"key": "count", "type": "int"}]},
                inputs={"user_prompt": "reply"},
            )
        ],
    )
    report = validate_definition(raw, ValidationContext())
    assert any(
        i.code == "NODE_CONFIG_INVALID" and i.path == ("nodes", "0", "config", "output_mode") for i in report.issues
    )
    with pytest.raises(WorkflowValidationError, match="output_mode"):
        graph_builder.GraphBuilder().build_graph(raw)
    target, report = validation._analyze_debug_target(raw, node_key="reply", ctx=ValidationContext(), allow_pin=False)
    assert target is None and any(i.code == "NODE_CONFIG_INVALID" for i in report.issues)
    result = _export_snippet(
        raw.model_dump(mode="json"), node_keys=("reply",), ctx=ValidationContext(), limits=SnippetLimits()
    )
    assert result.snippet is None and any(i.code == "NODE_CONFIG_INVALID" for i in result.report.issues)


@pytest.mark.parametrize("placement", ["chat", "body", "cycle", "successor"])
def test_output_debug_and_snippet_apply_target_location_rules(placement: str) -> None:
    """Local output tools retain exit/kind/body/cycle restrictions without admitting the whole draft."""
    raw = WorkflowDefinition(
        workflow_id="local_placement",
        entry_point="out",
        nodes=[Node(key="out", type="output", inputs={"count": 0}, outputs=[FieldDef(key="count", type="int")])],
    )
    if placement == "chat":
        raw.kind = "chat"
    elif placement == "body":
        raw.nodes.append(Node(key="loop", type="loop", config={"items": [1], "body": ["out"]}))
        raw.entry_point = "loop"
    elif placement == "cycle":
        raw.edges = [
            Edge(source="out", target="out", condition={"op": "truthy", "left": False}),
            Edge(source="out", target="END", condition={"op": "truthy", "left": True}),
        ]
    else:
        raw.nodes.append(Node(key="later", type="llm", inputs={"user_prompt": "hi"}))
        raw.edges = [Edge(source="out", target="later")]
    target, report = validation._analyze_debug_target(raw, node_key="out", ctx=ValidationContext(), allow_pin=False)
    assert target is None and any(i.code == "GRAPH_TOPOLOGY_INVALID" for i in report.issues)
    result = _export_snippet(
        raw.model_dump(mode="json"), node_keys=("out",), ctx=ValidationContext(), limits=SnippetLimits()
    )
    assert result.snippet is None and any(i.code == "GRAPH_TOPOLOGY_INVALID" for i in result.report.issues)


def test_multi_provider_flow_reference_does_not_skip_timing_checks() -> None:
    """An upstream choice cannot read a result merely because both alternative exits declare it."""
    raw = WorkflowDefinition(
        workflow_id="future_result",
        entry_point="choose",
        nodes=[
            Node(
                key="choose",
                type="python",
                config={"code": "def main(): return {'ready': True}"},
                outputs=[FieldDef(key="ready", type="bool")],
            ),
            Node(key="a", type="output", inputs={"summary": "A"}),
            Node(key="b", type="output", inputs={"summary": "B"}),
        ],
        edges=[
            Edge(
                source="choose",
                target="a",
                condition={"op": "eq", "left": {"ref": ["output", "summary"]}, "right": "A"},
            ),
            Edge(source="choose", target="b", condition={"op": "truthy", "left": True}),
        ],
    )
    report = validate_definition(raw, ValidationContext())
    assert any(i.code == "REF_DOWNSTREAM" and i.path == ("edges", "0", "condition", "left") for i in report.issues)


def test_direct_model_helper_rejects_extra_parameter_conflicts_before_factory() -> None:
    """Direct node use shares the current assembly checks, including a custom injected factory."""
    config = LLMConfig(provider_ref="offline/model", extra_params={"top_p": 0.8})
    deps = NodeDeps(chat_model_factory=lambda *_: pytest.fail("illegal parameters reached custom factory"))
    with pytest.raises(ConfigError, match="parameter"):
        build_chat_client(config, key="model", deps=deps)


def test_raw_selected_child_is_normalized_before_parent_bindings_and_keeps_snapshot_facts() -> None:
    """Exact selected facts may need current inference, without rewriting their version body."""
    child = definition()
    child.workflow_id = "inferred_child"
    parent = WorkflowDefinition(
        workflow_id="inferred_parent",
        entry_point="call",
        nodes=[
            Node(
                key="call",
                type="subworkflow",
                config={"workflow_id": child.workflow_id, "version": 1, "inputs_mapping": {}},
            ),
            Node(
                key="out",
                type="output",
                inputs={
                    "summary": {"ref": ["nodes", "call", "outputs", "summary"]},
                    "count": {"ref": ["nodes", "call", "outputs", "count"]},
                },
            ),
        ],
        edges=[Edge(source="call", target="out")],
    )
    ctx = ValidationContext(
        known_workflows={
            child.workflow_id: validation.WorkflowMeta(workflow_id=child.workflow_id, kind="task", versions=[1])
        },
        workflow_versions={child.workflow_id: {1: child}},
    )
    before = child.model_dump_json(), parent.model_dump_json(), ctx.model_dump_json()
    assert validate_definition(parent, ctx).ok
    recorder = Recorder()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_uncompiled(child)
    registry.register_uncompiled(parent)
    for _ in range(2):
        result = registry.execute_workflow(parent.workflow_id, {})
        assert result.status == "success", result.error_message
        assert result.output == {"summary": 'quoted "summary"', "count": 0}
    assert (child.model_dump_json(), parent.model_dump_json(), ctx.model_dump_json()) == before
    assert registry.get_workflow_definition(child.workflow_id).model_dump_json() == before[0]
    assert all(
        yaml.safe_load(ctx.definition_snapshot)
        == _snippet_wire(child if ctx.workflow_id == child.workflow_id else parent)
        for ctx in recorder.started
    )


@pytest.mark.parametrize("selection", [("out",), ("work", "out")])
def test_output_snippet_roundtrip_preserves_uuid_refs_and_normalizes_manual_contract(
    selection: tuple[str, ...],
) -> None:
    """Imported output bindings use copied identities or explicit external variable bindings."""
    source_definition = definition()
    source_keys = {"work": "11111111-1111-4111-8111-111111111111", "out": "22222222-2222-4222-8222-222222222222"}
    for node in source_definition.nodes:
        node.key = source_keys[node.key]
    source_definition.entry_point = source_keys["work"]
    source_definition.nodes[1].inputs["summary"]["ref"][1] = source_keys["work"]
    for edge in source_definition.edges:
        edge.source = source_keys[edge.source]
        edge.target = source_keys.get(edge.target, edge.target)
    selected = tuple(source_keys[key] for key in selection)
    exported = _export_snippet(
        source_definition.model_dump(mode="json"), node_keys=selected, ctx=ValidationContext(), limits=SnippetLimits()
    )
    assert exported.report.ok and exported.snippet is not None
    document = exported.snippet.model_dump(mode="json")
    next(node for node in document["nodes"] if node["type"] == "output")["outputs"] = []
    draft = source_definition.model_dump(mode="json")
    pairs = (
        [
            (
                ["nodes", source_keys["work"], "outputs", "data", "title"],
                ["nodes", source_keys["work"], "outputs", "data", "title"],
            )
        ]
        if selection == ("out",)
        else []
    )
    imported = prepare_snippet(draft, document, pairs=pairs)
    assert imported.ready_to_apply and imported.prepared is not None, imported.report
    out = next(node for node in imported.prepared.nodes if node.type == "output")
    assert [field.key for field in out.outputs] == ["summary", "count"]
    source = source_keys["work"] if selection == ("out",) else imported.key_mapping[source_keys["work"]]
    assert out.inputs["summary"] == {"ref": ["nodes", source, "outputs", "data", "title"]}
    assert out.key == imported.key_mapping[source_keys["out"]]
    assert out.key != source_keys["out"]


def test_whole_declared_node_output_reference_infers_object_contract() -> None:
    """The standard whole-output ref is typed from declarations rather than treated as unknown."""
    raw = definition()
    raw.nodes[1].inputs = {"bundle": {"ref": ["nodes", "work", "outputs"]}}
    report = validate_definition(raw, ValidationContext())
    assert report.ok, report
    registry = WorkflowRegistry()
    registry.register_uncompiled(raw)
    result = registry.execute_workflow(raw.workflow_id, {})
    assert result.status == "success", result.error_message
    assert result.output == {"bundle": {"data": {"title": 'quoted "summary"', "count": 0}}}


@pytest.mark.parametrize("shape,code", [("json_fields", "JSON_FIELDS_FORBIDDEN"), ("depth", "FIELDS_DEPTH_INVALID")])
def test_build_cannot_bypass_current_output_field_shape_rules(shape: str, code: str) -> None:
    """Compiler admission rejects the same forbidden output schemas before node execution."""
    raw = definition()
    if shape == "json_fields":
        field = FieldDef.model_construct(key="data", type=FieldType.json, fields=[FieldDef(key="hidden")])
    else:
        field = FieldDef(
            key="data",
            type="object",
            fields=[
                FieldDef(
                    key="two",
                    type="object",
                    fields=[FieldDef(key="three", type="object", fields=[FieldDef(key="leaf")])],
                )
            ],
        )
    raw.nodes[0].outputs = [field]
    raw.nodes[1].inputs = {"bundle": {"ref": ["nodes", "work", "outputs", "data"]}}
    with pytest.raises(WorkflowValidationError, match=code):
        graph_builder.GraphBuilder().build_graph(raw)


def test_catalog_reads_same_inferred_output_contract_without_mutating_source() -> None:
    """Unsaved current formal nodes expose the same typed result ports as preview/build."""
    raw = definition()
    before = raw.model_dump_json()
    catalog = build_catalog(raw)
    assert [(entry.path, entry.type) for entry in catalog.nodes["out"].outputs] == [
        (["nodes", "out", "outputs", "summary"], "str"),
        (["nodes", "out", "outputs", "count"], "int"),
    ]
    assert raw.model_dump_json() == before


def test_selected_child_normalization_cannot_erase_an_explicit_binding_conflict() -> None:
    """A pin with one valid result and one explicit wrong type must not become valid by inference."""
    child = WorkflowDefinition(
        workflow_id="bad_child_contract",
        entry_point="out",
        nodes=[
            Node(
                key="out",
                type="output",
                inputs={"good": "ok", "bad": 1},
                outputs=[FieldDef(key="good"), FieldDef(key="bad")],
            )
        ],
    )
    parent = WorkflowDefinition(
        workflow_id="parent_contract",
        entry_point="call",
        nodes=[
            Node(
                key="call",
                type="subworkflow",
                config={"workflow_id": child.workflow_id, "version": 1, "inputs_mapping": {}},
            )
        ],
        outputs=[],
    )
    ctx = ValidationContext(
        known_workflows={
            child.workflow_id: validation.WorkflowMeta(workflow_id=child.workflow_id, kind="task", versions=[1])
        },
        workflow_versions={child.workflow_id: {1: child}},
    )
    issues = validation.check_nesting(parent, ctx)
    assert any(i.code == "OUTPUT_BINDING_TYPE_MISMATCH" and i.path == ("nodes", "0", "config") for i in issues), issues


def test_http_formal_binding_errors_keep_public_result_name(client: TestClient) -> None:
    """Formal result names are public ports; their values and unrelated input keys stay private."""
    raw = definition().model_dump(mode="json")
    raw["nodes"][1]["inputs"]["summary"] = {"ref": ["nodes", "work", "outputs", "data", "missing"]}
    for response in (
        client.post("/workflows/validate", json={"definition": raw}),
        client.put("/workflows/formal_admission", json=raw),
    ):
        assert response.status_code == 422
        issues = response.json()["data"]["metadata"]["issues"]
        assert any(issue["field"] == "nodes/1/inputs/summary" and issue["code"] == "REF_NOT_FOUND" for issue in issues)


@pytest.mark.parametrize("source", ["python", "subworkflow"])
def test_real_http_output_debug_prepares_required_facts_and_keeps_zero_writes(
    client: TestClient, database_engine: Engine, source: str
) -> None:
    """The actual HTTP host admits output and reads an exact child pin only for its source contract."""
    raw = definition()
    binding = ["nodes", "work", "outputs", "data", "title"]
    if source == "subworkflow":
        child = definition()
        child.workflow_id = "formal_child"
        assert client.put("/workflows/formal_child", json=child.model_dump(mode="json")).status_code == 200
        raw.nodes[0] = Node(
            key="work",
            type="subworkflow",
            config={"workflow_id": child.workflow_id, "version": 1, "inputs_mapping": {}},
        )
        binding = ["nodes", "work", "outputs", "summary"]
        raw.nodes[1].inputs["summary"] = {"ref": binding}
    assert client.put("/workflows/formal_admission", json=raw.model_dump(mode="json")).status_code == 200
    raw.nodes.append(Node(key="unrelated", type="not_registered"))
    client.app.dependency_overrides[api.get_node_debug_session_factory] = lambda: lambda: Session(database_engine)
    with Session(database_engine) as session:
        before = [(row.body, row.body_hash) for row in session.exec(select(WorkflowVersionAsset)).all()]
    url = "/workflows/formal_admission/nodes/out/debug"
    prepared = client.post(url + "/prepare", json={"definition": raw.model_dump(mode="json")})
    assert prepared.status_code == 200, prepared.text
    data = prepared.json()["data"]
    response = client.post(
        url,
        json={
            "definition": data["definition"],
            "definition_hash": data["definition_hash"],
            "bindings": [{"path": binding, "value": "route debug"}],
            "context": {},
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["data"]["outputs"] == {"summary": "route debug", "count": 0}
    assert [(node["node_key"], node["node_type"]) for node in response.json()["data"]["nodes"]] == [("out", "output")]
    with Session(database_engine) as session:
        assert [(row.body, row.body_hash) for row in session.exec(select(WorkflowVersionAsset)).all()] == before

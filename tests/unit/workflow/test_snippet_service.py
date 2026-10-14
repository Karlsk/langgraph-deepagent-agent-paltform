"""Committed independent SQLite seam; real PostgreSQL isolation is Task 6."""

from collections.abc import Iterator
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from typing import Any
import hashlib
import socket

import pytest
from fastapi import HTTPException
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from sqlmodel import Session, SQLModel, create_engine, select

from app.models.provider import Provider, ModelConfig
from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowVersionAsset
from app.schemas.workflow_snippet import SnippetExportRequest, SnippetPrepareRequest
from app.workflow import api
from app.services.workflow import snippet as service
from app.models.agent_assets import McpServerConfig
from tests.unit.workflow.p4_fixtures import bind_result
from app.workflow.dsl import WorkflowDefinition
from app.workflow import graph_builder, store
from app.workflow.nodes import factory, llm_node
from app.workflow.store import _render_dsl_body
from app.workflow.snippet_models import SnippetLimits, _snippet_wire
from tests.unit.workflow.snippet_fixtures import ordinary_definition

pytestmark = pytest.mark.unit


@pytest.fixture()
def db(tmp_path: Any) -> Iterator[Session]:
    """Db."""
    engine = create_engine(f"sqlite:///{tmp_path / 'snippet.sqlite'}", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def export(db: Session, definition: dict[str, Any], keys: list[str] | None = None, **kw: Any) -> Any:
    """Export."""
    return service.export_workflow_snippet(
        db,
        SnippetExportRequest(definition=definition, node_keys=keys or ["copy"]),
        limits=kw.get("limits", SnippetLimits()),
        max_nesting_depth=3,
    )


def prepare(db: Session, definition: dict[str, Any], snippet: Any, bindings: list[Any] | None = None) -> Any:
    """Prepare."""
    return service.prepare_workflow_snippet(
        db,
        SnippetPrepareRequest(definition=definition, snippet=_snippet_wire(snippet), bindings=bindings or []),
        limits=SnippetLimits(),
        max_nesting_depth=3,
    )


def test_fact_reader_ignores_pending_and_preserves_caller(db: Session) -> None:
    """Fact reader ignores pending and preserves caller."""
    db.add(Provider(name="committed", type="OPENAI"))
    db.commit()
    row = db.exec(select(Provider)).one()
    row.enabled = False
    pending = Provider(name="pending", type="OPENAI")
    db.add(pending)
    transaction = db.get_transaction()
    with service._snippet_fact_reader(db) as reader:
        assert reader is not db and reader.autoflush is False
        facts = reader.exec(select(Provider)).all()
        assert len(facts) == 1 and facts[0].enabled is True
    assert db.get_transaction() is transaction and transaction is not None and transaction.is_active
    assert pending in db.new and row in db.dirty and row.enabled is False
    assert pending.id is None


def test_connection_bound_reader_does_not_close_caller(db: Session) -> None:
    """Connection bound reader does not close caller."""
    connection = db.get_bind().connect()
    transaction = connection.begin()
    try:
        with Session(connection) as caller:
            with service._snippet_fact_reader(caller) as reader:
                assert reader.get_bind() is not connection
                reader.exec(select(Provider)).all()
            assert not connection.closed and transaction.is_active
    finally:
        transaction.rollback()
        connection.close()


def test_needed_facts_only_and_no_runtime_clients(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    """Needed facts only and no runtime clients."""
    draft = ordinary_definition()
    draft["nodes"].append(
        {"key": "unrelated", "type": "llm", "config": {"provider_ref": "bad/missing", "temperature": 99}}
    )

    original = deepcopy(draft)

    def forbidden(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("forbidden side effect")

    monkeypatch.setattr(db.get_bind(), "connect", forbidden)
    monkeypatch.setattr(api, "_refresh_current_definition", forbidden)
    copied = export(db, draft)
    assert copied.expanded_node_keys == ["copy"]
    assert draft == original
    sql: list[str] = []
    event.listen(db.get_bind(), "before_cursor_execute", lambda _c, _u, statement, *_a: sql.append(statement))
    result = prepare(db, ordinary_definition(), copied.snippet)
    assert not any("max(" in query.lower() for query in sql)
    assert result.ready_to_apply is False and result.prepared is None


@pytest.mark.parametrize(
    "kind,config,inputs,expected_code",
    [
        ("llm", {"temperature": 99}, {"user_prompt": "x"}, "NODE_CONFIG_INVALID"),
        ("llm", {"model_name": ""}, {"user_prompt": "x"}, "NODE_CONFIG_INVALID"),
        ("llm", {}, {}, "NODE_INPUT_REQUIRED"),
        ("llm", {}, {"messages": [{"role": "not-a-role", "content": "x"}]}, "NODE_CONFIG_INVALID"),
        ("http", {"timeout": -1}, {"url": "https://example.test"}, "NODE_CONFIG_INVALID"),
        ("http", {}, {"url": "file:///private"}, "NODE_POLICY_INVALID"),
        ("react", {"max_iterations": 0}, {"user_prompt": "x", "tools": ["ask_human"]}, "NODE_CONFIG_INVALID"),
    ],
)
def test_related_formal_static_admission_rejects(
    db: Session, kind: str, config: Any, inputs: Any, expected_code: str
) -> None:
    """Related formal static admission rejects."""
    draft = ordinary_definition()
    draft["nodes"][1].update(type=kind, config=config, inputs=inputs, outputs=[])
    with pytest.raises(HTTPException) as caught:
        export(db, draft)
    assert caught.value.status_code == 422
    assert expected_code in str(caught.value.detail)


def test_required_provider_committed_fact_and_pending_ignored(db: Session) -> None:
    """Required provider committed fact and pending ignored."""
    provider = Provider(name="p", type="OPENAI", auth_config={"api_key": "must-not-read"})
    db.add(provider)
    db.commit()
    assert provider.id is not None
    db.add(ModelConfig(provider_id=provider.id, name="m", model_id="m"))
    db.commit()
    provider.enabled = False
    draft = ordinary_definition()
    draft["nodes"][1].update(type="llm", config={"provider_ref": "p/m"}, inputs={"user_prompt": "x"}, outputs=[])
    sql: list[str] = []
    event.listen(db.get_bind(), "before_cursor_execute", lambda _c, _u, statement, *_a: sql.append(statement))
    assert export(db, draft).snippet.nodes[0].type == "llm"
    assert provider in db.dirty and not provider.enabled
    assert not any("auth_config" in query or "UPDATE" in query for query in sql)
    draft["nodes"][1]["config"]["provider_ref"] = "p/missing"
    with pytest.raises(HTTPException) as caught:
        export(db, draft)
    assert caught.value.status_code == 422


def test_necessary_facts_failure_is_503(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    """Necessary facts failure is 503."""
    draft = ordinary_definition()
    draft["nodes"][1].update(type="llm", config={"provider_ref": "p/m"}, inputs={"user_prompt": "x"}, outputs=[])

    def unavailable(*a: Any, **k: Any) -> Any:
        raise OperationalError("SELECT", {}, Exception("private credential"))

    monkeypatch.setattr(db.get_bind(), "connect", unavailable)
    with pytest.raises(HTTPException) as caught:
        export(db, draft)
    assert caught.value.status_code == 503 and "private credential" not in str(caught.value.detail)


def test_concurrent_copies_are_detached(db: Session) -> None:
    """Concurrent copies are detached."""
    raw = ordinary_definition()
    original = deepcopy(raw)
    with ThreadPoolExecutor(2) as workers:
        results = list(workers.map(lambda _: export(db, raw), range(2)))
    results[0].snippet.nodes[0].config["opaque"] = "changed"
    assert results[1].snippet.nodes[0].config["opaque"] == "$${nodes.before.outputs.value}"
    assert raw == original


def child_draft(db: Session, *, pin: int | None = None, child_version: int = 2) -> dict[str, Any]:
    """Child draft."""
    child = WorkflowDefinition.model_validate(
        {
            "workflow_id": "child",
            "version": child_version,
            "status": "draft",
            "entry_point": "work",
            "outputs": [{"key": "value"}],
            "nodes": [{"key": "work", "type": "future_plugin", "outputs": [{"key": "value"}]}],
        }
    )
    bind_result(child, source="work", bindings={"value": {"ref": ["nodes", "work", "outputs", "value"]}})
    body = _render_dsl_body(child)
    db.add(WorkflowDefinitionAsset(workflow_id="child", entry_point="work", kind="task"))
    db.add(
        WorkflowVersionAsset(
            workflow_id="child", version=child_version, body=body, body_hash=hashlib.sha256(body.encode()).hexdigest()
        )
    )
    db.commit()
    draft = ordinary_definition()
    draft["nodes"][1].update(
        type="subworkflow", config={"workflow_id": "child", "inputs_mapping": {}}, inputs={}, outputs=[]
    )
    if pin is not None:
        draft["nodes"][1]["config"]["version"] = pin
    return draft


def test_subworkflow_pins_committed_snapshot_and_never_current_body(db: Session) -> None:
    """Subworkflow pins committed snapshot and never current body."""
    draft = child_draft(db)
    original = deepcopy(draft)
    copied = export(db, draft)
    assert copied.snippet.nodes[0].config["version"] == 2
    assert [field.key for field in copied.snippet.nodes[0].outputs] == ["value"]
    assert draft == original
    sql: list[str] = []
    event.listen(db.get_bind(), "before_cursor_execute", lambda _c, _u, statement, *_a: sql.append(statement))
    result = prepare(db, ordinary_definition(), copied.snippet)
    assert not any("max(" in query.lower() for query in sql)
    assert result.ready_to_apply and result.prepared.nodes[0].config["version"] == 2
    snapshot = db.exec(select(WorkflowVersionAsset)).one()
    snapshot.body = "corrupt pending"
    assert prepare(db, ordinary_definition(), copied.snippet).ready_to_apply
    assert snapshot in db.dirty


@pytest.mark.parametrize("failure", ["missing_current", "missing_snapshot", "corrupt_snapshot", "missing_pin"])
def test_subworkflow_unavailable_is_located_without_fallback(db: Session, failure: str) -> None:
    """Subworkflow unavailable is located without fallback."""
    draft = child_draft(db, pin=1 if failure == "missing_snapshot" else 2)
    if failure == "missing_current":
        row = db.exec(select(WorkflowDefinitionAsset)).one()
        db.delete(row)
        db.commit()
    if failure == "corrupt_snapshot":
        row = db.exec(select(WorkflowVersionAsset)).one()
        row.body_hash = "not-a-hash"
        db.add(row)
        db.commit()
    if failure == "missing_pin":
        snippet = export(db, draft).snippet
        snippet.nodes[0].config.pop("version")
        with pytest.raises(HTTPException) as caught:
            prepare(db, ordinary_definition(), snippet)
    else:
        with pytest.raises(HTTPException) as caught:
            export(db, draft)
    assert caught.value.status_code == 422
    assert "SUBWORKFLOW" in str(caught.value.detail)


def test_child_closure_is_bounded_and_static_admission_checked(db: Session) -> None:
    """Child closure is bounded and static admission checked."""
    draft = child_draft(db)
    with pytest.raises(HTTPException) as caught:
        export(db, draft, limits=SnippetLimits(graph_nodes=3))
    assert caught.value.status_code == 413
    row = db.exec(select(WorkflowVersionAsset)).one()
    child = WorkflowDefinition.model_validate(
        {
            "workflow_id": "child",
            "version": 2,
            "status": "draft",
            "entry_point": "work",
            "outputs": [{"key": "response"}],
            "nodes": [{"key": "work", "type": "llm", "inputs": {"user_prompt": "x"}, "config": {"temperature": 99}}],
        }
    )
    row.body = _render_dsl_body(child)
    row.body_hash = hashlib.sha256(row.body.encode()).hexdigest()
    db.add(row)
    db.commit()
    with pytest.raises(HTTPException) as caught:
        export(db, draft)
    assert caught.value.status_code == 422 and "NODE_CONFIG_INVALID" in str(caught.value.detail)


def test_prepare_required_target_facts_and_duplicate_bindings_are_local(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Prepare required target facts and duplicate bindings are local."""
    copied = export(db, ordinary_definition()).snippet
    target = ordinary_definition()
    target["nodes"].append(
        {"key": "fact", "type": "llm", "config": {"provider_ref": "private/missing"}, "inputs": {"user_prompt": "x"}}
    )

    def unavailable(*a: Any, **kw: Any) -> Any:
        raise OperationalError("SELECT", {}, Exception("private"))

    monkeypatch.setattr(db.get_bind(), "connect", unavailable)
    source = ["nodes", "before", "outputs", "value"]
    bindings = [{"source": source, "target": ["nodes", "fact", "outputs", "response"]}]
    with pytest.raises(HTTPException) as caught:
        prepare(db, target, copied, bindings)
    assert caught.value.status_code == 503
    with pytest.raises(HTTPException) as caught:
        prepare(db, target, copied, bindings * 2)
    assert caught.value.status_code == 422 and "SNIPPET_BINDING_INVALID" in str(caught.value.detail)


@pytest.mark.parametrize(
    "tools,servers,status",
    [
        (["ask_human"], [], 200),
        (["duckduckgo_results_json"], [], 200),
        ([], [], 422),
        (["unknown"], [], 422),
        ([4], [], 422),
        ("literal", [], 422),
        (["mcp__tool"], [], 200),
        ([], ["mcp"], 200),
        ([{"ref": ["config", "tools"]}], ["mcp"], 200),
        ({"ref": ["config", "tools"]}, [], 200),
    ],
)
def test_react_static_tools_never_read_credentials(db: Session, tools: Any, servers: list[str], status: int) -> None:
    """React static tools never read credentials."""
    db.add(
        McpServerConfig(
            name="mcp", content_hash="test", transport="stdio", command="offline", env={"TOKEN": "${PRIVATE_SECRET}"}
        )
    )
    db.commit()
    draft = ordinary_definition()
    draft["config"]["tools"] = []
    draft["nodes"][1].update(
        type="react", config={"mcp_servers": servers}, inputs={"user_prompt": "x", "tools": tools}, outputs=[]
    )
    if status == 200:
        assert export(db, draft).snippet.nodes[0].type == "react"
    else:
        with pytest.raises(HTTPException) as caught:
            export(db, draft)
        assert caught.value.status_code == status


def test_no_dns_env_secret_client_registration_or_write_ports(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    """No dns env secret client registration or write ports."""

    def forbidden(*a: Any, **kw: Any) -> Any:
        raise AssertionError("forbidden operation")

    ordinary_definition()  # Install the fixture plugin before forbidding every registry/runtime port.
    before = dict(factory._NODE_REGISTRY)
    for module, name in [
        (socket, "getaddrinfo"),
        (llm_node, "resolve_api_key"),
        (llm_node, "build_chat_client"),
        (graph_builder, "_resolved_secrets"),
        (factory, "register_node_type"),
        (factory, "create_node"),
        (store, "save_definition"),
        (store, "save_version_snapshot"),
        (store, "rebuild_references"),
    ]:
        monkeypatch.setattr(module, name, forbidden)
    for cls in before.values():
        monkeypatch.setattr(cls, "__init__", forbidden)
    draft = ordinary_definition()
    draft["features"] = {"allow_private_networks": False}
    draft["nodes"][1].update(type="http", config={}, inputs={"url": "https://offline.example"}, outputs=[])
    assert export(db, draft).snippet.nodes[0].type == "http"
    draft["nodes"][1].update(
        type="llm", config={"api_key_env": "ABSENT_SECRET"}, inputs={"user_prompt": "x"}, outputs=[]
    )
    copied = export(db, draft)
    assert prepare(db, ordinary_definition(), copied.snippet).ready_to_apply
    assert dict(factory._NODE_REGISTRY) == before


@pytest.mark.parametrize(
    "config,inputs",
    [
        ({}, {}),
        ({}, {"url": "https://offline.example", "method": "WRONG"}),
        ({"mock_enabled": True}, {"url": "https://offline.example"}),
    ],
)
def test_http_formal_static_requirements_are_not_skipped(db: Session, config: Any, inputs: Any) -> None:
    """Http formal static requirements are not skipped."""
    draft = ordinary_definition()
    draft["nodes"][1].update(type="http", config=config, inputs=inputs, outputs=[])
    with pytest.raises(HTTPException) as caught:
        export(db, draft)
    expected_code = "NODE_INPUT_REQUIRED" if not inputs else "NODE_CONFIG_INVALID"
    assert caught.value.status_code == 422 and expected_code in str(caught.value.detail)


def test_invalid_reference_does_not_authorize_host_asset_reads(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    """Invalid reference does not authorize host asset reads."""
    draft = ordinary_definition()
    draft["nodes"][1].update(
        type="llm",
        config={"provider_ref": "missing/model"},
        inputs={"user_prompt": {"ref": ["input", "not_declared"]}},
        outputs=[],
    )

    def unavailable(*a: Any, **kw: Any) -> Any:
        raise OperationalError("SELECT", {}, Exception("private"))

    monkeypatch.setattr(db.get_bind(), "connect", unavailable)
    with pytest.raises(HTTPException) as caught:
        export(db, draft)
    assert caught.value.status_code == 422 and "REF_NOT_FOUND" in str(caught.value.detail)


@pytest.mark.parametrize("operation", ["export", "prepare"])
@pytest.mark.parametrize("mock_enabled", [False, "false", "0", True])
@pytest.mark.parametrize("url", ["file:///private", "http://127.0.0.1/private", "https://offline.example"])
def test_http_normalized_mock_policy_preserves_raw_config(
    db: Session, monkeypatch: pytest.MonkeyPatch, operation: str, mock_enabled: Any, url: str
) -> None:
    """False-like mock strings must not bypass URL or private-IP admission."""
    ordinary_definition()  # Fixture setup precedes the no-registration proof.
    before_registry = dict(factory._NODE_REGISTRY)

    def forbidden(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("snippet proof reached a forbidden runtime port")

    for module, name in [
        (socket, "getaddrinfo"),
        (factory, "register_node_type"),
        (factory, "create_node"),
        (llm_node, "resolve_api_key"),
        (llm_node, "build_chat_client"),
        (store, "save_definition"),
        (store, "save_version_snapshot"),
        (store, "rebuild_references"),
    ]:
        monkeypatch.setattr(module, name, forbidden)
    for cls in before_registry.values():
        monkeypatch.setattr(cls, "__init__", forbidden)
    monkeypatch.setattr(db.get_bind(), "connect", forbidden)
    draft = ordinary_definition()
    draft["features"] = {"allow_private_networks": False}
    draft["nodes"][1].update(
        type="http",
        config={"mock_enabled": mock_enabled, "mock_responses": {"offline": "value"}},
        inputs={"url": "https://offline.example"},
        outputs=[],
    )
    target = ordinary_definition()
    target["features"] = {"allow_private_networks": False}
    if operation == "prepare":
        document = export(db, draft).snippet
        document.nodes[0].inputs["url"] = url
        original = deepcopy(_snippet_wire(document))
    else:
        draft["nodes"][1]["inputs"]["url"] = url
        original = deepcopy(draft)
    expected_success = mock_enabled is True or url == "https://offline.example"
    if expected_success:
        result = export(db, draft) if operation == "export" else prepare(db, target, document)
        if operation == "export":
            assert result.snippet.nodes[0].config["mock_enabled"] == mock_enabled
        else:
            assert result.ready_to_apply and result.prepared is not None
            assert result.prepared.nodes[0].config["mock_enabled"] == mock_enabled
    else:
        with pytest.raises(HTTPException) as caught:
            export(db, draft) if operation == "export" else prepare(db, target, document)
        assert caught.value.status_code == 422
        assert any(
            issue["code"] == "NODE_POLICY_INVALID" and issue["field"].endswith("inputs/url")
            for issue in caught.value.detail
        )
    assert (draft if operation == "export" else _snippet_wire(document)) == original
    assert dict(factory._NODE_REGISTRY) == before_registry


@pytest.mark.parametrize("operation", ["export", "prepare"])
def test_genuine_http_mock_still_requires_responses(db: Session, operation: str) -> None:
    """Proof normalization must keep the original mock-response prerequisite."""
    draft = ordinary_definition()
    draft["nodes"][1].update(
        type="http",
        config={"mock_enabled": True, "mock_responses": {"offline": "value"}},
        inputs={"url": "file:///private"},
        outputs=[],
    )
    if operation == "prepare":
        document = export(db, draft).snippet
        document.nodes[0].config.pop("mock_responses")
    else:
        draft["nodes"][1]["config"].pop("mock_responses")
    with pytest.raises(HTTPException) as caught:
        export(db, draft) if operation == "export" else prepare(db, ordinary_definition(), document)
    assert caught.value.status_code == 422 and "mock_responses" in str(caught.value.detail)

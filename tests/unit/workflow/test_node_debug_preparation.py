"""Offline host preparation: exact snapshots, scoped facts and zero writes."""

import hashlib
import json
import subprocess
import sys
from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy import event
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select
from yaml import safe_dump

from app.core.langgraph import tools as tools_module
from app.services.agents import workflow_bridge as bridge, mcp_manager
from app.core import mcp_client
from app import services
from app.services import db_service
from app.services.database import database_service
from app.services.llm import LLMRegistry, llm_service
from app.services.llm import llm_store
from app.workflow.nodes import llm_node, http_node, python_node, react_node
from app.workflow.registry import WorkflowRegistry
from app.workflow import store
from app.workflow.nodes import factory as from_nodes
from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowVersionAsset
from app.models.provider import ModelConfig, Provider
from app.schemas.workflow_debug import DebugLimits, DebugPrepareRequest
from app.services.workflow import node_debug as debug
from app.workflow.dsl import Edge, FieldDef, FieldType, Node, SecretRef, WorkflowDefinition
from app.workflow.models import WorkflowNotFoundError
from tests.unit.workflow.p4_fixtures import bind_result, caller, leaf
from tests.unit.workflow.p6_debug_fixtures import debug_definition, debug_python

pytestmark = pytest.mark.unit
LIMITS = DebugLimits(
    timeout_seconds=600, request_bytes=2097152, process_nodes=1000, process_bytes=2097152, result_bytes=2097152
)


@pytest.fixture()
def db() -> Iterator[Session]:
    """Own and close the isolated SQLite engine even when a test fails."""
    engine = create_engine("sqlite://", poolclass=StaticPool)
    try:
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            yield session
    finally:
        engine.dispose()


def seed(db: Session, *definitions: WorkflowDefinition) -> None:
    """Create immutable snapshots only during fixture setup."""
    for definition in definitions:
        if db.get(WorkflowDefinitionAsset, definition.workflow_id) is None:
            db.add(WorkflowDefinitionAsset(workflow_id=definition.workflow_id, entry_point=definition.entry_point))
        body = safe_dump(definition.model_dump(mode="json"))
        db.add(
            WorkflowVersionAsset(
                workflow_id=definition.workflow_id,
                version=definition.version,
                body=body,
                body_hash=hashlib.sha256(body.encode()).hexdigest(),
            )
        )
    db.commit()


def assemble(
    db: Session, definition: WorkflowDefinition, *, key: str | None = None, pin: bool = True
) -> tuple[debug.PreparedNodeDebug | None, Any]:
    """Call the frozen preparation seam with offline test limits."""
    return debug._assemble_node_debug(
        db,
        definition,
        workflow_id=definition.workflow_id,
        node_key=key or definition.nodes[0].key,
        allow_pin=pin,
        limits=LIMITS,
        max_nesting_depth=3,
    )


def test_hash_canonicalizes_mapping_not_arrays() -> None:
    """Verify hash canonicalizes mapping not arrays."""
    left, right = leaf("debug"), leaf("debug")
    left.config, right.config = {"b": 2, "a": 1}, {"a": 1, "b": 2}
    assert debug._debug_definition_hash(left) == debug._debug_definition_hash(right)
    left.config, right.config = {"items": [1, 2]}, {"items": [2, 1]}
    assert debug._debug_definition_hash(left) != debug._debug_definition_hash(right)


def test_old_root_and_draft_are_isolated_and_readonly(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify old root and draft are isolated and readonly."""
    root = debug_definition()
    seed(db, root, leaf(root.workflow_id, version=2))
    root.nodes[0].config["sandboxed"] = False
    root.features.timeout = 45
    before = root.model_dump(mode="json")
    sql: list[str] = []
    event.listen(
        db.get_bind(), "before_cursor_execute", lambda _c, _cur, statement, _p, _ctx, _many: sql.append(statement)
    )

    def forbidden(*_a: Any, **_kw: Any) -> None:
        pytest.fail("preparation crossed a write port")

    for name in ("commit", "flush", "add", "delete"):
        monkeypatch.setattr(db, name, forbidden)
    prepared, report = assemble(db, root)
    assert report.ok and prepared is not None
    assert prepared.target.definition.version == 1
    assert prepared.target.node.config["sandboxed"] is True
    assert prepared.limits.timeout_seconds == 45
    assert root.model_dump(mode="json") == before
    assert all(statement.lstrip().upper().startswith("SELECT") for statement in sql)
    assert debug._debug_prepare_response(prepared, report).definition_hash == prepared.definition_hash


@pytest.mark.parametrize("key", [None, "missing"])
def test_missing_current_root_or_key_is_404(db: Session, key: str | None) -> None:
    """Verify missing current root or key is 404."""
    root = debug_definition()
    if key:
        seed(db, root)
    with pytest.raises(WorkflowNotFoundError):
        assemble(db, root, key=key)


@pytest.mark.parametrize("change", ["id", "version", "badid", "duplicate"])
def test_identity_rejects_invalid_basis(db: Session, change: str) -> None:
    """Verify identity rejects invalid basis."""
    root = debug_definition()
    seed(db, root)
    workflow_id = root.workflow_id
    if change == "id":
        workflow_id = "different"
    elif change == "version":
        root.version = 99
    elif change == "badid":
        workflow_id = root.workflow_id = "../bad"
    else:
        root.nodes.append(root.nodes[0].model_copy(deep=True))
    prepared, report = debug._assemble_node_debug(
        db, root, workflow_id=workflow_id, node_key="emit", allow_pin=True, limits=LIMITS, max_nesting_depth=3
    )
    assert prepared is None and not report.ok
    assert {issue.code for issue in report.issues} & {"DEBUG_DEFINITION_MISMATCH", "NODE_KEY_DUP"}


def test_prepare_pins_latest_and_execute_never_rebinds(db: Session) -> None:
    """Verify prepare pins latest and execute never rebinds."""
    root = caller(pin=None)
    child1, child2 = leaf(version=1), leaf(version=2)
    seed(db, root, child1, child2)
    original = root.model_dump(mode="json")
    prepared, report = assemble(db, root)
    assert report.ok and prepared is not None
    assert prepared.target.node.config["version"] == 2
    assert ("child", 2) in prepared.selected
    assert any(issue.code == "SUBWORKFLOW_VERSION_PINNED" for issue in report.issues)
    assert root.model_dump(mode="json") == original
    seed(db, leaf(version=3))
    executed, second = assemble(db, prepared.target.definition, pin=False)
    assert second.ok and executed is not None
    assert executed.target.node.config["version"] == 2
    assert executed.definition_hash == prepared.definition_hash
    missing, invalid = assemble(db, root, pin=False)
    assert missing is None and "SUBWORKFLOW_CONFIG_INVALID" in {issue.code for issue in invalid.issues}


def test_source_only_pins_outputs_without_child_closure_or_capabilities(db: Session) -> None:
    """Verify source only pins outputs without child closure or capabilities."""
    root = caller(pin=None)
    root.nodes[0].outputs = []
    root.nodes.append(debug_python("consume", {"ref": ["nodes", "call_child", "outputs", "value"]}))
    root.edges = [Edge(source="call_child", target="consume")]
    child = caller("child", child_id="absent", pin=None)
    seed(db, root, child)
    prepared, report = assemble(db, root, key="consume")
    assert report.ok and prepared is not None
    assert set(prepared.selected) == {("child", 1)}
    assert prepared.target.definition.nodes[0].outputs == child.outputs
    failed, invalid = assemble(db, root)
    assert failed is None and not invalid.ok


def test_unrelated_broken_child_and_config_are_not_loaded(db: Session) -> None:
    """Verify unrelated broken child and config are not loaded."""
    root = debug_definition()
    root.nodes.extend([caller().nodes[0], Node(key="bad", type="llm", config={"extra": "invalid"})])
    seed(db, root)
    prepared, report = assemble(db, root)
    assert report.ok and prepared is not None and prepared.selected == {}


@pytest.mark.parametrize("kind", ["llm", "react", "http", "python"])
def test_selected_formal_config_rejected_without_instantiation(db: Session, kind: str) -> None:
    """Verify selected formal config rejected without instantiation."""
    root = debug_definition()
    root.nodes[0] = Node(key="emit", type=kind, config={"unexpected": "sk-private-detail"})
    if kind == "python":
        root.nodes[0] = debug_python()
        root.nodes[0].config["unexpected"] = "sk-private-detail"
    seed(db, root)
    prepared, report = assemble(db, root)
    assert prepared is None and not report.ok
    assert "NODE_POLICY_INVALID" in {issue.code for issue in report.issues}
    assert "sk-private-detail" not in report.model_dump_json()


def test_wire_default_presence_and_requirements(db: Session) -> None:
    """Verify wire default presence and requirements."""
    root = debug_definition(
        {"ref": ["input", "sample"]}, fields=[FieldDef(key="sample", type=FieldType.json, required=False)]
    )
    seed(db, root)
    draft = DebugPrepareRequest.model_validate_json(DebugPrepareRequest(definition=root).model_dump_json()).definition
    prepared, report = assemble(db, draft)
    assert prepared is not None and report.ok
    response = debug._debug_prepare_response(prepared, report)
    wire = json.loads(response.model_dump_json())
    assert "default" not in wire["definition"]["inputs"][0]
    assert wire["requirements"][0]["has_default"] is False


@pytest.mark.parametrize("timeout", [0, -1, True])
def test_invalid_actual_timeout_is_located_before_limits(db: Session, timeout: int) -> None:
    """Verify invalid actual timeout is located before limits."""
    root = debug_definition()
    seed(db, root)
    root.features.timeout = timeout
    prepared, report = assemble(db, root)
    assert prepared is None and not report.ok
    assert report.issues[0].path == ("definition", "features", "timeout")


def test_formal_output_ref_cannot_read_a_parallel_future_result(db: Session) -> None:
    """A formal exit cannot precede a parallel consumer merely through an END edge."""
    root = caller(pin=None)
    root.nodes[0].outputs = []
    root.nodes.append(debug_python("consume", {"ref": ["output", "value"]}))
    root.nodes[-1].outputs = [FieldDef(key="result", type=FieldType.json)]
    root.nodes[-1].config["code"] = 'def main(value):\n    return {"result": value}'
    root.edges = [
        Edge(source="call_child", target="result"),
        Edge(source="result", target="END"),
        Edge(source="call_child", target="consume"),
    ]
    seed(db, root, leaf())
    prepared, report = assemble(db, root, key="consume")
    assert prepared is None and not report.ok
    assert {issue.code for issue in report.issues} == {"REF_SIBLING_INVISIBLE"}


def test_selected_closure_keeps_same_child_two_versions(db: Session) -> None:
    """Verify selected closure keeps same child two versions."""
    root = caller(child_id="middle")
    middle = caller("middle", child_id="child", pin=1)
    other = caller("ignored", child_id="child", pin=2).nodes[0]
    other.key = "other"
    middle.nodes.append(other)
    middle.edges = [Edge(source="call_child", target="other"), Edge(source="other", target="END")]
    bind_result(middle, source="other", bindings={"value": {"ref": ["nodes", "other", "outputs", "value"]}})
    seed(db, root, middle, leaf(version=1), leaf(version=2))
    prepared, report = assemble(db, root)
    assert report.ok and prepared is not None
    assert set(prepared.selected) == {("middle", 1), ("child", 1), ("child", 2)}
    assert all(child.nodes[0].config["sandboxed"] for key, child in prepared.selected.items() if key[0] == "child")


@pytest.mark.parametrize("broken", ["hash", "identity", "config"])
def test_related_bad_snapshot_rejected_without_latest_fallback(db: Session, broken: str) -> None:
    """Verify related bad snapshot rejected without latest fallback."""
    root = caller()
    seed(db, root, leaf(), leaf(version=2))
    snapshot = db.exec(
        debug.select(WorkflowVersionAsset).where(
            WorkflowVersionAsset.workflow_id == "child", WorkflowVersionAsset.version == 1
        )
    ).one()
    if broken == "hash":
        snapshot.body_hash = "0" * 64
    else:
        child = leaf("wrong" if broken == "identity" else "child")
        if broken == "config":
            child.nodes[0].config["extra"] = "invalid"
        snapshot.body = safe_dump(child.model_dump(mode="json"))
        snapshot.body_hash = hashlib.sha256(snapshot.body.encode()).hexdigest()
    db.add(snapshot)
    db.commit()
    prepared, report = assemble(db, root)
    assert prepared is None and not report.ok
    assert {issue.code for issue in report.issues} & {"SUBWORKFLOW_NOT_FOUND", "NODE_POLICY_INVALID"}


def model_root(kind: str = "llm", **config: Any) -> WorkflowDefinition:
    """Build one configured model node without constructing a client."""
    root = debug_definition()
    root.nodes[0] = Node(key="emit", type=kind, inputs={"user_prompt": "hello"}, config=config)
    return root


@pytest.mark.parametrize("kind", ["llm", "react"])
def test_provider_facts_use_request_session_and_no_client(
    db: Session, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    """Verify provider facts use request session and no client."""
    root = model_root(kind, provider_ref="acme/model")
    if kind == "react":
        root.nodes[0].inputs["tools"] = ["ask_human"]
    seed(db, root)
    seen: list[str] = []
    connection = db.connection()
    transaction = connection.get_transaction()

    def validate(session: Session, reference: str) -> tuple[Any, Any]:
        assert session is not db and not session.autoflush
        assert session.connection() is connection and connection.get_transaction() is transaction
        seen.append(reference)
        return object(), object()

    monkeypatch.setattr(debug, "validate_reference_in_session", validate)
    prepared, report = assemble(db, root)
    assert report.ok and prepared is not None
    assert seen == ["acme/model"]

    def missing(*_a: Any) -> tuple[Any, Any]:
        raise ValueError("sk-private-provider")

    monkeypatch.setattr(debug, "validate_reference_in_session", missing)
    invalid, rejected = assemble(db, root)
    assert invalid is None and not rejected.ok
    assert "sk-private-provider" not in rejected.model_dump_json()


@pytest.mark.parametrize(
    "case", ["env", "model", "roles", "prompt", "empty_tools", "unknown_tool", "missing_mcp", "bad_name"]
)
def test_selected_capability_facts_are_located(db: Session, monkeypatch: pytest.MonkeyPatch, case: str) -> None:
    """Verify selected capability facts are located."""
    monkeypatch.setenv("DEBUG_API_KEY", "sk-host-value")
    root = model_root(
        "react" if case in {"empty_tools", "unknown_tool", "missing_mcp", "bad_name"} else "llm",
        api_key_env="DEBUG_API_KEY",
    )
    if case == "env":
        monkeypatch.delenv("DEBUG_API_KEY")
    elif case == "model":
        root.nodes[0].config["model_name"] = ""
    elif case == "roles":
        root.nodes[0].inputs["messages"] = [{"role": "bad", "content": "private"}]
    elif case == "prompt":
        root.nodes[0].inputs.clear()
    elif case == "unknown_tool":
        root.nodes[0].inputs["tools"] = ["ask_human", "nonexistent"]
    elif case == "missing_mcp":
        root.nodes[0].config["mcp_servers"] = ["absent"]
    elif case == "bad_name":
        root.nodes[0].inputs["tools"] = [17]
    else:
        root.nodes[0].inputs["tools"] = []
    seed(db, root)
    prepared, report = assemble(db, root)
    assert prepared is None and not report.ok
    assert "NODE_POLICY_INVALID" in {issue.code for issue in report.issues}
    assert "sk-host-value" not in report.model_dump_json()


@pytest.mark.parametrize("case", ["good", "disabled", "invalid", "placeholder"])
def test_mcp_facts_load_only_requested_server(db: Session, monkeypatch: pytest.MonkeyPatch, case: str) -> None:
    """Verify mcp facts load only requested server."""
    monkeypatch.setenv("DEBUG_API_KEY", "sk-host-value")
    root = model_root("react", api_key_env="DEBUG_API_KEY", mcp_servers=["selected"])
    seed(db, root)
    db.add(
        debug.McpServerConfig(
            name="selected",
            transport="http",
            url="https://example.org/mcp" if case != "invalid" else None,
            enabled=case != "disabled",
            headers={"Authorization": "${DEBUG_MISSING_TOKEN}"} if case == "placeholder" else {},
            content_hash="h",
        )
    )
    db.add(debug.McpServerConfig(name="unrelated", transport="invalid", content_hash="h"))
    db.commit()
    sql: list[tuple[str, Any]] = []
    event.listen(db.get_bind(), "before_cursor_execute", lambda _c, _cur, s, p, _ctx, _many: sql.append((s, p)))
    prepared, report = assemble(db, root)
    assert report.ok is (case == "good")
    assert (prepared is not None) is (case == "good")
    mcp_reads = [(s, p) for s, p in sql if "mcp_server_config" in s]
    assert len(mcp_reads) == 1 and "selected" in mcp_reads[0][1] and "unrelated" not in mcp_reads[0][1]


def test_preparation_leaves_dirty_session_unflushed_and_all_ports_idle(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify preparation leaves dirty session unflushed and all ports idle."""
    root = debug_definition()
    seed(db, root)
    asset = db.get(WorkflowDefinitionAsset, root.workflow_id)
    assert asset is not None
    asset.name = "pending edit"
    registry = WorkflowRegistry()
    registry.register_uncompiled(leaf("formal_existing"))
    monkeypatch.setattr(bridge, "_REGISTRY", registry)
    maps = (
        registry._definitions,
        registry._registered_versions,
        registry._compiled,
        registry._registered_default_edges,
        registry._default_edges,
    )
    registry_before = [dict(mapping) for mapping in maps]
    catalog_before = dict(mcp_manager._catalog_cache)
    pool_before = dict(mcp_client._sessions)

    def forbidden(*_a: Any, **_kw: Any) -> None:
        pytest.fail("preparation invoked runtime/write port")

    for owner, names in [
        (db, ["flush", "commit"]),
        (from_nodes, ["create_node"]),
        (bridge, ["_refresh_current_definition", "_prepare_current_workflow"]),
        (
            store,
            ["_atomic_write", "save_definition", "save_version_snapshot", "rebuild_references", "_preview_definition"],
        ),
    ]:
        for name in names:
            monkeypatch.setattr(owner, name, forbidden)
    for owner, names in [
        (llm_store, ["build_chat_model"]),
        (llm_node, ["build_chat_client", "ChatOpenAI", "ChatAnthropic"]),
        (mcp_manager, ["build_tool_catalog", "get_mcp_tools"]),
        (mcp_client, ["create_session", "load_server_tools"]),
        (llm_node.LLMNode, ["__init__"]),
        (http_node.HTTPNode, ["__init__"]),
        (python_node.PythonNode, ["__init__"]),
        (react_node.ReactNode, ["__init__"]),
    ]:
        for name in names:
            monkeypatch.setattr(owner, name, forbidden)
    prepared, report = assemble(db, root)
    assert report.ok and prepared is not None
    assert [dict(mapping) for mapping in maps] == registry_before
    assert mcp_manager._catalog_cache == catalog_before and mcp_client._sessions == pool_before
    assert asset in db.dirty and asset.name == "pending edit"
    assert bridge._REGISTRY is registry


@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_hash_rejects_nonfinite_and_uses_frozen_utf8_dump(value: float) -> None:
    """Verify hash rejects nonfinite and uses frozen utf8 dump."""
    root = debug_definition()
    root.config["text"] = "中文"
    expected = hashlib.sha256(
        json.dumps(
            root.model_dump(mode="json"), sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()
    assert debug._debug_definition_hash(root) == expected
    root.config["bad"] = value
    with pytest.raises(ValueError, match="finite"):
        debug._debug_definition_hash(root)


def test_builtin_metadata_matches_real_offline_catalog() -> None:
    """Verify builtin metadata matches real offline catalog."""
    assert {tool.name for tool in tools_module.tools} == debug.BUILTIN_TOOL_NAMES


def test_dynamic_tools_defer_original_expression_but_resolved_samples_are_literal(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify dynamic tools defer original expression but resolved samples are literal."""
    monkeypatch.setenv("DEBUG_API_KEY", "sk-host-value")
    root = model_root("react", api_key_env="DEBUG_API_KEY")
    root.inputs = [FieldDef(key="names", type=FieldType.list)]
    root.nodes[0].inputs["tools"] = {"ref": ["input", "names"]}
    seed(db, root)
    prepared, report = assemble(db, root)
    assert report.ok and prepared is not None
    assert any(item.path == ("input", "names") for item in prepared.target.requirements)
    good = debug._resolved_tool_facts(db, ["ask_human"], [], path=("definition", "nodes", "0"))
    assert good == []
    for value in (["ask_human", "absent"], ["${input.names}"], {"ref": ["input", "names"]}, []):
        bad = debug._resolved_tool_facts(db, value, [], path=("definition", "nodes", "0"))
        assert bad and bad[0].code == "NODE_POLICY_INVALID"


def test_body_response_maps_requirements_and_generated_secret_sources(db: Session) -> None:
    """Verify body response maps requirements and generated secret sources."""
    from_body = debug_definition()
    from_body.nodes.insert(0, Node(key="repeat", type="loop", config={"body": ["emit"], "items": []}))
    from_body.entry_point = "repeat"
    from_body.nodes[1].inputs["value"] = {"ref": ["sys", "iteration_item"]}
    seed(db, from_body)
    prepared, report = assemble(db, from_body, key="emit")
    assert prepared is not None and report.ok
    response = debug._debug_prepare_response(prepared, report)
    assert response.loop_context is not None and response.loop_context.item_required
    assert response.requirements[0].source == "context"
    assert response.requirements[0].binding_path is None


def test_postgresql_fact_snapshot_setup_precedes_all_queries(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify postgresql fact snapshot setup precedes all queries."""
    root = debug_definition()
    seed(db, root)
    observed: list[str] = []
    connection = db.connection()
    execute = connection.execute

    class Dialect:
        name = "postgresql"

    class Bind:
        dialect = Dialect()

    def tracked(statement: Any, *args: Any, **kwargs: Any) -> Any:
        observed.append(str(statement))
        assert not db.autoflush
        if str(statement).startswith("SET TRANSACTION"):
            return None
        return execute(statement, *args, **kwargs)

    monkeypatch.setattr(connection, "execute", tracked)

    class ReadSession:
        @property
        def no_autoflush(self) -> Any:
            return db.no_autoflush

        def get_bind(self) -> Bind:
            return Bind()

        def connection(self) -> Any:
            return connection

    prepared, report = assemble(ReadSession(), root)  # pyright: ignore[reportArgumentType]
    assert report.ok and prepared is not None
    assert observed[0] == "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"
    assert all(statement.startswith("SELECT") for statement in observed[1:])


def test_deleted_root_cannot_reuse_old_preparation(db: Session) -> None:
    """Verify deleted root cannot reuse old preparation."""
    root = debug_definition()
    seed(db, root)
    prepared, report = assemble(db, root)
    assert report.ok and prepared is not None
    asset = db.get(WorkflowDefinitionAsset, root.workflow_id)
    assert asset is not None
    db.delete(asset)
    db.commit()
    with pytest.raises(WorkflowNotFoundError):
        assemble(db, prepared.target.definition, pin=False)


def test_loop_container_and_unregistered_target_are_always_unsupported(db: Session) -> None:
    """Verify loop container and unregistered target are always unsupported."""
    root = debug_definition()
    seed(db, root)
    for kind in ("loop", "not_registered"):
        root.nodes[0] = Node(key="emit", type=kind)
        prepared, report = assemble(db, root)
        assert prepared is None and [issue.code for issue in report.issues] == ["DEBUG_NODE_UNSUPPORTED"]


@pytest.mark.parametrize("required", [False, True])
def test_secret_fact_scope_and_response_never_returns_host_value(
    db: Session, monkeypatch: pytest.MonkeyPatch, required: bool
) -> None:
    """Verify secret fact scope and response never returns host value."""
    root = debug_definition()
    root.secrets = {"used": SecretRef(env="DEBUG_REQUIRED_SECRET"), "unused": SecretRef(env="DEBUG_MISSING_SECRET")}
    if required:
        root.nodes[0].inputs["value"] = {"ref": ["secrets", "used"]}
    seed(db, root)
    monkeypatch.delenv("DEBUG_REQUIRED_SECRET", raising=False)
    prepared, report = assemble(db, root)
    if required:
        assert prepared is None and not report.ok
        monkeypatch.setenv("DEBUG_REQUIRED_SECRET", "sk-resolved-value")
        prepared, report = assemble(db, root)
    assert prepared is not None and report.ok
    response = debug._debug_prepare_response(prepared, report)
    if required:
        assert response.requirements[0].source == "host"
        assert response.requirements[0].has_default is False
        assert response.requirements[0].default is None
    assert "sk-resolved-value" not in response.model_dump_json()


def test_cold_preparation_import_constructs_no_model_or_tool() -> None:
    """Verify cold preparation import constructs no model or tool."""
    code = """
import sys
from langchain_openai import ChatOpenAI
from langchain_community.tools import DuckDuckGoSearchResults
import langchain_core.tools

def forbidden(*args, **kwargs):
    raise AssertionError('cold preparation import constructed a capability')
ChatOpenAI.__init__ = forbidden
DuckDuckGoSearchResults.__init__ = forbidden
langchain_core.tools.tool = forbidden
import app.services.workflow.node_debug
assert 'app.services.llm.registry' not in sys.modules
assert 'app.services.llm.service' not in sys.modules
assert 'app.core.langgraph.tools' not in sys.modules
assert 'app.main' not in sys.modules
"""
    result = subprocess.run(  # noqa: S603 - fixed offline Python probe, no request data
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_bad_provider_fact_does_not_enumerate_unrelated_catalog(db: Session) -> None:
    """Verify bad provider fact does not enumerate unrelated catalog."""
    statements: list[str] = []
    event.listen(
        db.get_bind(),
        "before_cursor_execute",
        lambda _c, _cur, statement, _p, _ctx, _many: statements.append(statement),
    )
    with db.no_autoflush, pytest.raises(ValueError):
        debug.validate_reference_in_session(db, "absent/model")
    assert statements and all("WHERE" in statement for statement in statements)
    assert len(statements) == 1


def test_legacy_package_exports_are_lazy_and_keep_identity() -> None:
    """Verify legacy package exports are lazy and keep identity."""
    code = """
import sys
import app.services as services
assert services.__all__ == ['database_service', 'LLMRegistry', 'llm_service']
assert 'app.services.llm.registry' not in sys.modules
assert set(services.__all__) <= set(dir(services))
try:
    services.not_an_export
except AttributeError:
    pass
else:
    raise AssertionError('unknown export accepted')
from app.services import db_service
assert db_service.__name__ == 'app.services.db_service'
from app.services.database import database_service
assert services.database_service is database_service
from app.services.llm import LLMRegistry, llm_service
assert services.LLMRegistry is LLMRegistry
assert services.llm_service is llm_service
"""
    result = subprocess.run(  # noqa: S603 - fixed offline Python probe, no request data
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_package_exports_preserve_public_compatibility() -> None:
    """Keep public discovery, object identities and normal submodule imports."""
    assert services.__all__ == ["database_service", "LLMRegistry", "llm_service"]
    assert set(services.__all__) <= set(dir(services))
    assert services.database_service is database_service
    assert services.LLMRegistry is LLMRegistry
    assert services.llm_service is llm_service
    assert db_service.__name__ == "app.services.db_service"
    with pytest.raises(AttributeError, match="not_an_export"):
        _ = services.not_an_export


@pytest.mark.parametrize("actual_child", [False, True])
@pytest.mark.parametrize("allow_pin", [False, True])
@pytest.mark.parametrize(
    "name", ["ask_human", "available__remote", "absent_builtin", "missing__remote", "disabled__remote"]
)
def test_mixed_tools_admit_each_static_name_at_original_index(
    db: Session, monkeypatch: pytest.MonkeyPatch, actual_child: bool, allow_pin: bool, name: str
) -> None:
    """Dynamic siblings never hide statically known root or child capability facts."""
    monkeypatch.setenv("DEBUG_API_KEY", "sk-host-value")
    selected = model_root("react", api_key_env="DEBUG_API_KEY")
    selected.inputs = [FieldDef(key="tool_name", type=FieldType.str)]
    selected.nodes[0].inputs["tools"] = [{"ref": ["input", "tool_name"]}, name]
    if actual_child:
        selected.workflow_id = "mixed_child"
        selected.outputs = [FieldDef(key="result", type=FieldType.str)]
        selected.edges = [Edge(source="emit", target="END")]
        bind_result(selected, source="emit", bindings={"result": {"ref": ["nodes", "emit", "outputs", "result"]}})
        root = caller("mixed_parent", child_id=selected.workflow_id)
        root.nodes[0].config["inputs_mapping"] = {"tool_name": "ask_human"}
        root.nodes[0].outputs = []
        root.outputs = [FieldDef(key="result", type=FieldType.str)]
        bind_result(
            root, source="call_child", bindings={"result": {"ref": ["nodes", "call_child", "outputs", "result"]}}
        )
        seed(db, root, selected)
    else:
        root = selected
        seed(db, root)
    db.add(
        debug.McpServerConfig(
            name="disabled", transport="http", url="https://example.org/mcp", enabled=False, content_hash="h"
        )
    )
    db.add(debug.McpServerConfig(name="available", transport="http", url="https://example.org/mcp", content_hash="h"))
    db.commit()
    prepared, report = assemble(db, root, pin=allow_pin)
    if name in {"ask_human", "available__remote"}:
        assert prepared is not None and report.ok
    else:
        assert prepared is None and not report.ok
        assert any(
            issue.code == "NODE_POLICY_INVALID" and issue.path[-3:] == ("inputs", "tools", "1")
            for issue in report.issues
        )


@pytest.mark.parametrize("allow_pin", [False, True])
@pytest.mark.parametrize("snapshot_kind", ["root", "child"])
def test_loaded_dirty_snapshot_cannot_replace_database_version(
    db: Session, allow_pin: bool, snapshot_kind: str
) -> None:
    """Saved basis and exact child pins read database bytes despite pending ORM edits."""
    child = leaf("committed_child", value="committed")
    root = caller("committed_parent", child_id=child.workflow_id)
    seed(db, root, child)
    workflow_id = root.workflow_id if snapshot_kind == "root" else child.workflow_id
    snapshot = db.exec(select(WorkflowVersionAsset).where(WorkflowVersionAsset.workflow_id == workflow_id)).one()
    committed_body = snapshot.body
    if snapshot_kind == "child":
        pending = child.model_copy(deep=True)
        pending.nodes[0].config["code"] = "def main():\n    return {'value': 'uncommitted'}"
        pending_body = safe_dump(pending.model_dump(mode="json"))
    else:
        pending_body = "not_a_workflow: true"
    snapshot.body = pending_body
    snapshot.body_hash = hashlib.sha256(pending_body.encode()).hexdigest()
    prepared, report = assemble(db, root, pin=allow_pin)
    assert prepared is not None and report.ok
    assert "committed" in prepared.selected[(child.workflow_id, 1)].nodes[0].config["code"]
    assert "uncommitted" not in prepared.selected[(child.workflow_id, 1)].nodes[0].config["code"]
    assert snapshot in db.dirty and snapshot.body == pending_body
    with db.no_autoflush:
        assert (
            db.exec(select(WorkflowVersionAsset.body).where(WorkflowVersionAsset.workflow_id == workflow_id)).one()
            == committed_body
        )


@pytest.mark.parametrize("owner", ["provider", "model"])
@pytest.mark.parametrize("committed_enabled", [False, True])
def test_loaded_dirty_model_facts_use_database_availability(db: Session, owner: str, committed_enabled: bool) -> None:
    """Debug provider adapter and assembly both ignore cached pending availability."""
    root = model_root(provider_ref="acme/model")
    seed(db, root)
    provider = Provider(id=1, name="acme", type="OPENAI", enabled=committed_enabled if owner == "provider" else True)
    model = ModelConfig(
        id=1,
        provider_id=1,
        name="model",
        model_id="offline-model",
        enabled=committed_enabled if owner == "model" else True,
    )
    db.add(provider)
    db.add(model)
    db.commit()
    loaded_provider = db.get(Provider, 1)
    loaded_model = db.get(ModelConfig, 1)
    assert loaded_provider is not None and loaded_model is not None
    dirty = loaded_provider if owner == "provider" else loaded_model
    dirty.enabled = not committed_enabled
    if committed_enabled:
        admitted_provider, admitted_model = debug.validate_reference_in_session(db, "acme/model")
        assert admitted_provider.enabled and admitted_model.enabled
        assert admitted_provider is not loaded_provider and admitted_model is not loaded_model
    else:
        with pytest.raises(ValueError, match="unavailable"):
            debug.validate_reference_in_session(db, "acme/model")
    assert dirty in db.dirty and dirty.enabled is not committed_enabled
    prepared, report = assemble(db, root)
    assert (prepared is not None) is committed_enabled and report.ok is committed_enabled
    assert dirty in db.dirty and dirty.enabled is not committed_enabled


@pytest.mark.parametrize("case", ["disabled", "transport", "url", "headers", "valid"])
def test_loaded_dirty_mcp_facts_use_database_configuration(
    db: Session, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """Direct resolved admission and root admission reject cached MCP substitutions."""
    monkeypatch.setenv("DEBUG_API_KEY", "sk-host-value")
    monkeypatch.delenv("DEBUG_MISSING_TOKEN", raising=False)
    root = model_root("react", api_key_env="DEBUG_API_KEY")
    root.nodes[0].inputs["tools"] = ["selected__remote"]
    seed(db, root)
    server = debug.McpServerConfig(
        name="selected",
        transport="invalid" if case == "transport" else "http",
        url=None if case == "url" else "https://example.org/mcp",
        enabled=case != "disabled",
        headers={"Authorization": "${DEBUG_MISSING_TOKEN}"} if case == "headers" else {},
        content_hash="h",
    )
    db.add(server)
    db.commit()
    loaded = db.get(debug.McpServerConfig, "selected")
    assert loaded is not None
    loaded.enabled = case != "valid"
    loaded.transport = "http"
    loaded.url = "https://example.org/pending"
    loaded.headers = {}
    issues = debug._resolved_tool_facts(db, ["selected__remote"], [], path=("definition", "nodes", "0"))
    assert bool(issues) is (case != "valid")
    prepared, report = assemble(db, root)
    assert (prepared is not None) is (case == "valid") and report.ok is (case == "valid")
    assert loaded in db.dirty and loaded.url == "https://example.org/pending"


@pytest.mark.parametrize("transaction_kind", ["implicit", "explicit", "nested"])
@pytest.mark.parametrize("valid", [False, True])
@pytest.mark.parametrize("fact_kind", ["python", "provider", "mcp"])
def test_fact_reader_preserves_existing_transaction_and_pending_objects(
    db: Session, monkeypatch: pytest.MonkeyPatch, transaction_kind: str, valid: bool, fact_kind: str
) -> None:
    """Reader success/errors borrow exactly the active transaction without savepoints."""
    root = debug_definition()
    if fact_kind == "provider":
        root = model_root(provider_ref="acme/model")
        db.add(Provider(id=1, name="acme", type="OPENAI", enabled=valid))
        db.add(ModelConfig(id=1, provider_id=1, name="model", model_id="offline-model"))
    elif fact_kind == "mcp":
        monkeypatch.setenv("DEBUG_API_KEY", "sk-host-value")
        root = model_root("react", api_key_env="DEBUG_API_KEY")
        root.nodes[0].inputs["tools"] = ["selected__remote"]
        db.add(
            debug.McpServerConfig(
                name="selected", transport="http", url="https://example.org/mcp", enabled=valid, content_hash="h"
            )
        )
    elif not valid:
        root.nodes[0].config["code"] = ""
    seed(db, root)
    if transaction_kind == "explicit":
        db.begin()
    elif transaction_kind == "nested":
        db.begin_nested()
    asset = db.get(WorkflowDefinitionAsset, root.workflow_id)
    assert asset is not None
    asset.name = "pending edit"
    connection = db.connection()
    outer = db.get_transaction()
    nested = db.get_nested_transaction()
    physical_outer = connection.get_transaction()
    physical_nested = connection.get_nested_transaction()
    sql: list[str] = []
    event.listen(db.get_bind(), "before_cursor_execute", lambda _c, _cur, s, _p, _ctx, _many: sql.append(s))

    def forbidden(*_a: Any, **_kw: Any) -> None:
        pytest.fail("readonly reader altered caller transaction, connection or pending objects")

    for owner, names in [
        (db, ["flush", "commit", "rollback", "close", "expire", "expire_all", "refresh"]),
        (connection, ["commit", "rollback", "close", "begin", "begin_nested"]),
        (type(physical_outer) if physical_outer is not None else None, ["commit", "rollback", "close"]),
        (type(physical_nested) if physical_nested is not None else None, ["commit", "rollback", "close"]),
    ]:
        if owner is not None:
            for name in names:
                monkeypatch.setattr(owner, name, forbidden)
    prepared, report = assemble(db, root)
    assert (prepared is not None) is valid and report.ok is valid
    assert db.get_transaction() is outer and db.get_nested_transaction() is nested
    assert connection.get_transaction() is physical_outer and connection.get_nested_transaction() is physical_nested
    assert not connection.closed and physical_outer is not None and physical_outer.is_active
    assert asset in db.dirty and asset.name == "pending edit"
    assert db.get(WorkflowDefinitionAsset, root.workflow_id) is asset
    assert sql and all(statement.lstrip().startswith("SELECT") for statement in sql)


@pytest.mark.parametrize("transaction_kind", ["implicit", "nested"])
def test_postgresql_existing_fact_transaction_failure_does_not_restart_caller(
    db: Session, monkeypatch: pytest.MonkeyPatch, transaction_kind: str
) -> None:
    """A PostgreSQL isolation setup refusal leaves the existing transaction intact."""
    root = debug_definition()
    seed(db, root)
    if transaction_kind == "nested":
        db.begin_nested()
    asset = db.get(WorkflowDefinitionAsset, root.workflow_id)
    assert asset is not None
    asset.name = "pending edit"
    connection = db.connection()
    outer = db.get_transaction()
    nested = db.get_nested_transaction()
    observed: list[str] = []

    class Dialect:
        name = "postgresql"

    class Bind:
        dialect = Dialect()

    class Caller:
        no_autoflush = db.no_autoflush

        def get_bind(self) -> Bind:
            return Bind()

        def connection(self) -> Any:
            return connection

    def refused(statement: Any, *_a: Any, **_kw: Any) -> None:
        observed.append(str(statement))
        raise RuntimeError("isolation cannot change after prior SELECT")

    def forbidden(*_a: Any, **_kw: Any) -> None:
        pytest.fail("failed readonly setup restarted or ended caller transaction")

    monkeypatch.setattr(connection, "execute", refused)
    for owner, names in [
        (db, ["flush", "commit", "rollback", "close", "expire_all"]),
        (connection, ["commit", "rollback", "close", "begin", "begin_nested"]),
    ]:
        for name in names:
            monkeypatch.setattr(owner, name, forbidden)
    with pytest.raises(RuntimeError, match="isolation cannot change"):
        assemble(Caller(), root)  # pyright: ignore[reportArgumentType]
    assert observed == ["SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"]
    assert db.get_transaction() is outer and db.get_nested_transaction() is nested
    assert asset in db.dirty and asset.name == "pending edit" and not connection.closed

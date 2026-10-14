"""Actual HTTP → read-only facts → formal Runnable/child graph product acceptance."""

# ruff: noqa: F811 — pytest injects fixtures imported into this test module.
import hashlib
import copy
import json
import os
import socket
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from sqlmodel import Session
from rich.console import Console

from app.api.v1.auth import get_current_user
from app.core.limiter import limiter
from app.core.cache import InMemoryCacheService, ValkeyCacheService
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from app.models.provider import Provider, ModelConfig
from app.workflow.nodes import python_node
from tests.unit.workflow.test_node_debug_lifecycle import (
    test_asgi_disconnect_completes_once_and_releases as lifecycle_recipe,
)
from app.models.user import User
from app.schemas.workflow_debug import DebugPrepareRequest
from app.services.workflow.db_run_recorder import DbRunRecorder
from app.workflow import api, store
from app.workflow.dsl import Edge, FieldDef, FieldType, Node, WorkflowDefinition
from app.workflow.ports import NodeDeps
from app.workflow._audit import _RUN_CONTEXT
from langchain_core.tools import StructuredTool
from tests.unit.workflow.test_single_node_execution import ToolChat, SearchArgs
from app.workflow.registry import WorkflowRegistry
from tests.integration.workflow.p6_debug_pg_fixtures import DebugDatabase, debug_database as debug_database
from tests.unit.workflow.p4_fixtures import caller, leaf
from tests.unit.workflow.p6_debug_fixtures import debug_body, debug_definition
from tests.unit.workflow.test_node_debug_preparation import seed
from tests.unit.workflow.test_p6_debug_exploration import SDK, offline_sdk as offline_sdk

pytestmark = pytest.mark.integration
GOLDEN = Path(__file__).resolve().parents[3] / "agent-web/tests/fixtures/workflow-node-debug.json"


def normalized_result(result: dict[str, Any]) -> dict[str, Any]:
    """Compare the complete envelope while preserving random-ID linkage."""
    dynamic_ids: dict[str, str] = {}
    identity_paths = {
        ("data", "run_id"),
        *(("data", "runs", "*", key) for key in ("run_id", "root_run_id", "parent_run_id")),
        *(("data", "nodes", "*", key) for key in ("run_id", "execution_id", "sub_run_id")),
        *(("data", "nodes", "*", "meta", key) for key in ("trace_id", "span_id", "parent_span_id")),
    }
    timing_paths = {
        ("data", "duration_ms"),
        ("data", "runs", "*", "duration_ms"),
        ("data", "nodes", "*", "duration_ms"),
    }

    def normalize(value: Any, path: tuple[str, ...] = ()) -> Any:
        if path in identity_paths and isinstance(value, str):
            return dynamic_ids.setdefault(value, f"@identity_{len(dynamic_ids)}")
        if path in timing_paths and isinstance(value, (int, float)):
            return "@elapsed"
        if isinstance(value, dict):
            return {name: normalize(item, (*path, name)) for name, item in value.items()}
        if isinstance(value, list):
            return [normalize(item, (*path, "*")) for item in value]
        return value

    return normalize(result)


@pytest.mark.unit
def test_golden_normalization_detects_deterministic_mutation() -> None:
    """A frontend-consumed failure detail is part of the golden contract."""
    original = json.loads(GOLDEN.read_text())["failed"]["result"]
    mutated = copy.deepcopy(original)
    mutated["data"]["failure_reason"] = "different_reason"
    assert normalized_result(mutated) != normalized_result(original)


@pytest.mark.unit
def test_golden_normalization_detects_broken_run_linkage() -> None:
    """A node linked to another run cannot normalize to the same envelope."""
    original = json.loads(GOLDEN.read_text())["success"]["result"]
    mutated = copy.deepcopy(original)
    mutated["data"]["nodes"][0]["run_id"] = "f" * 32
    assert normalized_result(mutated) != normalized_result(original)


@pytest.mark.unit
def test_golden_normalization_keeps_business_identifiers() -> None:
    """A user output named run_id is a deterministic value, not a debug identity."""
    original = json.loads(GOLDEN.read_text())["success"]["result"]
    mutated = copy.deepcopy(original)
    original["data"]["outputs"]["run_id"] = "first"
    mutated["data"]["outputs"]["run_id"] = "second"
    assert normalized_result(mutated) != normalized_result(original)


@pytest.fixture()
def product_client(debug_database: DebugDatabase, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:  # noqa: F811 — imported pytest fixture
    """Real routing/DI clone, schema-bound owning Session and existing sandbox."""
    app = FastAPI()
    app.state.workflow_registry = WorkflowRegistry(deps=NodeDeps())
    app.state.workflow_registry.register_workflow(leaf("formal_sentinel"))
    initial_registry = registry_snapshot(app.state.workflow_registry)
    app.state.limiter = limiter
    app.state.sessions = []
    app.state.calls = []
    app.state.fact_sessions = {}
    app.state.original_mirror_write = store._atomic_write
    original_assemble = api._assemble_debug_request

    def observed_assemble(session_factory: Any, *args: Any, **kwargs: Any) -> Any:
        owned = []

        def tracked() -> Session:
            session = session_factory()
            owned.append(session)
            return session

        result = original_assemble(tracked, *args, **kwargs)
        if result[1] is not None:
            app.state.fact_sessions[result[1].run_ctx.run_id] = owned
            assert all(not session.in_transaction() for session in owned)
        return result

    monkeypatch.setattr(api, "_assemble_debug_request", observed_assemble)
    app.state.port_calls = []
    app.include_router(api.router)

    def session_factory() -> Session:
        session = Session(debug_database.engine)
        app.state.sessions.append(session)
        return session

    async def factory() -> Any:
        return session_factory

    async def user() -> User:
        return User(username="debug_admin", email="debug@example.test", hashed_password="")

    def forbidden(*_args: Any, **_kwargs: Any) -> None:
        app.state.port_calls.append("persistent_write")
        raise AssertionError("debug touched a persistent write port")

    for name in ("start_run", "finish_run", "start_node", "finish_node"):
        monkeypatch.setattr(DbRunRecorder, name, forbidden)
    for cls, names in [
        (InMemoryCacheService, ("set", "delete", "rpush", "hset", "expire", "_stream_transaction")),
        (ValkeyCacheService, ("set", "delete", "rpush", "hset", "expire", "_stream_transaction")),
        (PostgresSaver, ("put", "put_writes", "setup")),
        (AsyncPostgresSaver, ("aput", "aput_writes", "setup")),
    ]:
        for name in names:
            monkeypatch.setattr(cls, name, forbidden)
    for name in ("register_workflow", "register_uncompiled", "delete_workflow", "execute_workflow"):
        monkeypatch.setattr(app.state.workflow_registry, name, forbidden)
    monkeypatch.setattr(api, "_refresh_current_definition", forbidden)
    monkeypatch.setattr(store, "_atomic_write", forbidden)
    monkeypatch.setattr(limiter, "enabled", False)
    app.dependency_overrides[get_current_user] = user
    app.dependency_overrides[api.get_node_debug_session_factory] = factory
    with TestClient(app) as client:
        yield client
    assert not app.state.port_calls
    assert registry_snapshot(app.state.workflow_registry) == initial_registry
    assert all(not session.in_transaction() for session in app.state.sessions)
    assert debug_database.checked_out == 0


def registry_snapshot(registry: WorkflowRegistry) -> tuple:
    """Compare every formal registry dictionary and compiled object identity."""
    return (
        {k: v.model_dump(mode="json") for k, v in registry._definitions.items()},
        {k: v.model_dump(mode="json") for k, v in registry._registered_versions.items()},
        {k: (v[0].model_dump(mode="json"), id(v[1]), v[2]) for k, v in registry._compiled.items()},
        dict(registry._registered_default_edges),
        dict(registry._default_edges),
    )


def prepare(client: TestClient, definition: WorkflowDefinition, key: str | None = None) -> tuple[str, dict]:
    """Use the real endpoint and retain original draft separately from its normalized response."""
    url = f"/workflows/{definition.workflow_id}/nodes/{key or definition.entry_point}/debug"
    request = DebugPrepareRequest(definition=definition).model_dump(mode="json")
    before = registry_snapshot(client.app.state.workflow_registry)
    response = client.post(url + "/prepare", json=request)
    assert registry_snapshot(client.app.state.workflow_registry) == before
    assert response.status_code == 200, response.text
    return url, response.json()


def execute(client: TestClient, url: str, prepared: dict, **extra: Any) -> Any:
    """Execute the prepared payload through the actual endpoint."""
    data = prepared["data"]
    before = registry_snapshot(client.app.state.workflow_registry)
    response = client.post(
        url, json={"definition": data["definition"], "definition_hash": data["definition_hash"], **extra}
    )
    assert registry_snapshot(client.app.state.workflow_registry) == before
    return response


def assert_readonly(database: DebugDatabase, before: dict[str, str], *, transaction: bool = True) -> None:
    """Observe both unchanged table bytes and absence of attempted DML/DDL."""
    after = database.digest()
    assert after == before
    assert not [entry for entry in database.statements if entry[0] not in {"SELECT", "SET", "PRAGMA"}]
    if database.schema and transaction:
        assert database.transactions and set(database.transactions) == {("repeatable read", "on")}
    Console().print(
        {
            "zero_write_proof": database.schema,
            "tables": sorted(before),
            "before_sha256": hashlib.sha256(json.dumps(before, sort_keys=True).encode()).hexdigest(),
            "after_sha256": hashlib.sha256(json.dumps(after, sort_keys=True).encode()).hexdigest(),
            "sql_attempts": sorted(set(database.statements)),
            "transaction_observations": sorted(set(database.transactions)),
            "checked_out": database.checked_out,
        }
    )


@pytest.mark.parametrize("case", ["success", "failed", "incomplete"])
def test_debug_route_writes_no_workflow_tables_and_emits_goldens(
    product_client: TestClient,
    debug_database: DebugDatabase,  # noqa: F811 — imported pytest fixture
    monkeypatch: pytest.MonkeyPatch,
    case: str,  # noqa: F811 — imported pytest fixture
) -> None:
    """Golden outputs are produced by backend routing, real SQL and real Python sandbox."""
    definition = debug_definition({"ref": ["input", "sample"]}, fields=[FieldDef(key="sample", type=FieldType.str)])
    if case == "failed":
        definition.nodes[0].config["code"] = 'def main(value):\n    raise ValueError("sample failure")'
    if case == "incomplete":
        monkeypatch.setattr(api.settings, "WORKFLOW_NODE_DEBUG_MAX_PROCESS_BYTES", 1)
    definition.nodes[0].config["sandboxed"] = False
    original = DebugPrepareRequest(definition=definition).model_dump(mode="json")["definition"]
    with Session(debug_database.engine) as session:
        seed(session, definition)
    before = debug_database.digest()
    registry = product_client.app.state.workflow_registry
    registry_before = (dict(registry._definitions), dict(registry._compiled))
    debug_database.statements.clear()
    url, prepared = prepare(product_client, definition)
    assert prepared["data"]["definition"]["nodes"][0]["config"]["sandboxed"] is True
    assert definition.nodes[0].config["sandboxed"] is False
    bindings = [{"path": ["input", "sample"], "value": "${literal.not_evaluated} 中文"}]
    response = execute(product_client, url, prepared, bindings=bindings)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["data"]["status"] == ("failed" if case == "failed" else "success")
    if case != "failed":
        assert result["data"]["outputs"] == {"value": bindings[0]["value"]}
    assert result["data"]["process_incomplete"] is (case == "incomplete")
    assert_readonly(debug_database, before)
    assert (dict(registry._definitions), dict(registry._compiled)) == registry_before
    assert debug_database.checked_out == 0
    if os.environ.get("P6_WRITE_GOLDENS") == "1":
        document = json.loads(GOLDEN.read_text()) if GOLDEN.exists() else {}
        document[case] = {"original_definition": original, "prepare": prepared, "bindings": bindings, "result": result}
        GOLDEN.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n")
    else:
        document = json.loads(GOLDEN.read_text())[case]
        assert document["original_definition"] == original
        assert document["prepare"] == prepared
        assert normalized_result(document["result"]) == normalized_result(result)


@pytest.mark.parametrize(
    "failure", ["root_missing", "version_missing", "key_missing", "loop", "invalid_binding", "hash"]
)
def test_prepare_and_execute_rejections_are_readonly(
    product_client: TestClient,
    debug_database: DebugDatabase,  # noqa: F811 — imported pytest fixture
    failure: str,  # noqa: F811 — imported pytest fixture
) -> None:
    """No run/SQL write is created even when preparation or renewed execute checks fail."""
    definition = debug_body("x") if failure == "loop" else debug_definition()
    if failure != "root_missing":
        with Session(debug_database.engine) as session:
            seed(session, definition)
    if failure == "version_missing":
        definition.version = 99
    before = debug_database.digest()
    debug_database.statements.clear()
    url = f"/workflows/{definition.workflow_id}/nodes/{'missing' if failure == 'key_missing' else definition.entry_point}/debug"
    if failure in {"invalid_binding", "hash"}:
        _, prepared = prepare(product_client, definition)
        body = {"definition": prepared["data"]["definition"], "definition_hash": prepared["data"]["definition_hash"]}
        if failure == "hash":
            body["definition_hash"] = "0" * 64
        else:
            body["bindings"] = [{"path": ["config", "forbidden"], "value": "x"}]
        response = product_client.post(url, json=body)
    else:
        response = product_client.post(
            url + "/prepare", json=DebugPrepareRequest(definition=definition).model_dump(mode="json")
        )
    assert response.status_code == (404 if failure in {"root_missing", "key_missing"} else 422), response.text
    assert_readonly(debug_database, before)
    workers = getattr(product_client.app.state, "node_debug_workers", None)
    assert workers is None or not workers._active


@pytest.mark.parametrize("parallel", [False, True])
def test_selected_child_graph_loop_preserves_pin_and_activation_identity(
    product_client: TestClient,
    debug_database: DebugDatabase,  # noqa: F811 — imported pytest fixture
    parallel: bool,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """The selected child uses an actual compiled serial/Send loop, not a runner stub."""
    child = debug_body({"ref": ["sys", "iteration_item"]})
    child.workflow_id = "child"
    child.nodes[0].config.update(items=["一", "二"], parallel=parallel)
    child.outputs = [FieldDef(key="collected", type=FieldType.list)]
    child.nodes.append(
        Node(
            key="result",
            type="output",
            inputs={"collected": {"ref": ["nodes", child.entry_point, "outputs", "collected"]}},
        )
    )
    child.edges = [Edge(source=child.entry_point, target="result"), Edge(source="result", target="END")]
    root = caller("parent", pin=None)
    root.nodes[0].outputs = child.outputs
    with Session(debug_database.engine) as session:
        seed(session, child, root)
    url, prepared = prepare(product_client, root)
    assert prepared["data"]["definition"]["nodes"][0]["config"]["version"] == 1
    child2 = child.model_copy(deep=True)
    child2.nodes[0].config["items"] = ["new"]
    # A separate real administrative PUT is allowed to persist/publish/mirror.
    # Debug's process registry and write-port traps remain installed.
    admin = FastAPI()
    admin.state.workflow_registry = WorkflowRegistry(deps=NodeDeps())
    admin.state.limiter = limiter
    admin.include_router(api.router)
    admin.dependency_overrides.update(product_client.app.dependency_overrides)

    def save_session() -> Iterator[Session]:
        with Session(debug_database.engine) as session:
            yield session

    admin.dependency_overrides[api.get_db_session] = save_session
    with monkeypatch.context() as patch:
        patch.setattr(store, "_atomic_write", product_client.app.state.original_mirror_write)
        patch.setattr(store, "user_workflow_dir", lambda: tmp_path)
        with TestClient(admin) as save_client:
            saved = save_client.put("/workflows/child", json=child2.model_dump(mode="json"))
        assert saved.status_code == 200, saved.text
        assert saved.json()["data"]["version"] == 2
        assert (tmp_path / "child.yaml").exists()
    _, newly_prepared = prepare(product_client, root)
    assert newly_prepared["data"]["definition"]["nodes"][0]["config"]["version"] == 2
    before = debug_database.digest()
    debug_database.statements.clear()
    response = execute(product_client, url, prepared)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["status"] == "success", data
    assert [v["outputs"]["emit"]["value"] for v in data["outputs"]["collected"]] == ["一", "二"]
    emitted = [n for n in data["nodes"] if n["node_key"] == "emit"]
    assert {n["iteration_index"] for n in emitted} == {0, 1}
    assert len({n["execution_id"] for n in emitted}) == 2
    child_run = next(r for r in data["runs"] if r["workflow_id"] == "child")
    assert child_run["base_version"] == 1 and child_run["parent_run_id"] == data["run_id"]
    assert_readonly(debug_database, before)


def test_real_sdk_overlapping_route_roots_release_readers_before_model(
    product_client: TestClient,
    debug_database: DebugDatabase,  # noqa: F811 — imported pytest fixture
    offline_sdk: SDK,  # noqa: F811 — imported pytest fixture
) -> None:
    """Two HTTP workers keep actual SDK spans/roots isolated while no DB handle is held."""
    barrier = Barrier(2)
    calls = []

    def factory(*_args: Any) -> FakeListChatModel:
        context = _RUN_CONTEXT.get()
        assert context is not None
        owned = product_client.app.state.fact_sessions[context.run_id]
        assert owned and all(not session.in_transaction() for session in owned)
        barrier.wait(timeout=10)
        assert debug_database.checked_out == 0
        assert all(not s.in_transaction() for s in product_client.app.state.sessions)
        calls.append("model")
        return FakeListChatModel(responses=["offline route reply"])

    definition = debug_definition()
    definition.nodes = [
        Node(
            key="emit",
            type="llm",
            config={"provider_ref": "offline/chat"},
            inputs={"system_prompt": "test", "user_prompt": "hello"},
        )
    ]
    with Session(debug_database.engine) as session:
        seed(session, definition)
    with Session(debug_database.engine) as session:
        provider = Provider(name="offline", type="OPENAI", auth_config={"api_key": "unused"})
        session.add(provider)
        session.flush()
        session.add(ModelConfig(provider_id=provider.id, name="chat", model_id="fake"))
        session.commit()
    product_client.app.state.workflow_registry._deps = NodeDeps(
        chat_model_factory=factory, callbacks=[offline_sdk.handler]
    )
    url, prepared = prepare(product_client, definition)
    before = debug_database.digest()
    debug_database.statements.clear()
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(execute, product_client, url, prepared) for _ in range(2)]
        responses = [future.result(timeout=20) for future in futures]
    results = [response.json()["data"] for response in responses]
    assert len(calls) == 2
    assert all(data["status"] == "success" for data in results), results
    assert len({data["run_id"] for data in results}) == 2
    offline_sdk.provider.force_flush()
    spans = offline_sdk.exporter.get_finished_spans()
    assert spans and len({s.context.trace_id for s in spans}) >= 2
    assert all(data["nodes"][0]["status"] == "success" for data in results)
    assert_readonly(debug_database, before)


@pytest.fixture()
def anyio_backend() -> str:
    """Use the production asyncio worker semantics."""
    return "asyncio"


@pytest.mark.anyio
@pytest.mark.parametrize("failed", [False, True])
@pytest.mark.parametrize("cancel_request", [False, True])
async def test_pg_disconnect_finishes_once_without_writes(
    product_client: TestClient,
    debug_database: DebugDatabase,  # noqa: F811 — imported pytest fixture
    monkeypatch: pytest.MonkeyPatch,
    failed: bool,
    cancel_request: bool,
) -> None:
    """Reuse real ASGI loss/cancel recipe with actual PostgreSQL owning sessions."""
    with Session(debug_database.engine) as session:
        seed(session, debug_definition())
    before = debug_database.digest()
    debug_database.statements.clear()
    await lifecycle_recipe(product_client, monkeypatch, failed, cancel_request)
    assert_readonly(debug_database, before)


def test_pg_soft_timeout_releases_worker_without_writes(
    product_client: TestClient,
    debug_database: DebugDatabase,  # noqa: F811 — imported pytest fixture
    monkeypatch: pytest.MonkeyPatch,  # noqa: F811 — imported pytest fixture
) -> None:
    """Soft timeout waits for actual synchronous completion and reports failed/TIMEOUT."""
    definition = debug_definition()
    definition.features.timeout = 1
    with Session(debug_database.engine) as session:
        seed(session, definition)
    calls = []

    def slow(*_args: Any, **_kwargs: Any) -> dict:
        assert debug_database.checked_out == 0
        calls.append("start")
        time.sleep(1.02)
        calls.append("finish")
        return {"value": "late"}

    monkeypatch.setattr(python_node, "run_sandboxed", slow)
    before = debug_database.digest()
    debug_database.statements.clear()
    url, prepared = prepare(product_client, definition)
    response = execute(product_client, url, prepared)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "failed" and data["failure_reason"] == "TIMEOUT"
    assert calls == ["start", "finish"] and data["duration_ms"] >= 1000
    assert not product_client.app.state.node_debug_workers._active
    assert_readonly(debug_database, before)


@pytest.mark.parametrize("case", ["body", "http", "ssrf", "sandbox", "capacity", "neighbors"])
def test_pg_formal_body_http_and_safety_admission(
    product_client: TestClient,
    debug_database: DebugDatabase,  # noqa: F811 — imported pytest fixture
    monkeypatch: pytest.MonkeyPatch,
    case: str,  # noqa: F811 — imported pytest fixture
) -> None:
    """Real route dispatch preserves body identity and formal safety before execution."""
    definition = debug_body({"ref": ["sys", "iteration_item"]}) if case == "body" else debug_definition()
    key = "emit"
    if case in {"http", "ssrf"}:
        definition.nodes = [
            Node(
                key=key,
                type="http",
                inputs={"url": "http://127.0.0.1/private" if case == "ssrf" else "https://example.invalid/test"},
                config={
                    "mock_enabled": case == "http",
                    "mock_responses": {"POST https://example.invalid/test": '{"offline": true}'},
                },
            )
        ]
    if case == "ssrf":
        definition.features.allow_private_networks = False

        def offline_resolve(host: str, port: None, family: int, kind: int) -> list:
            assert (host, port, family, kind) == ("127.0.0.1", None, socket.AF_UNSPEC, socket.SOCK_STREAM)
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))]

        monkeypatch.setattr("app.workflow.security.socket.getaddrinfo", offline_resolve)
    if case == "neighbors":
        definition.nodes = [
            Node(key="before", type="python", config={"code": "invalid"}),
            *definition.nodes,
            Node(key="after", type="future_plugin"),
        ]
        definition.entry_point = "before"
        definition.edges = [Edge(source="before", target="emit"), Edge(source="emit", target="after")]
    if case == "sandbox":
        definition.nodes[0].config = {
            "code": 'import socket\ndef main(value):\n    return {"value": value}',
            "sandboxed": False,
        }
    with Session(debug_database.engine) as session:
        seed(session, definition)
    before = debug_database.digest()
    debug_database.statements.clear()
    url = f"/workflows/{definition.workflow_id}/nodes/{key}/debug"
    if case == "capacity":
        monkeypatch.setattr(api.settings, "WORKFLOW_NODE_DEBUG_MAX_REQUEST_BYTES", 10)
    response = product_client.post(
        url + "/prepare", json=DebugPrepareRequest(definition=definition).model_dump(mode="json")
    )
    if case in {"ssrf", "sandbox", "capacity"}:
        assert response.status_code == (413 if case == "capacity" else 422), response.text
    else:
        assert response.status_code == 200, response.text
        extra = {"context": {"iteration_index": 7, "iteration_item": "${literal.value}"}} if case == "body" else {}
        result = execute(product_client, url, response.json(), **extra)
        assert result.status_code == 200, result.text
        data = result.json()["data"]
        assert data["status"] == "success", data
        assert len(data["nodes"]) == 1
        if case == "body":
            assert data["nodes"][0]["iteration_index"] == 7
            assert data["outputs"] == {"value": "${literal.value}"}
    if case == "capacity":
        assert debug_database.statements == []
    assert_readonly(debug_database, before, transaction=case != "capacity")


class ProductToolChat(ToolChat):
    """Fake only generation; the real React agent and StructuredTool dispatch remain."""

    def _generate(self, *args: Any, **kwargs: Any) -> Any:
        result = super()._generate(*args, **kwargs)
        for call in result.generations[0].message.tool_calls:
            call["name"] = "ask_human"
        return result


def test_pg_formal_react_uses_offline_tool_and_preserves_ports(
    product_client: TestClient,
    debug_database: DebugDatabase,  # noqa: F811 — imported pytest fixture
    offline_sdk: SDK,  # noqa: F811 — imported pytest fixture
) -> None:
    """Provider facts remain real; generation and tool effect are explicitly offline."""
    definition = debug_definition()
    definition.nodes = [
        Node(
            key="emit",
            type="react",
            config={"provider_ref": "offline/chat", "max_iterations": 3},
            inputs={"user_prompt": "hello", "tools": ["ask_human"]},
        )
    ]
    with Session(debug_database.engine) as session:
        seed(session, definition)
        provider = Provider(name="offline", type="OPENAI", auth_config={"api_key": "unused"})
        session.add(provider)
        session.flush()
        session.add(ModelConfig(provider_id=provider.id, name="chat", model_id="fake"))
        session.commit()
    calls = []
    tool = StructuredTool.from_function(
        lambda query: calls.append(query) or "found",
        name="ask_human",
        description="Offline tool",
        args_schema=SearchArgs,
    )
    product_client.app.state.workflow_registry._deps = NodeDeps(
        chat_model_factory=lambda *_: ProductToolChat(),
        tool_resolver=lambda *_: [tool],
        callbacks=[offline_sdk.handler],
    )
    before = debug_database.digest()
    debug_database.statements.clear()
    url, prepared = prepare(product_client, definition)
    response = execute(product_client, url, prepared)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["status"] == "success" and data["outputs"]["result"] == "final answer", data
    assert calls == ["query"] and len(data["nodes"]) == 1
    offline_sdk.provider.force_flush()
    assert offline_sdk.exporter.get_finished_spans()
    assert_readonly(debug_database, before)

"""DB-only startup/refresh without constructing nodes or reading YAML mirrors."""

import asyncio
import importlib
import threading
from collections.abc import Generator
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.exc import OperationalError
from sqlmodel import Session, SQLModel, create_engine
from sqlalchemy.pool import StaticPool

from langchain_core.messages import HumanMessage

from app.core import observability
from app.models.workflow_definition import WorkflowDefinitionAsset
from app.services.agents.chatflow_graph import build_chatflow_graph
from app.workflow import cli, dsl
from tests.unit.workflow.test_graph_builder import make_definition
from app.services.agents import workflow_bridge as bridge
from app.workflow import store
from app.workflow.graph_builder import GraphBuilder
from app.workflow.nodes.factory import _NODE_REGISTRY
from tests.unit.workflow.semantic_plugins import register_semantic_plugins
from app.workflow.registry import WorkflowRegistry
from tests.unit.workflow.test_store import _make_definition

pytestmark = pytest.mark.unit


@pytest.fixture()
def database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[Session]:
    """Independent disposable database and mirrors with deterministic disposal."""
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(store, "user_workflow_dir", lambda: tmp_path)
    try:
        with Session(engine) as session:
            yield session
    finally:
        engine.dispose()


def test_bootstrap_uses_only_db_and_never_compiles_unknown_plugin(database: Session, tmp_path: Path) -> None:
    """Unknown plugin drafts survive startup; missing/orphan/corrupt mirrors are irrelevant."""
    definition = _make_definition()
    definition.nodes[0].type = "not_installed_plugin"
    register_semantic_plugins("not_installed_plugin")
    store.save_definition(definition, session=database)
    del _NODE_REGISTRY["not_installed_plugin"]
    (tmp_path / "test_wf.yaml").unlink()
    (tmp_path / "orphan.yaml").write_text("invalid YAML: [", encoding="utf-8")
    registry = WorkflowRegistry()
    with patch.object(GraphBuilder, "build_graph", side_effect=AssertionError("startup compiled")):
        loaded = bridge._load_current_definitions(database, registry)
    assert [item.workflow_id for item in loaded] == ["test_wf"]
    assert registry.list_workflows() == ["test_wf"]
    assert registry.get_workflow_definition("test_wf").nodes[0].type == "not_installed_plugin"
    assert registry.get_node_by_name("test_wf", definition.nodes[0].key) is None


def test_bootstrap_isolates_corrupt_rows_without_mirror_fallback(
    database: Session, caplog: pytest.LogCaptureFixture
) -> None:
    """A healthy definition stays available; a corrupt DB row has an identified diagnostic."""
    store.save_definition(_make_definition(), session=database)
    healthy = _make_definition().model_copy(update={"workflow_id": "healthy"})
    store.save_definition(healthy, session=database)
    row = database.get(WorkflowDefinitionAsset, "test_wf")
    row.nodes.clear()
    database.commit()
    registry = WorkflowRegistry()
    loaded = bridge._load_current_definitions(database, registry)
    assert [item.workflow_id for item in loaded] == ["healthy"]
    assert registry.list_workflows() == ["healthy"]
    assert "workflow_definition_invalid" in caplog.text
    assert "test_wf" in caplog.text


def test_bootstrap_does_not_hide_database_outage(database: Session) -> None:
    """An unavailable database cannot masquerade as an empty healthy registry."""
    with patch.object(database, "exec", side_effect=OperationalError("select", {}, Exception("offline"))):
        with pytest.raises(OperationalError):
            bridge._load_current_definitions(database, WorkflowRegistry())


async def _assert_main_lifespan_bootstraps_db_in_worker_without_import_time_compilation(
    database: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The actual composition root loads only DB definitions, outside the event loop."""
    store.save_definition(_make_definition(), session=database)
    database.commit()
    monkeypatch.setattr(observability, "langfuse_init", lambda: None)
    monkeypatch.setattr(bridge, "_REGISTRY", None)
    with patch.object(cli, "build_registry", side_effect=AssertionError("server loaded YAML")):
        main = importlib.import_module("app.main")
    monkeypatch.setattr(bridge.database_service, "engine", database.get_bind())
    for service, method in (
        (main.cache_service, "initialize"),
        (main.cache_service, "close"),
        (main.memory_service, "initialize"),
        (main, "ensure_default_agent_app"),
        (main, "get_mcp_tools"),
        (main, "ensure_all_agent_workspaces"),
        (main, "shutdown_mcp_clients"),
        (main, "get_shared_connection_pool"),
    ):
        monkeypatch.setattr(service, method, AsyncMock(return_value=None))
    event_loop_thread = threading.get_ident()
    original = bridge._load_current_definitions

    def load(session: Session, registry: WorkflowRegistry, stop_requested: object) -> list[dsl.WorkflowDefinition]:
        assert threading.get_ident() != event_loop_thread
        return original(session, registry)

    monkeypatch.setattr(bridge, "_load_current_definitions", load)
    with patch.object(GraphBuilder, "build_graph", side_effect=AssertionError("startup compiled")):
        async with main.lifespan(main.app):
            with pytest.raises(bridge.WorkflowUnavailableError):
                bridge.require_workflow_ready()
            workflow_task = next(task for task in main.app.state.warmups.tasks if task.get_name() == "warmup-workflow")
            await asyncio.wait_for(workflow_task, timeout=2)
            assert bridge.get_workflow_registry() is main.app.state.workflow_registry
            assert bridge.get_workflow_registry().list_workflows() == ["test_wf"]
    with pytest.raises(bridge.WorkflowUnavailableError):
        bridge.get_workflow_registry()


def test_lifespan_joins_timed_out_workflow_worker_without_publishing(monkeypatch: pytest.MonkeyPatch) -> None:
    """A private partial registry stays unavailable, and shutdown joins its database worker."""
    main = importlib.import_module("app.main")
    entered, release, exited = threading.Event(), threading.Event(), threading.Event()

    def load(registry: WorkflowRegistry, *args: object) -> None:
        registry.register_uncompiled(_make_definition())
        entered.set()
        assert release.wait(2)
        exited.set()

    monkeypatch.setattr(main, "initialize_host_workflows", load)
    monkeypatch.setattr(main.settings, "STARTUP_WARMUP_TIMEOUT", 0.05)
    monkeypatch.setattr(main, "_bootstrap_agent_workspaces", lambda: None)
    for service, method in (
        (main.cache_service, "initialize"),
        (main.cache_service, "close"),
        (main.memory_service, "initialize"),
        (main.memory_service, "close"),
        (main, "warmup_langfuse"),
        (main, "shutdown_langfuse_warmup"),
        (main, "warmup_mcp_tools"),
        (main, "shutdown_mcp_clients"),
        (main, "get_shared_connection_pool"),
    ):
        monkeypatch.setattr(service, method, AsyncMock(return_value=None))

    async def scenario() -> None:
        context = main.lifespan(main.app)
        await context.__aenter__()
        try:
            assert await asyncio.to_thread(entered.wait, 1)
            workflow_task = next(task for task in main.app.state.warmups.tasks if task.get_name() == "warmup-workflow")
            await asyncio.wait_for(workflow_task, 1)
            with pytest.raises(bridge.WorkflowUnavailableError):
                bridge.require_workflow_ready()
        finally:
            closing = asyncio.create_task(context.__aexit__(None, None, None))
            try:
                done, _ = await asyncio.wait({closing}, timeout=0.05)
                assert not done
            finally:
                release.set()
                await closing
        assert exited.is_set()
        assert main.app.state.workflow_registry is None

    asyncio.run(scenario())


async def _assert_real_chatflow_execution_refreshes_database_in_worker(
    database: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AgentApp reads the immutable published snapshot in a worker, despite newer drafts."""
    answer = dsl.FieldDef(key="answer", type=dsl.FieldType.str)
    definition = make_definition(inputs=[], outputs=[answer]).model_copy(update={"kind": "chat"})
    definition.nodes[0].inputs = {"answer": "pinned chatflow"}
    definition.nodes[0].outputs = [answer]
    store.save_definition(definition, session=database)
    published = store._publish_definition_committed(database, definition.workflow_id, None)
    registry = WorkflowRegistry()
    registry.register_uncompiled(definition)
    monkeypatch.setattr(bridge, "_REGISTRY", registry)
    monkeypatch.setattr(bridge.database_service, "engine", database.get_bind())
    graph = build_chatflow_graph("wf_test", None, workflow_version=published.version)
    definition.nodes[0].inputs["answer"] = "new draft"
    store.save_definition(definition, session=database)
    event_loop_thread = threading.get_ident()
    original = bridge._load_version_definition
    reads: list[int] = []

    def load_snapshot(session: Session, workflow_id: str, version: int) -> dsl.WorkflowDefinition:
        assert threading.get_ident() != event_loop_thread
        reads.append(version)
        return original(session, workflow_id, version)

    monkeypatch.setattr(bridge, "_load_version_definition", load_snapshot)
    result = await graph.ainvoke({"messages": [HumanMessage(content="hello")]})
    assert result["messages"][-1].content == "pinned chatflow"
    assert reads and set(reads) == {published.version}


def test_main_lifespan_bootstraps_db_in_worker(database: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    """Exercise startup and database outage behavior through the actual lifespan."""
    asyncio.run(_assert_main_lifespan_bootstraps_db_in_worker_without_import_time_compilation(database, monkeypatch))


def test_real_chatflow_refreshes_db_in_worker(database: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    """Exercise the actual chatflow wrapper against pinned DB content in its worker."""
    asyncio.run(_assert_real_chatflow_execution_refreshes_database_in_worker(database, monkeypatch))

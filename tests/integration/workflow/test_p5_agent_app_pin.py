"""P5 AgentApp pin publication uses the real PostgreSQL workflow ID lock."""

import asyncio
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from threading import Event
from time import perf_counter, sleep

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlmodel import Session

from app.models.agent_assets import AgentApp
from app.services.agents import agent_apps_service
from app.workflow import store
from app.workflow.dsl import WorkflowDefinition
from tests.integration.workflow.test_p4_reference_migration import migrate
from tests.integration.workflow.test_sync_api import _wait_for_advisory_wait
from tests.unit.workflow.p4_fixtures import leaf

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def pin_schema(pg_engine: Engine) -> Iterator[None]:
    """Apply only the pin migration after identity checks and restore the incoming schema."""
    with pg_engine.connect() as connection:
        incoming = connection.scalar(text("SELECT version_num FROM alembic_version"))
    assert incoming in {"v8d4b0f5c3e2", "w9e5c1a7f3d4"}
    if incoming == "v8d4b0f5c3e2":
        migrate(pg_engine, "upgrade", "w9e5c1a7f3d4")
    try:
        yield
    finally:
        if incoming == "v8d4b0f5c3e2":
            migrate(pg_engine, "downgrade", incoming)


def _chat() -> WorkflowDefinition:
    """Create a deterministic, fully publishable chat definition without LLMs."""
    definition = leaf("p5_app_pin")
    definition.kind = "chat"
    definition.nodes = [definition.nodes[0]]
    definition.edges = []
    definition.outputs[0].key = "answer"
    definition.nodes[0].outputs[0].key = "answer"
    definition.nodes[0].config["code"] = "def main():\n    return {'answer': 'same reply'}"
    return definition


@pytest.mark.parametrize("first", ["app", "workflow"])
@pytest.mark.parametrize("operation", ["put", "publish"])
def test_concurrent_app_pin_matches_lock_serial_order(
    pg_engine: Engine, mirror_dir: Path, first: str, operation: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Observe an actual advisory wait in both directions, then assert exact selected pin."""
    app_ids: list[int] = []
    try:
        with Session(pg_engine) as session:
            store.save_definition(_chat(), session=session)
            store._publish_definition_committed(session, "p5_app_pin", None)
            old = AgentApp(
                name=f"p5-old-{first}-{operation}", system_prompt="", engine="workflow", workflow_id="p5_app_pin"
            )
            new = AgentApp(
                name=f"p5-new-{first}-{operation}", system_prompt="", engine="workflow", workflow_id="p5_app_pin"
            )
            session.add_all([old, new])
            session.commit()
            app_ids = [old.id, new.id]
            asyncio.run(agent_apps_service.publish_agent_app(session, app_cfg=old, current_user_id=0))
            assert old.workflow_version == 2
            if operation == "publish":
                store.save_definition(_chat(), session=session)

        def run(which: str, session: Session) -> int:
            if which == "app":
                app = session.get(AgentApp, app_ids[1])
                assert app is not None
                result = asyncio.run(agent_apps_service.publish_agent_app(session, app_cfg=app, current_user_id=0))
                assert result.workflow_version is not None
                return result.workflow_version
            if operation == "put":
                store.save_definition(_chat(), session=session)
            else:
                store._publish_definition_committed(session, "p5_app_pin", None)
            return store.load_definition(session, "p5_app_pin").version

        def competing() -> int:
            with Session(pg_engine) as session:
                return run("workflow" if first == "app" else "app", session)

        if first == "workflow":
            with ThreadPoolExecutor(max_workers=1) as executor, Session(pg_engine) as holder:
                with store._workflow_lock(holder, "p5_app_pin"):
                    future = executor.submit(competing)
                    pid = holder.connection().execute(text("SELECT pg_backend_pid()")).scalar_one()
                    _wait_for_advisory_wait(pg_engine, pid)
                    run(first, holder)
                future.result(timeout=15)
        else:
            entered = Event()
            release = Event()
            holder_pid: list[int] = []
            original_lock = agent_apps_service._workflow_lock

            @contextmanager
            def pause_app_lock(session: Session, workflow_id: str) -> Iterator[None]:
                with original_lock(session, workflow_id):
                    holder_pid.append(session.connection().execute(text("SELECT pg_backend_pid()")).scalar_one())
                    entered.set()
                    assert release.wait(timeout=15)
                    yield

            monkeypatch.setattr(agent_apps_service, "_workflow_lock", pause_app_lock)
            with ThreadPoolExecutor(max_workers=2) as executor:

                def first_app() -> int:
                    with Session(pg_engine) as session:
                        return run("app", session)

                app_future = executor.submit(first_app)
                try:
                    assert entered.wait(timeout=15)
                    future = executor.submit(competing)
                    _wait_for_advisory_wait(pg_engine, holder_pid[0])
                finally:
                    release.set()
                app_future.result(timeout=15)
                future.result(timeout=15)
        with Session(pg_engine) as session:
            previous, current = (session.get(AgentApp, app_id) for app_id in app_ids)
            assert previous is not None and current is not None
            assert previous.workflow_version == 2
            assert current.workflow_version == (4 if first == "workflow" and operation == "publish" else 2)
    finally:
        with Session(pg_engine) as session:
            for app_id in app_ids:
                row = session.get(AgentApp, app_id)
                if row is not None:
                    session.delete(row)
            session.commit()


@pytest.mark.parametrize("delayed_call", ["connection", "rollback"])
def test_postgres_request_preflight_does_not_block_event_loop(
    pg_engine: Engine, mirror_dir: Path, monkeypatch: pytest.MonkeyPatch, delayed_call: str
) -> None:
    """A slow PostgreSQL probe or cleanup leaves unrelated coroutines responsive."""
    app_id: int | None = None
    try:
        with Session(pg_engine) as request_session:
            store.save_definition(_chat(), session=request_session)
            store._publish_definition_committed(request_session, "p5_app_pin", None)
            app = AgentApp(
                name=f"p5-probe-{delayed_call}", system_prompt="", engine="workflow", workflow_id="p5_app_pin"
            )
            request_session.add(app)
            request_session.commit()
            app_id = app.id
            app = request_session.get(AgentApp, app_id)
            assert app is not None and request_session.get_transaction() is not None
            original = getattr(request_session, delayed_call)

            def slow_call(*args: object, **kwargs: object) -> object:
                sleep(0.3)
                return original(*args, **kwargs)

            monkeypatch.setattr(request_session, delayed_call, slow_call)

            async def measure() -> tuple[float, AgentApp]:
                started = perf_counter()
                publication = asyncio.create_task(
                    agent_apps_service.publish_agent_app(request_session, app_cfg=app, current_user_id=0)
                )
                await asyncio.sleep(0.03)
                elapsed = perf_counter() - started
                return elapsed, await publication

            elapsed, published = asyncio.run(measure())
            assert elapsed < 0.15
            assert published.workflow_version == 2 and published.status == "published"
    finally:
        if app_id is not None:
            with Session(pg_engine) as cleanup:
                row = cleanup.get(AgentApp, app_id)
                if row is not None:
                    cleanup.delete(row)
                    cleanup.commit()


def test_pin_migration_preserves_existing_workflow_and_deepagents_apps(pg_engine: Engine) -> None:
    """Adding/removing only the pin leaves old App data intact and does not backfill."""
    ids = []
    try:
        with Session(pg_engine) as session:
            for engine in ("workflow", "deepagents"):
                row = AgentApp(
                    name=f"p5-migration-{engine}",
                    system_prompt="preserved",
                    engine=engine,
                    workflow_id="preserved-id" if engine == "workflow" else None,
                    status="published",
                    published_hash="preserved-hash",
                    version=19,
                )
                session.add(row)
                session.commit()
                ids.append(row.id)
        migrate(pg_engine, "downgrade", "v8d4b0f5c3e2")
        migrate(pg_engine, "upgrade", "w9e5c1a7f3d4")
        with Session(pg_engine) as session:
            for app_id in ids:
                row = session.get(AgentApp, app_id)
                assert row is not None and row.system_prompt == "preserved"
                assert row.published_hash == "preserved-hash" and row.version == 19
                assert row.workflow_version is None and row.status == "published"
                assert row.workflow_id == ("preserved-id" if row.engine == "workflow" else None)
    finally:
        with pg_engine.connect() as connection:
            revision = connection.scalar(text("SELECT version_num FROM alembic_version"))
        if revision == "v8d4b0f5c3e2":
            migrate(pg_engine, "upgrade", "w9e5c1a7f3d4")
        with Session(pg_engine) as session:
            for app_id in ids:
                row = session.get(AgentApp, app_id)
                if row is not None:
                    session.delete(row)
            session.commit()

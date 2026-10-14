"""Real PostgreSQL history reset, transaction boundaries, and isolated CLI acceptance."""

import hashlib
import importlib
import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any
from uuid import uuid4

import pytest
import yaml
from sqlalchemy import MetaData, Table, delete, event, func, text
from sqlalchemy.engine import Engine, make_url
from sqlmodel import Session, SQLModel, select

from app.models.agent_assets import AgentApp
from app.models.session import Session as ChatSession
from app.models.user import User
from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowNodeAsset, WorkflowVersionAsset
from app.models.workflow_run import WorkflowNodeRunAsset, WorkflowRun
from app.workflow import store
from tests.integration.workflow.test_workflow_timestamp_migration import (
    ROOT,
    isolated_engine as guarded_engine,  # noqa: F401 — imported fixture
    migrate,
)
from tests.unit.workflow.test_store import _make_definition

pytestmark = pytest.mark.integration


@pytest.fixture()
def isolated_engine(guarded_engine: Engine) -> Iterator[Engine]:  # noqa: F811 — imported fixture
    """Current-model reset tests temporarily apply P5 after the shared identity guard."""
    with guarded_engine.connect() as connection:
        incoming = connection.scalar(text("SELECT version_num FROM alembic_version"))
    assert incoming in {"v8d4b0f5c3e2", "w9e5c1a7f3d4"}
    if incoming != "w9e5c1a7f3d4":
        migrate(guarded_engine, "upgrade", "w9e5c1a7f3d4")
    try:
        yield guarded_engine
    finally:
        if incoming != "w9e5c1a7f3d4":
            migrate(guarded_engine, "downgrade", incoming)


@pytest.fixture()
def reset() -> ModuleType:
    """Fail behaviorally before the maintenance entrypoint exists."""
    if not (ROOT / "scripts/reset_workflow_history.py").exists():
        return ModuleType("missing_history_reset")
    return importlib.import_module("scripts.reset_workflow_history")


def count_rows(session: Session, model: type[SQLModel]) -> int:
    """Count through a real SQL aggregate."""
    return session.exec(select(func.count()).select_from(model)).one()


def database_state(engine: Engine) -> dict[str, list[dict[str, Any]]]:
    """Compare every persisted column in the bounded workflow and sentinel tables."""
    with engine.connect() as connection:
        return {
            table: [
                dict(row)
                for row in connection.execute(
                    select(Table(table, MetaData(), autoload_with=connection)).order_by(text("1"))
                ).mappings()
            ]
            for table in (
                "workflows",
                "workflow_nodes",
                "workflow_edges",
                "workflow_version",
                "workflow_runs",
                "workflow_node_runs",
                "user",
                "session",
                "agent_app",
            )
        }


def bind_reset_environment(reset: ModuleType, engine: Engine, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """Bind every CLI setting to the verified engine and check the real resolver before connections."""
    url = engine.url
    overrides = {
        "POSTGRES_HOST": str(url.host),
        "POSTGRES_PORT": str(url.port),
        "POSTGRES_DB": str(url.database),
        "POSTGRES_USER": str(url.username),
        "POSTGRES_PASSWORD": str(url.password),
    }
    for name, value in overrides.items():
        monkeypatch.setenv(name, value)
    assert reset._database_url("test") == url, "effective reset target must equal the verified disposable engine"
    return overrides


@pytest.fixture()
def seeded(
    isolated_engine: Engine,  # noqa: F811 — imported pytest fixture
    mirror_dir: Path,
    reset: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
) -> Engine:
    """Bind CLI connections to the verified engine, then seed protected workflow/sentinel data."""
    bind_reset_environment(reset, isolated_engine, monkeypatch)
    original_create_engine = reset.create_engine

    def guarded_create_engine(url: Any) -> Engine:
        assert make_url(url) == isolated_engine.url, "refusing a reset connection outside the verified target"
        return original_create_engine(url)

    monkeypatch.setattr(reset, "create_engine", guarded_create_engine)
    with Session(isolated_engine) as session:
        for model in (WorkflowNodeRunAsset, WorkflowRun, WorkflowVersionAsset, WorkflowDefinitionAsset):
            session.exec(delete(model))
        session.commit()
        for key in ("reset_a", "reset_b"):
            definition = _make_definition().model_copy(deep=True, update={"workflow_id": key})
            for node in definition.nodes:
                if node.type == "probe":
                    node.type = "python"
                    node.config = {"code": "def main(result): return {'result': result}"}
            for _ in range(3):
                store.save_definition(definition, session=session)
            session.add(WorkflowRun(workflow_id=key, run_id=key, status="success", workflow_version=3))
            session.commit()
            session.add(WorkflowNodeRunAsset(run_id=key, node_key="start", node_type="probe", status="success"))
            session.commit()
        suffix = uuid4().hex
        user = User(email=f"reset-{suffix}@example.test", hashed_password=uuid4().hex)
        app = AgentApp(
            name=f"reset-{suffix}",
            system_prompt="preserve",
            engine="workflow",
            workflow_id="reset_a",
            status="published",
            published_hash="old-fingerprint",
            version=9,
        )
        session.add(user)
        session.add(app)
        session.commit()
        session.refresh(user)
        session.refresh(app)
        session.add(ChatSession(id=suffix, user_id=user.id, agent_app_id=app.id, name="preserve session"))
        session.commit()
    (mirror_dir / "orphan.yaml").write_text("preserve orphan")
    (mirror_dir / "template.txt").write_text("preserve template")
    return isolated_engine


def business(engine: Engine) -> dict[str, Any]:
    """Capture all DSL business fields, excluding only the revision counter."""
    with Session(engine) as session:
        return {
            key: store._load_definition(session, key).model_dump(exclude={"version"})
            for key in session.exec(select(WorkflowDefinitionAsset.workflow_id)).all()
        }


def assert_baseline(engine: Engine, before: dict[str, Any], earliest: datetime) -> None:
    """Assert real persisted version bodies, hashes, rebuild time, and history boundaries."""
    assert business(engine) == before
    with Session(engine) as session:
        assert count_rows(session, WorkflowRun) == 0
        assert count_rows(session, WorkflowNodeRunAsset) == 0
        versions = session.exec(select(WorkflowVersionAsset).order_by(WorkflowVersionAsset.workflow_id)).all()
        assert [(row.workflow_id, row.version) for row in versions] == [(key, 1) for key in sorted(before)]
        assert len({row.created_at for row in versions}) == 1
        for row in versions:
            assert row.created_at >= earliest
            assert "reset_workflow_history" in row.comment
            parsed = yaml.safe_load(row.body)
            assert parsed["version"] == 1
            assert row.body_hash == hashlib.sha256(row.body.encode()).hexdigest()
            parent = session.get(WorkflowDefinitionAsset, row.workflow_id)
            assert parent.version == 1 and parent.body == row.body and parent.content_hash == row.body_hash


def test_dry_run_changes_no_rows_or_files(
    reset: ModuleType,
    seeded: Engine,
    mirror_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The default CLI path reports impact without touching DB or mirrors."""
    before = database_state(seeded)
    files = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in mirror_dir.iterdir()}
    monkeypatch.setattr(sys, "argv", ["reset_workflow_history.py", "--env", "test"])
    assert reset.main() == 0
    output = capsys.readouterr().out
    assert "dry-run" in output and "workflow_node_runs" in output and "expected_baselines: 2" in output
    assert "old-fingerprint" in output and "restart" in output.lower()
    assert "workflow_test_local" not in output
    assert database_state(seeded) == before
    assert files == {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in mirror_dir.iterdir()}


def test_apply_preserves_business_and_other_modules(
    reset: ModuleType, seeded: Engine, mirror_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Apply removes only audit/snapshot rows and creates one correct baseline per current workflow."""
    before = business(seeded)
    protected = database_state(seeded)
    earliest = datetime.now(UTC)
    monkeypatch.setattr(sys, "argv", ["reset_workflow_history.py", "--env", "test", "--apply"])
    assert reset.main() == 0
    assert_baseline(seeded, before, earliest)
    after = database_state(seeded)
    for table in ("workflow_nodes", "workflow_edges", "user", "session", "agent_app"):
        assert after[table] == protected[table]
    for key in before:
        assert yaml.safe_load((mirror_dir / f"{key}.yaml").read_text())["version"] == 1
    assert (mirror_dir / "orphan.yaml").read_text() == "preserve orphan"
    assert (mirror_dir / "template.txt").read_text() == "preserve template"


@pytest.mark.parametrize(
    "damage", ["malformed_output", "falsey_config", "missing_edge_target", "old_pin", "pin_one", "missing_child"]
)
def test_preflight_blocks_without_deleting(
    reset: ModuleType, seeded: Engine, damage: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Stored malformed fields, unresolved children, and every explicit historical pin block apply."""
    with Session(seeded) as session:
        node = session.exec(select(WorkflowNodeAsset).where(WorkflowNodeAsset.workflow_id == "reset_a")).first()
        if damage == "malformed_output":
            node.outputs = [{"key": "password", "type": "DO_NOT_LEAK_VALUE"}]
        elif damage == "falsey_config":
            session.execute(text("UPDATE workflow_nodes SET config='[]' WHERE workflow_id='reset_a'"))
        elif damage == "missing_edge_target":
            session.execute(text("UPDATE workflow_edges SET target='missing' WHERE workflow_id='reset_a'"))
        else:
            node.type = "subworkflow"
            node.config = {"workflow_id": "missing" if damage == "missing_child" else "reset_b"}
            if damage != "missing_child":
                node.config["version"] = 1 if damage == "pin_one" else 2
        session.commit()
    before = database_state(seeded)
    monkeypatch.setattr(sys, "argv", ["reset_workflow_history.py", "--env", "test", "--apply"])
    assert reset.main() != 0
    output = capsys.readouterr().out
    assert "reset_a" in output and "nodes" in output
    assert "DO_NOT_LEAK_VALUE" not in output
    assert database_state(seeded) == before


def test_failure_after_deletes_rolls_back_entire_transaction(reset: ModuleType, seeded: Engine) -> None:
    """A real SQL failure on baseline INSERT restores history and parent revision/body/hash."""
    before = database_state(seeded)

    def fail_baseline(connection: Any, cursor: Any, statement: str, parameters: Any, context: Any, many: bool) -> None:
        if statement.startswith("INSERT INTO workflow_version"):
            raise RuntimeError("injected baseline failure")

    event.listen(seeded, "before_cursor_execute", fail_baseline)
    try:
        with Session(seeded) as session, pytest.raises(RuntimeError, match="baseline failure"):
            reset._reset_history(session)
    finally:
        event.remove(seeded, "before_cursor_execute", fail_baseline)
    assert database_state(seeded) == before


def test_reset_refreshes_stale_identity_map(reset: ModuleType, seeded: Engine) -> None:
    """Preflight under transaction locks sees current committed fields, not an earlier cached ORM row."""
    with Session(seeded) as session:
        stale = session.get(WorkflowDefinitionAsset, "reset_a")
        session.commit()
        with seeded.begin() as connection:
            connection.execute(text("UPDATE workflows SET name='fresh committed name' WHERE workflow_id='reset_a'"))
        reset._reset_history(session)
        assert stale is not None
    assert business(seeded)["reset_a"]["name"] == "fresh committed name"


def test_mirror_error_is_postcommit_and_retryable(
    reset: ModuleType, seeded: Engine, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Mirror IO failure reports a retry while committed baseline remains intact."""
    before = business(seeded)
    earliest = datetime.now(UTC)

    def fail_write(path: Path, content: str) -> None:
        raise OSError("private directory")

    monkeypatch.setattr(store, "_atomic_write", fail_write)
    monkeypatch.setattr(sys, "argv", ["reset_workflow_history.py", "--env", "test", "--apply"])
    assert reset.main() != 0
    assert_baseline(seeded, before, earliest)
    assert "retry" in capsys.readouterr().out.lower()


def test_cli_environment_is_resolved_before_connection(
    reset: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """--env selects its own dotenv despite an ambient APP_ENV, without importing host settings."""
    script = tmp_path / "scripts/reset_workflow_history.py"
    script.parent.mkdir()
    monkeypatch.setattr(reset, "__file__", str(script))
    monkeypatch.setenv("APP_ENV", "development")
    for key in ("POSTGRES_HOST", "POSTGRES_PORT", "POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD"):
        monkeypatch.delenv(key, raising=False)
    (tmp_path / ".env.test").write_text(
        "POSTGRES_HOST=test-target\nPOSTGRES_PORT=15439\nPOSTGRES_DB=selected_test\nPOSTGRES_USER=test_user\nPOSTGRES_PASSWORD=SECRET_WITH_AT@\n"
    )
    (tmp_path / ".env.development").write_text("POSTGRES_HOST=wrong-target\n")
    url = reset._database_url("test")
    assert (url.host, url.port, url.database, url.password) == (
        "test-target",
        15439,
        "selected_test",
        "SECRET_WITH_AT@",
    )


def test_cli_subprocess_uses_temporary_mirror_root(
    reset: ModuleType, seeded: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Run the actual CLI file in an isolated project copy, never the real config/user directory."""
    checkout = tmp_path / "isolated_cli"
    shutil.copytree(ROOT / "app", checkout / "app", ignore=shutil.ignore_patterns("__pycache__", "config"))
    (checkout / "scripts").mkdir()
    shutil.copy2(ROOT / "scripts/reset_workflow_history.py", checkout / "scripts/reset_workflow_history.py")
    mirror = checkout / "app/workflow/config/user"
    for name in ("pyproject.toml", "uv.lock"):
        shutil.copy2(ROOT / name, checkout / name)
    uv = shutil.which("uv")
    assert uv is not None
    for name in ("POSTGRES_HOST", "POSTGRES_PORT", "POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD"):
        monkeypatch.setenv(name, "1" if name == "POSTGRES_PORT" else "conflicting-ambient")
    overrides = bind_reset_environment(reset, seeded, monkeypatch)
    env = dict(os.environ, APP_ENV="development", UV_PROJECT_ENVIRONMENT=str(ROOT / ".venv"), **overrides)
    # Assert before launching any subprocess which could create a DB connection.
    assert env["POSTGRES_HOST"] == seeded.url.host
    assert env["POSTGRES_PORT"] == str(seeded.url.port)
    assert env["POSTGRES_DB"] == seeded.url.database
    assert env["POSTGRES_USER"] == seeded.url.username
    assert env["POSTGRES_PASSWORD"] == seeded.url.password
    env.pop("PYTHONPATH", None)
    if env.get("P6_SCHEMA"):
        # Acceptance-only startup guard survives this isolated copy's import reset.
        schema = env["P6_SCHEMA"]
        assert schema.startswith("p602_broad_") and len(schema) == 43
        assert all(character in "0123456789abcdef" for character in schema.removeprefix("p602_broad_"))
        bootstrap = Path(env["P6_GUARD_BOOTSTRAP"])
        assert bootstrap == Path("/private/tmp") / schema  # noqa: S108 — task-owned verification directory
        assert hashlib.sha256((bootstrap / "sitecustomize.py").read_bytes()).hexdigest() == env["P6_GUARD_SHA256"]
        env["PYTHONPATH"] = str(bootstrap)
    for flag in ("--dry-run", "--apply"):
        completed = subprocess.run(  # noqa: S603 — fixed local CLI/arguments
            [uv, "run", "--no-sync", "python", "scripts/reset_workflow_history.py", "--env", "test", flag],
            cwd=checkout,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert completed.returncode == 0, completed.stdout + completed.stderr
        assert "workflow_test_local" not in completed.stdout + completed.stderr
        assert "environment: test" in completed.stdout
        if flag == "--dry-run":
            assert not mirror.exists()
    assert sorted(p.name for p in mirror.iterdir()) == ["reset_a.yaml", "reset_b.yaml"]
    assert yaml.safe_load((mirror / "reset_a.yaml").read_text())["version"] == 1


def test_cli_connection_failure_is_sanitized_and_uses_selected_env(
    reset: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The actual main connects using --env config and never echoes credential-bearing exceptions."""
    script = tmp_path / "scripts/reset_workflow_history.py"
    script.parent.mkdir()
    monkeypatch.setattr(reset, "__file__", str(script))
    monkeypatch.setenv("APP_ENV", "development")
    for key in ("POSTGRES_HOST", "POSTGRES_PORT", "POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD"):
        monkeypatch.delenv(key, raising=False)
    (tmp_path / ".env.test").write_text(
        "POSTGRES_HOST=selected-host\nPOSTGRES_PORT=15439\nPOSTGRES_DB=selected-test\nPOSTGRES_USER=operator\nPOSTGRES_PASSWORD=PRIVATE_PASSWORD\n"
    )
    observed = []

    def fail_connection(url: Any) -> None:
        observed.append((url.host, url.port, url.database))
        raise RuntimeError("postgresql://operator:PRIVATE_PASSWORD@selected-host")

    monkeypatch.setattr(reset, "create_engine", fail_connection)
    monkeypatch.setattr(sys, "argv", ["reset_workflow_history.py", "--env", "test"])
    assert reset.main() == 1
    assert observed == [("selected-host", 15439, "selected-test")]
    output = capsys.readouterr()
    assert "PRIVATE_PASSWORD" not in output.out + output.err
    assert "development" not in output.out


def test_commit_failure_rolls_back_history_and_baselines(reset: ModuleType, seeded: Engine) -> None:
    """Failure at the one commit boundary rolls back both prior deletes and successful baseline inserts."""
    before = database_state(seeded)

    def fail_commit(session: Session) -> None:
        raise RuntimeError("injected commit failure")

    with Session(seeded) as session:
        event.listen(session, "before_commit", fail_commit)
        with pytest.raises(RuntimeError, match="commit failure"):
            reset._reset_history(session)
    assert database_state(seeded) == before


def test_verification_failure_rolls_back(reset: ModuleType, seeded: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    """An invalid baseline detected before commit cannot leave a partial reset."""
    before = database_state(seeded)
    original = reset._verify_baseline

    def corrupt_before_verify(session: Session, report: Any, timestamp: datetime) -> None:
        session.flush()
        session.execute(text("UPDATE workflow_version SET body_hash='wrong'"))
        original(session, report, timestamp)

    monkeypatch.setattr(reset, "_verify_baseline", corrupt_before_verify)
    with Session(seeded) as session, pytest.raises(RuntimeError, match="postcondition"):
        reset._reset_history(session)
    assert database_state(seeded) == before


def test_postcommit_sync_outage_keeps_baseline(
    reset: ModuleType, seeded: Engine, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A whole sync-service exception is reported without undoing the committed reset."""
    before = business(seeded)
    earliest = datetime.now(UTC)

    def fail_sync(session: Session) -> None:
        raise RuntimeError("PRIVATE_SYNC_PASSWORD")

    monkeypatch.setattr(store, "sync_workflow_mirrors", fail_sync)
    monkeypatch.setattr(sys, "argv", ["reset_workflow_history.py", "--env", "test", "--apply"])
    assert reset.main() == 1
    assert_baseline(seeded, before, earliest)
    output = capsys.readouterr().out
    assert "remains committed" in output and "PRIVATE_SYNC_PASSWORD" not in output


@pytest.mark.parametrize("arguments", [["--env", "invalid"], ["--env", "test", "--apply", "--dry-run"], []])
def test_cli_rejects_ambiguous_arguments(
    reset: ModuleType, monkeypatch: pytest.MonkeyPatch, arguments: list[str]
) -> None:
    """Unsupported/missing environments and conflicting modes never reach a connection."""
    monkeypatch.setattr(sys, "argv", ["reset_workflow_history.py", *arguments])
    with pytest.raises(SystemExit) as exc:
        reset.main()
    assert exc.value.code == 2


def test_apply_reports_impact_before_mutations(
    reset: ModuleType, seeded: Engine, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """An operator sees planned baseline/mirror counts before the first history deletion."""
    original = reset._reset_history

    def observe(session: Session) -> Any:
        output = capsys.readouterr().out
        assert "expected_baselines: 2" in output
        return original(session)

    monkeypatch.setattr(reset, "_reset_history", observe)
    monkeypatch.setattr(sys, "argv", ["reset_workflow_history.py", "--env", "test", "--apply"])
    assert reset.main() == 0


def test_reset_fixture_replaces_conflicting_ambient_before_connection(
    reset: ModuleType, request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A valid disposable URL must override conflicting ambient settings before main can connect."""
    expected = make_url(os.environ["WORKFLOW_TEST_DATABASE_URL"])
    for name in ("POSTGRES_HOST", "POSTGRES_PORT", "POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD"):
        monkeypatch.setenv(name, "1" if name == "POSTGRES_PORT" else "conflicting-ambient")
    observed = []
    original = reset.create_engine

    def guarded_factory(url: Any) -> Engine:
        assert url == expected, "refusing an unguarded reset target before any connection"
        observed.append(url)
        return original(url)

    monkeypatch.setattr(reset, "create_engine", guarded_factory)
    engine = request.getfixturevalue("seeded")
    assert observed == []
    # This assertion fails before calling main when fixture binding is missing.
    assert reset._database_url("test") == engine.url
    monkeypatch.setattr(sys, "argv", ["reset_workflow_history.py", "--env", "test", "--dry-run"])
    assert reset.main() == 0
    assert observed == [engine.url]

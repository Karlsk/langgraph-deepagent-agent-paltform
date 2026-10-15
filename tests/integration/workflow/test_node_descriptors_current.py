"""Current PostgreSQL admission and immutable selected snapshot validation."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlmodel import Session, select

from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowVersionAsset
from app.models.user import User
from app.api.v1.auth import get_current_user
from app.workflow import api
from app.services.agents import workflow_bridge as bridge
from app.workflow import store
from app.workflow.dsl import Edge, FieldDef, Node, WorkflowDefinition
from app.workflow.models import WorkflowValidationError
from app.workflow.node_types import check_node_static
from app.workflow.ports import NodeDeps
from app.workflow.registry import WorkflowRegistry

pytestmark = pytest.mark.integration


def snapshot_fingerprint(session: Session) -> tuple[list[tuple], list[tuple]]:
    """Read immutable bodies and current mirrors; no secret values enter evidence."""
    versions = [
        (row.workflow_id, row.version, row.body_hash, row.body)
        for row in session.exec(
            select(WorkflowVersionAsset).order_by(WorkflowVersionAsset.workflow_id, WorkflowVersionAsset.version)
        )
    ]
    current = [
        (row.workflow_id, row.version, row.content_hash, row.body)
        for row in session.exec(select(WorkflowDefinitionAsset).order_by(WorkflowDefinitionAsset.workflow_id))
    ]
    session.rollback()
    return versions, current


@pytest.mark.parametrize(
    "config",
    [
        {"provider_ref": "offline/model", "top_p": 2},
        {"provider_ref": "offline/model", "extra_params": {"top_p": 0.8}},
        {"extra_params": {"top_p": 0.8}},
        {"provider_ref": "offline/model", "extra_params": {"api_key": "offline"}},
        {"provider_ref": "offline/model", "extra_params": {"model_name": "offline"}},
        {"provider_ref": "offline/model", "extra_params": {"max_tokens": 17, "max_completion_tokens": 23}},
    ],
)
def test_selected_snapshot_uses_current_parameters_without_rewriting(
    pg_session: Session, mirror_dir: Path, config: dict[str, Any]
) -> None:
    """A selected invalid snapshot fails current admission without rewriting its immutable body."""
    child = WorkflowDefinition(
        workflow_id="current_parameters",
        entry_point="emit",
        status="published",
        nodes=[Node(key="emit", type="llm", inputs={"user_prompt": "offline"}, config=config)],
        edges=[Edge(source="emit", target="END")],
    )
    assert any(
        issue.code in {"NODE_PARAMETER_UNSUPPORTED", "NODE_PARAMETER_CONFLICT"}
        for issue in check_node_static(child.nodes[0])
    )
    store._upsert_dsl_definition(pg_session, child, store._render_dsl_body(child))
    pg_session.commit()
    before = snapshot_fingerprint(pg_session)
    for registry in (WorkflowRegistry(), WorkflowRegistry()):
        with pytest.raises(WorkflowValidationError, match="NODE_PARAMETER|NODE_CONFIG_INVALID"):
            bridge._execute_current_workflow(pg_session, registry, child.workflow_id, {})
    assert snapshot_fingerprint(pg_session) == before


def test_real_postgresql_api_save_preview_debug_and_snippet_share_admission(
    pg_session: Session,
    mirror_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Full PUT/preview reject the same fields; local preparation/debug read only selected nodes."""
    engine = pg_session.get_bind()
    app = FastAPI()
    app.state.limiter = api.limiter
    monkeypatch.setattr(api.limiter, "enabled", False)
    app.state.workflow_registry = WorkflowRegistry(deps=NodeDeps())
    app.include_router(api.router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: User(
        username="spec01", email="offline@example.test", hashed_password=""
    )

    def session() -> Iterator[Session]:
        with Session(engine) as db:
            yield db

    app.dependency_overrides[api.get_db_session] = session
    app.dependency_overrides[api.get_node_debug_session_factory] = lambda: lambda: Session(engine)
    calls: list[Any] = []

    def sandbox(_code: str, _state: dict, *, inputs: dict, **_kw: Any) -> dict:
        calls.append(inputs)
        return {"value": inputs["value"]}

    monkeypatch.setattr("app.workflow.nodes.python_node.run_sandboxed", sandbox)
    raw = WorkflowDefinition(
        workflow_id="spec01_api",
        entry_point="selected",
        outputs=[FieldDef(key="value")],
        nodes=[
            Node(
                key="selected",
                type="python",
                config={"code": "def main(value): return {'value': value}", "sandboxed": True},
                inputs={"value": "offline"},
                outputs=[FieldDef(key="value")],
            ),
            Node(key="out", type="output", inputs={"value": {"ref": ["nodes", "selected", "outputs", "value"]}}),
        ],
        edges=[Edge(source="selected", target="out"), Edge(source="out", target="END")],
    ).model_dump(mode="json")
    url = "/api/v1/workflows/spec01_api"
    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer offline-spec01-test"
        preview = client.post("/api/v1/workflows/validate", json={"definition": raw})
        assert preview.status_code == 200, preview.text
        saved = client.put(url, json=raw)
        assert saved.status_code == 200, saved.text
        before = snapshot_fingerprint(pg_session)
        writes: list[str] = []

        def observe(_c: Any, _cur: Any, sql: str, _p: Any, _ctx: Any, _many: bool) -> None:
            if sql.lstrip().split(maxsplit=1)[0].upper() in {"INSERT", "UPDATE", "DELETE"}:
                writes.append(sql)

        event.listen(engine, "before_cursor_execute", observe)
        raw["nodes"].append({"key": "irrelevant", "type": "not_registered_spec01"})
        rejected = [client.post("/api/v1/workflows/validate", json={"definition": raw}), client.put(url, json=raw)]
        for response in rejected:
            assert response.status_code == 422, response.text
            assert "NODE_TYPE_UNKNOWN" in response.text and "nodes/2/type" in response.text
        assert rejected[0].json()["data"]["metadata"]["issues"] == rejected[1].json()["data"]["metadata"]["issues"]
        debug_url = url + "/nodes/selected/debug"
        prepared = client.post(debug_url + "/prepare", json={"definition": raw})
        assert prepared.status_code == 200, prepared.text
        data = prepared.json()["data"]
        execution = client.post(
            debug_url, json={"definition": data["definition"], "definition_hash": data["definition_hash"]}
        )
        assert execution.status_code == 200, execution.text
        assert execution.json()["data"]["outputs"] == {"value": "offline"}
        assert len(calls) == 1
        exported = client.post(url + "/snippet", json={"definition": raw, "node_keys": ["selected"]})
        assert exported.status_code == 200, exported.text
        snippet = exported.json()["data"]["snippet"]
        pasted = client.post(url + "/snippet/prepare", json={"definition": raw, "snippet": snippet})
        assert pasted.status_code == 200, pasted.text
        assert snapshot_fingerprint(pg_session) == before
        assert writes == []
        event.remove(engine, "before_cursor_execute", observe)

"""Spec 01: real PostgreSQL historical admission and immutable cold pin execution."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from sqlalchemy import event
from sqlmodel import Session, select

from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowVersionAsset
from app.models.user import User
from app.api.v1.auth import get_current_user
from app.workflow import api
from app.services.agents import workflow_bridge as bridge
from app.services.llm import llm_store
from app.models.provider import ModelConfig, Provider
from app.workflow import store
from app.workflow.dsl import Edge, FieldDef, Node, WorkflowDefinition
from app.workflow.node_types import check_node_static
from app.workflow.ports import NodeDeps
from app.workflow.registry import WorkflowRegistry

pytestmark = pytest.mark.integration


class HistoricalFakeModel:
    """No SDK, HTTP, tools or real LLM calls; record the actual model boundary."""

    model_name = "historical-model"

    def invoke(self, messages: list[Any], config: Any = None) -> AIMessage:
        """Return the selected immutable version's identity."""
        assert any(message.type == "human" and message.content == "old published prompt" for message in messages)
        return AIMessage(content="old published response")


def legacy_child() -> WorkflowDefinition:
    """Top_p=2 was in the original v2 config model, outside new submission admission."""
    return WorkflowDefinition(
        workflow_id="spec01_child",
        version=1,
        status="published",
        entry_point="emit",
        outputs=[FieldDef(key="response")],
        nodes=[
            Node(
                key="emit",
                type="llm",
                inputs={"user_prompt": "old published prompt"},
                config={"provider_ref": "offline/model", "top_p": 2},
            )
        ],
        edges=[Edge(source="emit", target="END")],
    )


def seed_legacy(session: Session, definition: WorkflowDefinition) -> None:
    """Represent rows committed before the new admission rules, without new save validation."""
    store._upsert_dsl_definition(session, definition, store._render_dsl_body(definition))
    session.commit()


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
    "binding",
    [
        "range-provider",
        "extra-provider",
        "extra-environment",
        "reserved-provider",
        "reserved-model-provider",
        "token-alias-provider",
    ],
)
def test_old_published_root_and_child_pin_execute_warm_and_cold_without_rewrites(
    pg_session: Session,
    mirror_dir: Path,
    binding: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """New parent admission accepts the old child closure, and repeated cold runs do no writes."""
    child = legacy_child()
    if binding.startswith("extra-"):
        child.nodes[0].config = {"extra_params": {"top_p": 0.8}}
        if binding == "extra-provider":
            child.nodes[0].config["provider_ref"] = "offline/model"
    legacy_assembly = {
        "max_retries": 41,
        "model_name": "unused-old-hint",
        "base_url": "https://unused.invalid",
        "api_key": "unused-offline-only",
    }
    if binding == "reserved-provider":
        child.nodes[0].config = {"provider_ref": "offline/model", "extra_params": legacy_assembly}
    if binding == "token-alias-provider":
        child.nodes[0].config = {
            "provider_ref": "offline/model",
            "extra_params": {"max_tokens": 17, "max_completion_tokens": 23},
        }
    assert any(
        issue.code in {"NODE_PARAMETER_UNSUPPORTED", "NODE_PARAMETER_CONFLICT"}
        for issue in check_node_static(child.nodes[0], mode="submission")
    )
    assert check_node_static(child.nodes[0], mode="snapshot") == []
    seed_legacy(pg_session, child)
    parent = WorkflowDefinition(
        workflow_id="spec01_parent",
        entry_point="call_child",
        outputs=[FieldDef(key="response")],
        nodes=[
            Node(
                key="call_child",
                type="subworkflow",
                outputs=[FieldDef(key="response")],
                config={"workflow_id": child.workflow_id, "version": 1, "inputs_mapping": {}},
            )
        ],
        edges=[Edge(source="call_child", target="END")],
    )
    prepared, report = store._preview_definition(pg_session, parent, max_nesting_depth=3)
    assert report.ok, report.issues
    pg_session.rollback()
    store.save_definition(prepared, session=pg_session)
    seed_legacy(
        pg_session,
        child.model_copy(
            deep=True,
            update={
                "version": 2,
                "nodes": [
                    child.nodes[0].model_copy(
                        deep=True, update={"inputs": {"user_prompt": "new prompt"}, "config": {"top_p": 1}}
                    )
                ],
            },
        ),
    )
    before = snapshot_fingerprint(pg_session)
    calls: list[tuple[str, dict[str, Any]]] = []
    clients: list[dict[str, Any]] = []
    writes: list[str] = []

    def factory(ref: str, overrides: dict[str, Any]) -> Any:
        calls.append((ref, overrides.copy()))
        return llm_store.build_chat_model(
            Provider(name="offline", type="openai", auth_config={"api_key": "offline-only"}),
            ModelConfig(
                name="model",
                model_id="historical-model",
                provider_id=1,
                extra_params=legacy_assembly if binding == "reserved-model-provider" else {},
            ),
            workflow_overrides=overrides,
        )

    def fake_client(**kwargs: Any) -> HistoricalFakeModel:
        clients.append({key: value for key, value in kwargs.items() if key != "api_key"})
        return HistoricalFakeModel()

    monkeypatch.setenv("OPENAI_API_KEY", "offline-only")
    monkeypatch.setattr("app.workflow.nodes.llm_node.ChatOpenAI", fake_client)
    monkeypatch.setattr(llm_store, "ChatOpenAI", fake_client)

    def observe(_c: Any, _cur: Any, sql: str, _p: Any, _ctx: Any, _many: bool) -> None:
        if sql.lstrip().split(maxsplit=1)[0].upper() in {"INSERT", "UPDATE", "DELETE"}:
            writes.append(sql)

    engine = pg_session.get_bind()
    event.listen(engine, "before_cursor_execute", observe)
    try:
        warm = WorkflowRegistry(deps=NodeDeps(chat_model_factory=factory))
        for registry in [warm, warm, WorkflowRegistry(deps=NodeDeps(chat_model_factory=factory))]:
            result = bridge._execute_current_workflow(pg_session, registry, parent.workflow_id, {})
            assert result.status == "success", result.error_message
            assert result.output == {"response": "old published response"}
            assert not pg_session.in_transaction()
        old_root = store._load_version_definition(pg_session, child.workflow_id, 1)
        selected = bridge._load_pinned_versions(pg_session, old_root)
        pg_session.rollback()
        cold = WorkflowRegistry(deps=NodeDeps(chat_model_factory=factory))
        with cold._selected_versions(selected, root=(child.workflow_id, 1)):
            assert cold.execute_workflow(child.workflow_id, {}).output == {"response": "old published response"}
    finally:
        event.remove(engine, "before_cursor_execute", observe)
    assert len(calls) == (0 if binding == "extra-environment" else 4)
    assert len(clients) == 4
    if binding == "extra-environment":
        assert all(client["model_kwargs"]["top_p"] == 0.8 for client in clients)
    elif binding == "token-alias-provider":
        assert all(client["max_completion_tokens"] == 17 and client["model_kwargs"] == {} for client in clients)
    elif binding == "reserved-provider":
        assert all(client["model_kwargs"] == {} for client in clients)
    else:
        assert all(
            client["top_p"] == (2 if binding in {"range-provider", "reserved-model-provider"} else 0.8)
            for client in clients
        )
    assert all(
        client["model"] == "historical-model" and "base_url" not in client
        for client in clients
        if binding != "extra-environment"
    )
    assert all(client["max_retries"] == 0 for client in clients)
    assert writes == []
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
            )
        ],
        edges=[Edge(source="selected", target="END")],
    ).model_dump(mode="json")
    url = "/api/v1/workflows/spec01_api"
    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer offline-spec01-test"
        preview = client.post("/api/v1/workflows/validate", json=raw)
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
        rejected = [client.post("/api/v1/workflows/validate", json=raw), client.put(url, json=raw)]
        for response in rejected:
            assert response.status_code == 422, response.text
            assert "NODE_TYPE_UNKNOWN" in response.text and "nodes/1/type" in response.text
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

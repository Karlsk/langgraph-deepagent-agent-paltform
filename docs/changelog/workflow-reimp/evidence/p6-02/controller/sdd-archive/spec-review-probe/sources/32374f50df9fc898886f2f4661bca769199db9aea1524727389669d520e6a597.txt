"""Phase 1 G1 auth round trips + chatbot/session-route retirement assertions.

The chatbot runtime (``POST /chatbot/chat``, ``/chatbot/chat/stream``,
``GET|DELETE /chatbot/messages``) and the chat-session token endpoints
(``POST /auth/session``, ``GET /auth/sessions``) were retired together with
``get_current_session``: clients calling those paths now receive a 404
envelope. What remains verifiable end-to-end here:

- register -> login round trip issuing the single-layer ``LoginResponse``
  (access_token + refresh_token);
- refresh rotation + replay detection + logout through the real endpoints;
- 404 retirement assertions for every retired route.
"""

import asyncio
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from sqlmodel import Session, select

from app.core.config import settings
from app.models.agent_assets import AgentApp
from app.models.workflow_run import WorkflowRun
from app.services.agents import agent_apps_service, runtime, workflow_bridge
from app.services.workflow.db_run_recorder import DbRunRecorder
from app.workflow.dsl import FeaturesConfig, FieldDef, FieldType, MemoryConfig, Node, WorkflowDefinition
from app.workflow.registry import WorkflowRegistry
from app.workflow.store import _publish_definition_committed, save_definition
from tests.conftest import unwrap

from .conftest import assert_error_envelope

pytestmark = pytest.mark.integration

API = settings.API_V1_STR


def test_register_login_refresh_logout_round_trip(client: TestClient) -> None:
    """Full single-layer auth round trip: register -> login -> refresh -> logout."""
    registered = client.post(
        f"{API}/auth/register",
        json={"email": "bob@example.com", "password": "Passw0rd!Strong", "username": "bob"},
    )
    assert registered.status_code == 200, registered.text
    registered_payload = unwrap(registered)
    assert registered_payload["access_token"]
    assert registered_payload["refresh_token"]
    assert registered_payload["token_type"] == "bearer"  # noqa: S105 — test constant, not a credential
    assert registered_payload["expires_at"]

    # Duplicate registration is rejected with an error envelope.
    duplicate = client.post(
        f"{API}/auth/register",
        json={"email": "bob@example.com", "password": "Passw0rd!Strong", "username": "bob"},
    )
    assert_error_envelope(duplicate, code=400, message="Email already registered")

    # Login with the real credentials issues the same LoginResponse shape.
    login = client.post(
        f"{API}/auth/login",
        data={"email": "bob@example.com", "password": "Passw0rd!Strong", "grant_type": "password"},
    )
    assert login.status_code == 200, login.text
    login_payload = unwrap(login)
    access_token = login_payload["access_token"]
    refresh_token = login_payload["refresh_token"]

    bad_login = client.post(
        f"{API}/auth/login",
        data={"email": "bob@example.com", "password": "WrongPassword1!", "grant_type": "password"},
    )
    assert_error_envelope(bad_login, code=401, message="Incorrect email or password")

    # The user access token authenticates management APIs directly.
    user_headers = {"Authorization": f"Bearer {access_token}"}
    listed = client.get(f"{API}/apps", headers=user_headers)
    assert listed.status_code == 200, listed.text

    # Refresh rotates the token pair.
    refreshed = client.post(f"{API}/auth/refresh", json={"refresh_token": refresh_token})
    assert refreshed.status_code == 200, refreshed.text
    rotated = unwrap(refreshed)
    assert rotated["access_token"]
    assert rotated["refresh_token"] != refresh_token

    # Replaying the rotated (now revoked) token is detected and bulk-revokes.
    replay = client.post(f"{API}/auth/refresh", json={"refresh_token": refresh_token})
    assert_error_envelope(replay, code=401, message="REFRESH_TOKEN_REPLAY")

    # The replayed family is fully revoked: even the rotated token is dead.
    dead = client.post(f"{API}/auth/refresh", json={"refresh_token": rotated["refresh_token"]})
    assert_error_envelope(dead, code=401, message="REFRESH_TOKEN_REPLAY")

    # Logout is best-effort idempotent on unknown tokens.
    logout = client.post(f"{API}/auth/logout", json={"refresh_token": rotated["refresh_token"]})
    assert logout.status_code == 200, logout.text
    assert unwrap(logout) is None
    unknown_logout = client.post(f"{API}/auth/logout", json={"refresh_token": "x" * 64})
    assert unknown_logout.status_code == 200, unknown_logout.text


def test_refresh_unknown_and_logout_unknown_are_safe(client: TestClient) -> None:
    """Unknown refresh tokens 401 with INVALID_REFRESH_TOKEN; logout stays 200."""
    unknown = client.post(f"{API}/auth/refresh", json={"refresh_token": "y" * 64})
    assert_error_envelope(unknown, code=401, message="INVALID_REFRESH_TOKEN")

    logout = client.post(f"{API}/auth/logout", json={"refresh_token": "z" * 64})
    assert logout.status_code == 200, logout.text


def test_retired_chatbot_and_session_routes_return_404(
    client: TestClient,
    user_headers: dict[str, str],
) -> None:
    """Every retired chatbot/session route must now 404 (retired, not 401/403)."""
    retired_gets = [
        f"{API}/chatbot/messages",
        f"{API}/auth/sessions",
    ]
    for path in retired_gets:
        response = client.get(path, headers=user_headers)
        assert_error_envelope(response, code=404)

    retired_posts: list[tuple[str, dict[str, Any]]] = [
        (f"{API}/auth/session", {}),
        (f"{API}/chatbot/chat", {"messages": [{"role": "user", "content": "hi"}]}),
    ]
    for path, body in retired_posts:
        response = client.post(path, json=body, headers=user_headers)
        assert_error_envelope(response, code=404)

    retired_delete = client.delete(f"{API}/chatbot/messages", headers=user_headers)
    assert_error_envelope(retired_delete, code=404)


def test_pinned_chat_survives_draft_and_publish_until_app_republish(
    db_engine: Any, memory_checkpointer: MemorySaver
) -> None:
    """Real snapshots, App publication, bridge and graph keep behavior and memory pinned."""
    answer = FieldDef(key="answer", type=FieldType.str)
    definition = WorkflowDefinition(
        workflow_id="pinned_chat",
        kind="chat",
        entry_point="reply",
        outputs=[answer],
        features=FeaturesConfig(memory=MemoryConfig(enabled=True, strategy="full")),
        nodes=[
            Node(
                key="reply",
                type="python",
                outputs=[answer],
                inputs={"query": {"ref": ["input", "query"]}, "history": {"ref": ["sys", "history"]}},
                config={
                    "sandboxed": False,
                    "code": "def main(query, history):\n    return {'answer': 'old:' + query + ':' + str(len(history))}",
                },
            )
        ],
    )
    workflow_bridge.set_workflow_registry(WorkflowRegistry(recorder=DbRunRecorder(lambda: Session(db_engine))))
    config = {"configurable": {"thread_id": "pinned-session"}}

    async def turn(rt: Any, text: str) -> str:
        result = await rt._run({"messages": [HumanMessage(content=text)]}, config)
        return result["messages"][-1].content

    try:
        with Session(db_engine) as session:
            save_definition(definition, session=session)
            _publish_definition_committed(session, definition.workflow_id, None)
            app = AgentApp(name="pinned-chat", system_prompt="", engine="workflow", workflow_id=definition.workflow_id)
            session.add(app)
            session.commit()
            asyncio.run(agent_apps_service.publish_agent_app(session, app_cfg=app, current_user_id=1))
            old = asyncio.run(runtime.get_runtime(session, app.id, user_id=1))
            assert app.workflow_version == 2
            assert asyncio.run(turn(old, "first")) == "old:first:0"
            draft = definition.model_copy(deep=True)
            draft.features.memory = MemoryConfig(enabled=False)
            draft.nodes[0].config["code"] = (
                "def main(query, history):\n    return {'answer': 'new:' + query + ':' + str(len(history))}"
            )
            save_definition(draft, session=session)
            assert asyncio.run(turn(old, "draft")) == "old:draft:2"
            _publish_definition_committed(session, definition.workflow_id, None)
            assert asyncio.run(turn(old, "published")) == "old:published:4"
            assert asyncio.run(runtime.get_runtime(session, app.id, user_id=1)) is old
            sibling = AgentApp(
                name="new-chat", system_prompt="", engine="workflow", workflow_id=definition.workflow_id
            )
            session.add(sibling)
            session.commit()
            asyncio.run(agent_apps_service.publish_agent_app(session, app_cfg=sibling, current_user_id=1))
            assert sibling.workflow_version == 4 and app.workflow_version == 2
            sibling_runtime = asyncio.run(runtime.get_runtime(session, sibling.id, user_id=1))
            sibling_result = asyncio.run(
                sibling_runtime._run(
                    {"messages": [HumanMessage(content="sibling")]},
                    {"configurable": {"thread_id": "sibling-session"}},
                )
            )
            assert sibling_result["messages"][-1].content == "new:sibling:0"
            asyncio.run(agent_apps_service.publish_agent_app(session, app_cfg=app, current_user_id=1))
            assert app.workflow_version == 4
            new = asyncio.run(runtime.get_runtime(session, app.id, user_id=1))
            assert new is not old
            # Even the original App ORM object was mutated: the old closure must retain its pin.
            assert asyncio.run(turn(old, "retained")) == "old:retained:6"
            assert asyncio.run(turn(new, "upgraded")) == "new:upgraded:0"
            saved = asyncio.run(memory_checkpointer.aget_tuple(config))
            assert saved is not None
            assert len(saved.checkpoint["channel_values"]["messages"]) == 10
            rows = session.exec(select(WorkflowRun).order_by(WorkflowRun.id)).all()
            assert [row.workflow_version for row in rows] == [2, 2, 2, 4, 2, 4]
            assert all(row.status == "success" and row.kind == "chat" and row.trigger == "chat" for row in rows)
            assert [row.output_data["answer"] for row in rows] == [
                "old:first:0",
                "old:draft:2",
                "old:published:4",
                "new:sibling:0",
                "old:retained:6",
                "new:upgraded:0",
            ]
    finally:
        workflow_bridge.reset_workflow_registry()


@pytest.mark.parametrize("answer_value", ["   ", 123])
def test_pinned_chat_invalid_answer_persists_failed_audit(
    db_engine: Any, memory_checkpointer: MemorySaver, answer_value: Any
) -> None:
    """App chat failure records its published pin even while a newer draft exists."""
    answer = FieldDef(key="answer", type=FieldType.str)
    definition = WorkflowDefinition(
        workflow_id="invalid_answer_chat",
        kind="chat",
        entry_point="reply",
        outputs=[answer],
        nodes=[
            Node(
                key="reply",
                type="python",
                outputs=[answer],
                config={"sandboxed": False, "code": f"def main():\n    return {{'answer': {answer_value!r}}}"},
            )
        ],
    )
    workflow_bridge.set_workflow_registry(WorkflowRegistry(recorder=DbRunRecorder(lambda: Session(db_engine))))
    try:
        with Session(db_engine) as session:
            save_definition(definition, session=session)
            published = _publish_definition_committed(session, definition.workflow_id, None)
            app = AgentApp(
                name="invalid-answer", system_prompt="", engine="workflow", workflow_id=definition.workflow_id
            )
            session.add(app)
            session.commit()
            asyncio.run(agent_apps_service.publish_agent_app(session, app_cfg=app, current_user_id=1))
            selected = asyncio.run(runtime.get_runtime(session, app.id, user_id=1))
            repaired = definition.model_copy(deep=True)
            repaired.nodes[0].config["code"] = "def main():\n    return {'answer': 'new draft reply'}"
            save_definition(repaired, session=session)
            with pytest.raises(RuntimeError, match="execution failed"):
                asyncio.run(
                    selected._run(
                        {"messages": [HumanMessage(content="hello")]},
                        {"configurable": {"thread_id": "failed-chat-session"}},
                    )
                )
            row = session.exec(select(WorkflowRun)).one()
            assert row.workflow_version == published.version == app.workflow_version
            assert row.status == "failed" and row.kind == "chat" and row.trigger == "chat"
            assert row.session_id == "failed-chat-session" and row.error_message
            assert row.definition_snapshot and "status: published" in row.definition_snapshot
    finally:
        workflow_bridge.reset_workflow_registry()

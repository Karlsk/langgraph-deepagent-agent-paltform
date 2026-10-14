"""Disposable local browser harness: production routers/UI, local data, fake model only."""

import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import StructuredTool
from pydantic import ConfigDict
from rich.console import Console
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine

from app.api.v1 import providers
from app.api.v1.auth import get_current_user
from app.api.v1.agent_assets_common import get_db_session
from app.core.config import settings
from app.core.limiter import limiter
from app.models.provider import ModelConfig, Provider
from app.models.user import User
from app.services.llm import llm_store, provider_service
from app.workflow import api, store
from app.workflow.dsl import Edge, FieldDef, Node, WorkflowDefinition
from app.workflow.nodes import llm_node
from app.workflow.ports import NodeDeps
from app.workflow.registry import WorkflowRegistry

os.environ["OPENAI_API_KEY"] = "offline-spec01"
os.environ["OPENAI_BASE_URL"] = "http://offline.invalid"
ROOT = Path(__file__).resolve().parent
CALLS: list[dict[str, Any]] = []
NETWORK: list[dict[str, Any]] = []
engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
SQLModel.metadata.create_all(engine)
settings.LANGFUSE_TRACING_ENABLED = False
limiter.enabled = False
store.user_workflow_dir = lambda: Path("/private/tmp/spec01-browser-mirror")


class FakeChatModel(BaseChatModel):
    """Exercise production assembly and LangGraph without a provider connection."""

    model_config = ConfigDict(extra="allow")
    model: str = "offline-model"

    @property
    def _llm_type(self) -> str:
        return "spec01-offline"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "FakeChatModel":
        """Allow the empty binding required by the real React model boundary."""
        if any(tool.name != "offline_tool" for tool in tools):
            raise ValueError("browser harness never executes tools")
        return self

    def _generate(
        self, messages: list[BaseMessage], stop: list[str] | None = None, run_manager: Any = None, **kwargs: Any
    ) -> ChatResult:
        facts = {
            key: getattr(self, key, None)
            for key in [
                "model",
                "base_url",
                "temperature",
                "top_p",
                "max_tokens",
                "max_completion_tokens",
                "max_retries",
                "model_kwargs",
            ]
        }
        facts["messages"] = [{"role": msg.type, "content": msg.content} for msg in messages]
        CALLS.append(facts)
        (ROOT / "browser-fake-calls.json").write_text(json.dumps(CALLS, ensure_ascii=False, indent=2))
        return ChatResult(
            generations=[
                ChatGeneration(
                    message=AIMessage(content="offline browser response", response_metadata={"model_name": self.model})
                )
            ]
        )


llm_store.ChatOpenAI = FakeChatModel
llm_node.ChatOpenAI = FakeChatModel


@contextmanager
def local_provider_session() -> Iterator[Session]:
    """Use only the disposable browser database."""
    with Session(engine) as session:
        yield session


provider_service._session = local_provider_session
with Session(engine) as session:
    for name in ["alpha", "beta"]:
        provider = Provider(
            name=name,
            type="OPENAI",
            base_url=f"http://{name}.offline.invalid",
            auth_config={"api_key": "offline-spec01"},
        )
        session.add(provider)
        session.flush()
        session.add(ModelConfig(provider_id=provider.id, name="shared", model_id="same-model", extra_params={}))
    session.commit()
    definition = WorkflowDefinition(
        workflow_id="browser_spec01",
        entry_point="agent",
        outputs=[FieldDef(key="response")],
        nodes=[
            Node(
                key="agent",
                type="react",
                name="Shared",
                inputs={"user_prompt": "initial prompt", "tools": []},
                config={"model_name": "same-model", "max_iterations": 10, "mcp_servers": []},
            ),
            Node(
                key="other",
                type="llm",
                name="Shared",
                inputs={"user_prompt": "other prompt"},
                config={"model_name": "same-model"},
            ),
        ],
        edges=[Edge(source="agent", target="other"), Edge(source="other", target="END")],
    )
    if (ROOT / "browser-after-reload.json").exists():
        definition = WorkflowDefinition.model_validate_json((ROOT / "browser-after-reload.json").read_text())
    preview, report = store._preview_definition(session, definition, max_nesting_depth=3)
    Console().print([(issue.code, issue.path, issue.message) for issue in report.issues])
    session.rollback()
    store.save_definition(definition, session=session)

app = FastAPI()
app.state.limiter = limiter
app.state.workflow_registry = WorkflowRegistry(
    deps=NodeDeps(
        chat_model_factory=provider_service.resolve_chat_model,
        tool_resolver=lambda _names, _mcp: [
            StructuredTool.from_function(
                lambda: "unused", name="offline_tool", description="Never called by the fake model"
            )
        ],
        callbacks=[],
    )
)
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.include_router(api.router, prefix="/api/v1")
app.include_router(providers.router, prefix="/api/v1")


def database() -> Iterator[Session]:
    """Provide one local request session."""
    with Session(engine) as session:
        yield session


def user() -> User:
    """Authenticate the explicitly isolated fake user."""
    return User(id=1, username="offline", email="offline@example.test", hashed_password="")


async def factory_dependency() -> Any:
    """Use detached disposable debug sessions."""
    return lambda: Session(engine)


app.dependency_overrides[get_db_session] = database
app.dependency_overrides[get_current_user] = user
app.dependency_overrides[api.get_node_debug_session_factory] = factory_dependency


@app.middleware("http")
async def record(request: Request, call_next: Any) -> Any:
    """Persist method/path/status observations without credentials."""
    response = await call_next(request)
    NETWORK.append({"method": request.method, "path": request.url.path, "status": response.status_code})
    (ROOT / "browser-network.json").write_text(json.dumps(NETWORK, indent=2))
    return response


@app.post("/api/v1/auth/login")
async def login() -> dict[str, Any]:
    """Issue the disposable browser token."""
    return {
        "code": 200,
        "message": "ok",
        "data": {
            "access_token": "offline-browser-token",
            "token_type": "bearer",
            "refresh_token": "offline-refresh",
            "expires_in": 3600,
        },
    }


@app.get("/api/v1/auth/me")
async def me() -> dict[str, Any]:
    """Expose the offline user profile."""
    return {"code": 200, "message": "ok", "data": {"id": 1, "username": "offline", "email": "offline@example.test"}}

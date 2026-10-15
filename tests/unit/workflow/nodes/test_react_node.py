"""Unit tests for app.workflow.nodes.react_node v2 (spec-p2 §3.5, CONTRACT §4.8).

v2 shape: the react node keeps the llm inputs (``system_prompt`` / ``user_prompt``
or the explicit ``messages`` escape hatch) plus ``tools`` as a value-syntax list,
so tool names may be literals, ``${}`` templates or ``{ref}`` leaves.
``ReactConfig`` carries the llm provider fields plus ``max_iterations`` and
``mcp_servers``; outputs are the frozen ``result: str`` + ``messages: list`` pair.
The v1 ``{key}`` renderer, the ``config.inputs`` dot-path map and the implicit
``state["messages"]`` read are gone.

Zero real LLM: the chat model factory returns a stub object and
``create_react_agent`` is monkeypatched with a recording stand-in.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import StructuredTool, tool
from pydantic import PrivateAttr

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import ValidationError

from app.workflow.dsl import FieldDef, FieldType
from app.workflow.models import (
    ConfigError,
    ContractMismatchError,
    ExecutionLog,
    MissingRefError,
    WorkflowValidationError,
)
from app.workflow.nodes.base import set_run_collector
from app.workflow.nodes.react_node import DEFAULT_OUTPUTS, ReactConfig, ReactNode
from app.workflow.ports import NodeDeps
from app.workflow.var_pool import VarPool

pytestmark = pytest.mark.unit

PROVIDER_REF = "acme/gpt-4o"
SECRET_PROMPT = "system-prompt-must-not-be-logged"  # noqa: S105 — dummy sentinel for S15 leak tests


class FakeCollector:
    """Duck-typed run-level collector recording added logs."""

    def __init__(self) -> None:
        """Open an empty log list."""
        self.logs: list[ExecutionLog] = []

    def add(self, log: ExecutionLog) -> None:
        """Record one execution log."""
        self.logs.append(log)


@contextmanager
def collector():
    """Install a fake run collector for the duration of the block."""
    fake = FakeCollector()
    set_run_collector(fake)
    try:
        yield fake
    finally:
        set_run_collector(None)


class FakeTool:
    """Resolved-tool stand-in exposing only the ``name`` attribute the node reads."""

    def __init__(self, name: str) -> None:
        """Store the tool name."""
        self.name = name


class FakeAgent:
    """Stand-in for the compiled create_react_agent graph."""

    def __init__(self, replies: list[Any] | None = None, error: Exception | None = None) -> None:
        """Configure the appended replies or the exception to raise on invoke."""
        self.calls: list[dict[str, Any]] = []
        self.configs: list[Any] = []
        self._replies = [AIMessage(content="final answer")] if replies is None else replies
        self._error = error

    def invoke(self, payload: dict[str, Any], config: Any = None) -> dict[str, Any]:
        """Record the payload and echo it back plus the canned replies."""
        self.calls.append(payload)
        self.configs.append(config)
        if self._error is not None:
            raise self._error
        return {"messages": [*payload.get("messages", []), *self._replies]}


def patch_agent(monkeypatch: pytest.MonkeyPatch, agent: FakeAgent | None = None) -> dict[str, Any]:
    """Replace create_react_agent with a recorder; returns the captured-kwargs dict."""
    captured: dict[str, Any] = {"builds": 0, "agent": agent or FakeAgent()}

    def fake_create(**kwargs: Any) -> FakeAgent:
        captured.update(kwargs)
        captured["builds"] += 1
        return captured["agent"]

    monkeypatch.setattr("app.workflow.nodes.react_node.create_react_agent", fake_create)
    return captured


def make_deps(*, tools: list[Any] | None = None, with_resolver: bool = True, with_factory: bool = True):
    """Build NodeDeps with recording stubs; returns (deps, seen)."""
    seen: dict[str, Any] = {"resolutions": 0}
    resolved = [FakeTool("search")] if tools is None else tools

    def tool_resolver(names: list[str] | None, servers: list[str] | None) -> list[Any]:
        seen["tool_names"] = names
        seen["mcp_servers"] = servers
        seen["resolutions"] += 1
        return list(resolved)

    def chat_model_factory(provider_ref: str, overrides: dict[str, Any]) -> Any:
        seen["provider_ref"] = provider_ref
        seen["overrides"] = overrides
        return object()

    deps = NodeDeps(
        tool_resolver=tool_resolver if with_resolver else None,
        chat_model_factory=chat_model_factory if with_factory else None,
    )
    return deps, seen


def make_node(
    config: dict[str, Any] | None = None,
    inputs: dict[str, Any] | None = None,
    outputs: list[FieldDef] | None = None,
    *,
    key: str = "react1",
    deps: NodeDeps | None = None,
) -> ReactNode:
    """Build a ReactNode with provider_ref config and prompt+tools inputs by default."""
    default_inputs: dict[str, Any] = {"user_prompt": "hello", "tools": ["search"]}
    default_inputs.update(inputs or {})
    node_deps = deps
    if node_deps is None:
        node_deps, _ = make_deps()
    return ReactNode(
        key=key,
        config={"provider_ref": PROVIDER_REF, **(config or {})},
        inputs=default_inputs,
        outputs=outputs,
        deps=node_deps,
    )


def _state(key: str = "react1", /, **channels: Any) -> dict[str, Any]:
    state: dict[str, Any] = {
        "sys": {"trace_id": "tr-1", "run_id": "rn-1"},
        "input": {},
        "config": {},
        "secrets": {},
        "output": {},
        f"nodes__{key}__outputs": {},
        f"nodes__{key}__meta": {},
    }
    state.update(channels)
    return state


def run_node(node: ReactNode, state: dict[str, Any] | None = None) -> dict[str, Any]:
    """Invoke the frozen §4.7 template against a channel-map state."""
    return node.build_runnable().invoke(state if state is not None else _state(node.key))


def outputs_of(result: dict[str, Any], key: str = "react1") -> dict[str, Any]:
    """Pull this node's private outputs channel out of a drain result."""
    return result[f"nodes__{key}__outputs"]


class TestConfig:
    def test_defaults_match_contract(self) -> None:
        """max_iterations defaults to 10 and no MCP server is implied (§4.8)."""
        cfg = ReactConfig()
        assert cfg.max_iterations == 10
        assert cfg.mcp_servers == []
        assert cfg.model_name == "gpt-4o-mini"
        assert cfg.provider_ref is None

    def test_inherits_llm_provider_fields(self) -> None:
        """The react config keeps the llm provider surface (inputs 同 llm)."""
        cfg = ReactConfig(provider_ref=PROVIDER_REF, llm_type="anthropic", temperature=0.2, max_tokens=512)
        assert cfg.llm_type == "anthropic"
        assert cfg.temperature == 0.2
        assert cfg.max_tokens == 512

    @pytest.mark.parametrize("field", ["tools", "system_prompt", "inputs"])
    def test_v1_config_fields_rejected(self, field: str) -> None:
        """v1 config keys moved to inputs; extra='forbid' keeps them out (S14)."""
        with pytest.raises(ValidationError):
            ReactConfig.model_validate({field: ["x"]})

    @pytest.mark.parametrize("value", [0, 101])
    def test_max_iterations_bounds(self, value: int) -> None:
        """max_iterations stays within 1..100."""
        with pytest.raises(ValidationError):
            ReactConfig(max_iterations=value)


class TestConstruction:
    def test_default_outputs_contract(self) -> None:
        """Undeclared outputs materialize the frozen result/messages pair (§4.8)."""
        assert [(f.key, f.type) for f in DEFAULT_OUTPUTS] == [
            ("result", FieldType.str),
            ("messages", FieldType.list),
        ]
        assert [(f.key, f.type) for f in make_node().outputs] == [
            ("result", FieldType.str),
            ("messages", FieldType.list),
        ]

    def test_default_outputs_are_copied(self) -> None:
        """Mutating one node's contract must not touch the module default."""
        node = make_node()
        assert node.outputs is not DEFAULT_OUTPUTS

    def test_explicit_outputs_override(self) -> None:
        """A declared contract replaces the default pair."""
        node = make_node(outputs=[FieldDef(key="result", type=FieldType.str)])
        assert [f.key for f in node.outputs] == ["result"]

    def test_accepts_react_config_instance(self) -> None:
        """An already-built ReactConfig is stored as-is."""
        cfg = ReactConfig(provider_ref=PROVIDER_REF, max_iterations=3)
        node = ReactNode(key="react1", config=cfg, inputs={"user_prompt": "x", "tools": ["a"]}, deps=None)
        assert node._react_config is cfg  # noqa: SLF001

    def test_node_type_and_key(self) -> None:
        node = make_node(key="agent1")
        assert node.key == "agent1"
        assert node.node_type == "react"

    def test_v1_surface_removed(self) -> None:
        """The {key} renderer and the config.inputs dot-path map are gone (§11.1)."""
        node = make_node()
        assert not hasattr(node, "render_template")
        assert not hasattr(node, "_resolve_inputs")


class TestValidateConfig:
    def test_valid_returns_none(self) -> None:
        assert make_node().validate_config() is None

    def test_requires_tools_or_mcp_servers(self) -> None:
        """No tool source at all is a definition error, not a runtime surprise."""
        node = make_node(config={}, inputs={"user_prompt": "x", "tools": None})
        with pytest.raises(WorkflowValidationError, match="tools"):
            node.validate_config()

    def test_mcp_servers_alone_is_enough(self) -> None:
        node = make_node(config={"mcp_servers": ["browser-use"]}, inputs={"user_prompt": "x", "tools": None})
        assert node.validate_config() is None

    def test_tools_literal_must_be_a_list(self) -> None:
        node = make_node(inputs={"tools": 42})
        with pytest.raises(WorkflowValidationError, match="tools"):
            node.validate_config()

    def test_tools_ref_container_accepted(self) -> None:
        """A ref leaf is resolved at runtime, so it passes the static shape check."""
        node = make_node(inputs={"tools": {"ref": ["config", "tools"]}})
        assert node.validate_config() is None

    def test_tools_template_string_accepted(self) -> None:
        node = make_node(inputs={"tools": "${config.tools}"})
        assert node.validate_config() is None

    def test_unknown_message_role_rejected(self) -> None:
        node = make_node(inputs={"messages": [{"role": "wizard", "content": "x"}]})
        with pytest.raises(WorkflowValidationError, match="wizard"):
            node.validate_config()


class TestExecute:
    def test_outputs_match_frozen_contract(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Result is the final message content; messages is the JSON-safe transcript."""
        patch_agent(monkeypatch)
        result = run_node(make_node())
        out = outputs_of(result)
        assert out["result"] == "final answer"
        assert out["messages"][-1] == {"role": "ai", "content": "final answer"}

    def test_messages_are_json_safe_dicts(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Roles are normalized (human -> user) so the transcript can feed an llm node."""
        agent = FakeAgent(replies=[AIMessage(content="final answer")])
        patch_agent(monkeypatch, agent)
        node = make_node(inputs={"user_prompt": "${input.q}", "tools": ["search"]})
        out = outputs_of(run_node(node, _state(input={"q": "hi"})))
        # The shared llm message builder always opens with the (here empty) system slot.
        assert out["messages"][0] == {"role": "system", "content": ""}
        assert out["messages"][1] == {"role": "user", "content": "hi"}
        assert all(isinstance(m, dict) for m in out["messages"])

    def test_empty_transcript_yields_empty_result(self, monkeypatch: pytest.MonkeyPatch) -> None:
        agent = FakeAgent(replies=[])
        patch_agent(monkeypatch, agent)
        node = make_node(inputs={"messages": [], "tools": ["search"]})
        out = outputs_of(run_node(node))
        assert out["result"] == ""
        assert out["messages"] == []

    def test_drains_private_channels_only(self, monkeypatch: pytest.MonkeyPatch) -> None:
        patch_agent(monkeypatch)
        state = _state(input={"q": "hi"})
        before = {k: dict(v) if isinstance(v, dict) else v for k, v in state.items()}
        result = run_node(make_node(), state)
        assert set(result) == {"nodes__react1__outputs", "nodes__react1__meta"}
        assert "finished_at" in result["nodes__react1__meta"]
        assert state == before

    def test_default_message_pair_is_system_then_human(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured = patch_agent(monkeypatch)
        node = make_node(inputs={"system_prompt": f"be brief {SECRET_PROMPT}", "user_prompt": "hello"})
        run_node(node)
        sent = captured["agent"].calls[0]["messages"]
        assert isinstance(sent[0], SystemMessage)
        assert sent[0].content == f"be brief {SECRET_PROMPT}"
        assert isinstance(sent[1], HumanMessage)
        assert sent[1].content == "hello"

    def test_messages_escape_hatch_wins(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured = patch_agent(monkeypatch)
        node = make_node(inputs={"messages": [{"role": "user", "content": "${input.q}"}]})
        run_node(node, _state(input={"q": "ping"}))
        sent = captured["agent"].calls[0]["messages"]
        assert len(sent) == 1
        assert isinstance(sent[0], HumanMessage)
        assert sent[0].content == "ping"

    def test_no_global_state_messages_read(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A legacy top-level messages key is never picked up (§10 gate)."""
        captured = patch_agent(monkeypatch)
        state = _state()
        state["messages"] = [HumanMessage(content="leaked")]
        run_node(make_node(), state)
        sent = captured["agent"].calls[0]["messages"]
        assert all(getattr(m, "content", None) != "leaked" for m in sent)

    def test_tool_names_from_template(self, monkeypatch: pytest.MonkeyPatch) -> None:
        patch_agent(monkeypatch)
        deps, seen = make_deps()
        node = make_node(inputs={"tools": ["${input.tool_name}"]}, deps=deps)
        run_node(node, _state(input={"tool_name": "web-search"}))
        assert seen["tool_names"] == ["web-search"]

    def test_tool_names_from_ref(self, monkeypatch: pytest.MonkeyPatch) -> None:
        patch_agent(monkeypatch)
        deps, seen = make_deps()
        node = make_node(inputs={"tools": {"ref": ["config", "tools"]}}, deps=deps)
        run_node(node, _state(config={"tools": ["a", "b"]}))
        assert seen["tool_names"] == ["a", "b"]

    def test_missing_tool_ref_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        patch_agent(monkeypatch)
        deps, _ = make_deps()
        node = make_node(inputs={"tools": {"ref": ["config", "absent"]}}, deps=deps)
        with pytest.raises(MissingRefError):
            run_node(node)

    def test_non_string_tool_name_rejected(self, monkeypatch: pytest.MonkeyPatch) -> None:
        patch_agent(monkeypatch)
        deps, _ = make_deps()
        node = make_node(inputs={"tools": [7]}, deps=deps)
        with pytest.raises(WorkflowValidationError, match="tools"):
            run_node(node)

    def test_mcp_servers_passed_to_resolver(self, monkeypatch: pytest.MonkeyPatch) -> None:
        patch_agent(monkeypatch)
        deps, seen = make_deps()
        node = make_node(config={"mcp_servers": ["browser-use"]}, deps=deps)
        run_node(node)
        assert seen["mcp_servers"] == ["browser-use"]
        assert seen["tool_names"] == ["search"]

    def test_tool_names_none_when_only_mcp_servers(self, monkeypatch: pytest.MonkeyPatch) -> None:
        patch_agent(monkeypatch)
        deps, seen = make_deps()
        node = make_node(config={"mcp_servers": ["browser-use"]}, inputs={"tools": None}, deps=deps)
        run_node(node)
        assert seen["tool_names"] is None

    def test_recursion_limit_is_double_max_iterations(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured = patch_agent(monkeypatch)
        run_node(make_node(config={"max_iterations": 3}))
        assert captured["agent"].configs[0]["recursion_limit"] == 6

    def test_model_comes_from_injected_factory(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured = patch_agent(monkeypatch)
        deps, seen = make_deps()
        node = make_node(config={"temperature": 0.1}, deps=deps)
        run_node(node)
        assert seen["provider_ref"] == PROVIDER_REF
        assert seen["overrides"]["temperature"] == 0.1
        assert captured["model"] is not None
        assert [tool.name for tool in captured["tools"]] == ["search"]

    def test_missing_tool_resolver_is_config_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        patch_agent(monkeypatch)
        deps, _ = make_deps(with_resolver=False)
        with pytest.raises(ConfigError, match="tool_resolver"):
            run_node(make_node(deps=deps))

    def test_missing_chat_model_factory_is_config_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        patch_agent(monkeypatch)
        deps, _ = make_deps(with_factory=False)
        with pytest.raises(ConfigError, match="chat_model_factory"):
            run_node(make_node(deps=deps))

    def test_empty_tool_resolution_is_config_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        patch_agent(monkeypatch)
        deps, _ = make_deps(tools=[])
        with pytest.raises(ConfigError, match="tool"):
            run_node(make_node(deps=deps))

    def test_agent_built_per_execution(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """V-15: nothing is memoized across runs, so the agent is rebuilt each time."""
        captured = patch_agent(monkeypatch)
        node = make_node()
        run_node(node)
        run_node(node)
        assert captured["builds"] == 2

    def test_agent_failure_propagates(self, monkeypatch: pytest.MonkeyPatch) -> None:
        patch_agent(monkeypatch, FakeAgent(error=RuntimeError("boom")))
        deps, seen = make_deps()
        with pytest.raises(RuntimeError, match="boom"):
            run_node(make_node(deps=deps))
        assert seen["resolutions"] == 1

    def test_narrowed_declared_outputs_gate_extra_keys(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The frozen §4.7 template still enforces a narrowed contract."""
        patch_agent(monkeypatch)
        node = make_node(outputs=[FieldDef(key="result", type=FieldType.str)])
        with pytest.raises(ContractMismatchError, match="unexpected keys"):
            run_node(node)


class TestLogging:
    def test_success_log_is_summary_only(self, monkeypatch: pytest.MonkeyPatch) -> None:
        patch_agent(monkeypatch)
        node = make_node(inputs={"system_prompt": SECRET_PROMPT, "user_prompt": "hello"})
        with collector() as fake:
            run_node(node)
        log = fake.logs[0]
        assert log.node_name == "react1"
        assert log.node_type == "react"
        assert log.input_data == {
            "provider_ref": PROVIDER_REF,
            "tool_count": 1,
            "tools": ["search"],
            "max_iterations": 10,
            "message_count": 2,
        }
        assert log.output_data == {"model": "gpt-4o-mini", "message_count": 3}
        assert log.error is None
        assert SECRET_PROMPT not in log.model_dump_json()

    def test_failure_log_records_error_without_leaking_prompt(self, monkeypatch: pytest.MonkeyPatch) -> None:
        patch_agent(monkeypatch, FakeAgent(error=RuntimeError("boom")))
        node = make_node(inputs={"system_prompt": SECRET_PROMPT, "user_prompt": "hello"})
        with collector() as fake, pytest.raises(RuntimeError, match="boom"):
            run_node(node)
        log = fake.logs[0]
        assert "boom" in str(log.error)
        assert SECRET_PROMPT not in log.model_dump_json()

    def test_runs_without_collector(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """No collector installed -> logging is a no-op, execution still succeeds."""
        patch_agent(monkeypatch)
        set_run_collector(None)
        assert outputs_of(run_node(make_node()))["result"] == "final answer"


class _RetryableModelError(Exception):
    status_code = 503


class _ToolThenTransientModel(BaseChatModel):
    _calls: int = PrivateAttr(default=0)

    @property
    def _llm_type(self) -> str:
        return "test"

    def bind_tools(self, tools: Any, **kwargs: Any) -> Any:
        return self

    def _generate(self, messages: Any, stop: Any = None, run_manager: Any = None, **kwargs: Any) -> ChatResult:
        self._calls += 1
        if self._calls == 2:
            raise _RetryableModelError("temporary")
        answer = AIMessage(content="done", response_metadata={"model_name": "actual-react-model"})
        if self._calls == 1:
            answer = AIMessage(
                content="", tool_calls=[{"name": "record_once", "args": {}, "id": "call-1", "type": "tool_call"}]
            )
        return ChatResult(generations=[ChatGeneration(message=answer)])


def test_react_retries_model_only_without_replaying_tool(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the real graph: failure after a tool must retry the model, not replay the tool."""
    calls: list[str] = []

    @tool
    def record_once() -> str:
        """Record a side effect."""
        calls.append("tool")
        return "recorded"

    model = _ToolThenTransientModel()
    sleeps: list[float] = []
    monkeypatch.setattr("tenacity.nap.sleep", sleeps.append)
    deps = NodeDeps(
        chat_model_factory=lambda ref, overrides: model, tool_resolver=lambda names, servers: [record_once]
    )
    node = make_node(config={"max_retries": 1}, deps=deps)
    with collector() as audit:
        result = node.execute(VarPool({}))
    assert result["result"] == "done"
    assert calls == ["tool"]
    assert model._calls == 3
    assert sleeps == [1.0]
    assert audit.logs[-1].output_data["model"] == "actual-react-model"


class _CanonicalToolsModel(BaseChatModel):
    _calls: int = PrivateAttr(default=0)
    _bound_names: list[str] = PrivateAttr(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "offline_canonical_tools"

    def bind_tools(self, tools: Any, **kwargs: Any) -> Any:
        self._bound_names = [entry.name for entry in tools]
        return self

    def _generate(self, messages: Any, stop: Any = None, run_manager: Any = None, **kwargs: Any) -> ChatResult:
        self._calls += 1
        answer = AIMessage(content="done")
        if self._calls == 1:
            answer = AIMessage(
                content="",
                tool_calls=[
                    {"name": name, "args": {}, "id": f"call-{index}", "type": "tool_call"}
                    for index, name in enumerate(self._bound_names)
                ],
            )
        return ChatResult(generations=[ChatGeneration(message=answer)])


def test_canonical_resource_selections_reach_resolver_and_execute_distinct_fake_tools() -> None:
    """Exercise the real graph with two server-qualified echo tools and one builtin."""
    executed: list[str] = []
    received: list[tuple[list[str] | None, list[str] | None]] = []

    def fake_tool(name: str) -> StructuredTool:
        def invoke() -> str:
            executed.append(name)
            return name

        return StructuredTool.from_function(invoke, name=name, description="Offline tool")

    tool_index = {name: fake_tool(name) for name in ["alpha__echo", "beta__echo", "builtin"]}

    def resolver(names: list[str] | None, servers: list[str] | None) -> list[Any]:
        received.append((names, servers))
        selected = list(names or [])
        if "beta" in (servers or []):
            selected.append("beta__echo")
        return [tool_index[name] for name in dict.fromkeys(selected)]

    model = _CanonicalToolsModel()
    deps = NodeDeps(chat_model_factory=lambda ref, overrides: model, tool_resolver=resolver)
    node = make_node(
        config={"mcp_servers": ["beta"], "max_iterations": 5, "max_retries": 0},
        inputs={"tools": ["alpha__echo", "builtin", "beta__echo"]},
        deps=deps,
    )
    result = node.execute(VarPool({}))
    assert received == [(["alpha__echo", "builtin", "beta__echo"], ["beta"])]
    assert sorted(executed) == ["alpha__echo", "beta__echo", "builtin"]
    assert model._bound_names == ["alpha__echo", "builtin", "beta__echo"]
    assert result["result"] == "done"

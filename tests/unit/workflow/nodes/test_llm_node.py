"""Unit tests for app.workflow.nodes.llm_node (spec-p2 TC-P2-06, CONTRACT §4.7/§4.8, V-13/V-15).

Covers the v2 prompt-explicit message construction (inputs.system_prompt /
user_prompt / messages escape hatch), the frozen outputs contract
(response/model/tokens) and the preserved v1 behaviors: AD-03 tenacity retry,
AD-12 env resolution, S20 provider_ref injection, H6 summary-only logs.
Zero network and zero real LLM calls: clients come from an injected fake
factory or patched module constructors.
"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, current_thread
from typing import Any

import pytest
import tenacity
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import ValidationError

from app.workflow.dsl import FieldDef, Node
from app.workflow.node_types import check_node_static
from app.workflow.models import ConfigError, LLMNodeError
from app.workflow.nodes.llm_node import DEFAULT_OUTPUTS, LLMConfig, LLMNode
from app.workflow.ports import NodeDeps

pytestmark = pytest.mark.unit

DUMMY_KEY = "sk-dummy-test-key-spec04"


class FakeLLM:
    """Fake chat model recording invoke calls; supports side_effect sequences."""

    def __init__(self, side_effect: list[Any] | None = None) -> None:
        """Record calls; optionally replay a side_effect sequence."""
        self.calls: list[list[Any]] = []
        self.side_effect = list(side_effect) if side_effect is not None else []

    def invoke(self, messages: list[Any], config: Any = None) -> Any:
        self.calls.append(list(messages))
        if self.side_effect:
            item = self.side_effect.pop(0)
            if isinstance(item, BaseException):
                raise item
            return item
        return AIMessage(content="hi")


class FakeStatusError(Exception):
    """Stand-in for SDK APIStatusError carrying a status_code attribute (EXP-L3)."""

    def __init__(self, message: str, status_code: int) -> None:
        """Store the status code the retry predicate inspects."""
        super().__init__(message)
        self.status_code = status_code


class FakeCollector:
    """Duck-typed run-level collector recording added logs."""

    def __init__(self) -> None:
        """Open an empty log list."""
        self.logs: list[Any] = []

    def add(self, log: Any) -> None:
        self.logs.append(log)


def make_fake_deps(fake: FakeLLM) -> NodeDeps:
    """NodeDeps whose chat_model_factory always returns the given fake client."""

    def factory(ref: str, overrides: dict[str, Any]) -> FakeLLM:
        return fake

    return NodeDeps(chat_model_factory=factory, workflow_runner=None)


def make_node(
    config: dict[str, Any] | None = None,
    inputs: dict[str, Any] | None = None,
    *,
    outputs: list[FieldDef] | None = None,
    deps: NodeDeps | None = None,
    key: str = "llm1",
) -> LLMNode:
    """Build an LLMNode with a provider_ref default so the fake factory serves it."""
    cfg = {"provider_ref": "acme/gpt-4o", **(config or {})}
    return LLMNode(key=key, config=cfg, inputs=inputs or {}, outputs=outputs, deps=deps)


def _state(key: str = "llm1", **channels: Any) -> dict[str, Any]:
    state = {
        "sys": {"trace_id": "tr-1", "run_id": "rn-1"},
        "input": {},
        "config": {},
        "secrets": {},
        "output": {},
        "nodes__" + key + "__outputs": {},
        "nodes__" + key + "__meta": {},
    }
    state.update(channels)
    return state


def run_node(node: LLMNode, state: dict[str, Any] | None = None) -> dict[str, Any]:
    """Invoke the frozen build_runnable template against a channel-map state."""
    return node.build_runnable().invoke(state if state is not None else _state(node.key))


def patch_sleep(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Monkeypatch tenacity.nap.sleep, returning the recorded delay sequence (AD-03)."""
    delays: list[float] = []
    monkeypatch.setattr(tenacity.nap, "sleep", lambda seconds: delays.append(seconds))
    return delays


class TestConfig:
    def test_temperature_out_of_range(self) -> None:
        with pytest.raises(ValidationError):
            LLMConfig(temperature=3)

    def test_extra_forbid_rejects_unknown(self) -> None:
        with pytest.raises(ValidationError):
            LLMConfig.model_validate({"unknown_field": "x"})

    def test_no_plaintext_api_key_field(self) -> None:
        assert "api_key" not in LLMConfig.model_fields

    def test_system_prompt_lives_in_inputs_not_config(self) -> None:
        assert "system_prompt" not in LLMConfig.model_fields
        with pytest.raises(ValidationError):
            LLMConfig.model_validate({"system_prompt": "be brief"})

    def test_default_outputs_contract_registered(self) -> None:
        keys = {field.key: field for field in DEFAULT_OUTPUTS}
        assert keys["response"].type == "str"
        assert keys["model"].type == "str"
        assert keys["tokens"].type == "object"
        assert [sub.key for sub in keys["tokens"].fields or []] == ["in", "out", "total"]

    def test_validate_config_rejects_empty_model_name(self) -> None:
        node = make_node({"model_name": ""})
        with pytest.raises(ValueError, match="model_name"):
            node.validate_config()

    def test_validate_config_passes_and_returns_none(self) -> None:
        assert make_node().validate_config() is None

    def test_validate_config_rejects_unknown_message_role(self) -> None:
        node = make_node(inputs={"messages": [{"role": "wizard", "content": "x"}]})
        with pytest.raises(ValueError, match="wizard"):
            node.validate_config()


class TestEnvResolution:
    def test_missing_api_key_names_env_var_only(self, monkeypatch: pytest.MonkeyPatch) -> None:
        dummy = "sk-previously-set-value-xyz"
        monkeypatch.setenv("OPENAI_API_KEY", dummy)
        monkeypatch.delenv("OPENAI_API_KEY")
        node = make_node({"provider_ref": None})
        with pytest.raises(ConfigError) as exc_info:
            node._resolve_api_key()  # noqa: SLF001 — exercising frozen contract method
        message = str(exc_info.value)
        assert "OPENAI_API_KEY" in message
        assert dummy not in message

    def test_api_key_env_override(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("CUSTOM_KEY", DUMMY_KEY)
        node = make_node({"provider_ref": None, "api_key_env": "CUSTOM_KEY"})
        assert node._resolve_api_key() == DUMMY_KEY  # noqa: SLF001
        monkeypatch.delenv("CUSTOM_KEY")
        with pytest.raises(ConfigError, match="CUSTOM_KEY"):
            node._resolve_api_key()  # noqa: SLF001

    def test_anthropic_default_env_name(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("ANTHROPIC_API_KEY", DUMMY_KEY)
        node = make_node({"provider_ref": None, "llm_type": "anthropic"})
        assert node._resolve_api_key() == DUMMY_KEY  # noqa: SLF001

    def test_base_url_resolution_priority(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("OPENAI_BASE_URL", "https://default.example.com/v1")
        node = make_node({"provider_ref": None, "base_url": "https://explicit.example.com/v1"})
        assert node._resolve_base_url() == "https://explicit.example.com/v1"  # noqa: SLF001

        node = make_node({"provider_ref": None, "base_url_env": "CUSTOM_BASE_URL"})
        monkeypatch.setenv("CUSTOM_BASE_URL", "https://custom.example.com/v1")
        assert node._resolve_base_url() == "https://custom.example.com/v1"  # noqa: SLF001

        node = make_node({"provider_ref": None})
        assert node._resolve_base_url() == "https://default.example.com/v1"  # noqa: SLF001

        node = make_node({"provider_ref": None, "llm_type": "anthropic"})
        assert node._resolve_base_url() is None  # noqa: SLF001


class TestMessageConstruction:
    def test_default_pair_is_system_then_human(self) -> None:
        fake = FakeLLM()
        node = make_node(
            inputs={"system_prompt": "be brief", "user_prompt": "hello"},
            deps=make_fake_deps(fake),
        )
        result = run_node(node)
        received = fake.calls[0]
        assert len(received) == 2
        assert isinstance(received[0], SystemMessage)
        assert received[0].content == "be brief"
        assert isinstance(received[1], HumanMessage)
        assert received[1].content == "hello"
        assert result["nodes__llm1__outputs"]["response"] == "hi"

    def test_prompts_accept_refs_and_templates(self) -> None:
        fake = FakeLLM()
        node = make_node(
            inputs={
                "system_prompt": {"ref": ["input", "role"]},
                "user_prompt": "question: ${input.question}",
            },
            deps=make_fake_deps(fake),
        )
        state = _state(input={"role": "analyst", "question": "why"})
        run_node(node, state)
        received = fake.calls[0]
        assert received[0].content == "analyst"
        assert received[1].content == "question: why"

    def test_no_implicit_global_messages_are_read(self) -> None:
        fake = FakeLLM()
        node = make_node(
            inputs={"system_prompt": "s", "user_prompt": "u"},
            deps=make_fake_deps(fake),
        )
        state = _state()
        state["sys"]["messages"] = [HumanMessage(content="ghost")]
        run_node(node, state)
        contents = [str(message.content) for message in fake.calls[0]]
        assert contents == ["s", "u"]
        assert "ghost" not in contents

    def test_messages_escape_hatch_follows_declared_order(self) -> None:
        fake = FakeLLM()
        node = make_node(
            inputs={
                "messages": [
                    {"role": "system", "content": "first"},
                    {"role": "user", "content": "second"},
                    {"role": "ai", "content": "third"},
                    {"role": "assistant", "content": "fourth"},
                ]
            },
            deps=make_fake_deps(fake),
        )
        run_node(node)
        received = fake.calls[0]
        assert [type(message) for message in received] == [SystemMessage, HumanMessage, AIMessage, AIMessage]
        assert [message.content for message in received] == ["first", "second", "third", "fourth"]

    def test_messages_escape_hatch_resolves_values(self) -> None:
        fake = FakeLLM()
        node = make_node(
            inputs={"messages": [{"role": "user", "content": "${input.question}"}]},
            deps=make_fake_deps(fake),
        )
        state = _state(input={"question": "resolved"})
        run_node(node, state)
        assert fake.calls[0][0].content == "resolved"

    def test_messages_escape_hatch_overrides_default_pair(self) -> None:
        fake = FakeLLM()
        node = make_node(
            inputs={
                "system_prompt": "ignored",
                "user_prompt": "ignored-too",
                "messages": [{"role": "user", "content": "only"}],
            },
            deps=make_fake_deps(fake),
        )
        run_node(node)
        assert [message.content for message in fake.calls[0]] == ["only"]


class TestOutputs:
    def test_execute_returns_frozen_output_keys(self) -> None:
        usage = {"input_tokens": 3, "output_tokens": 4, "total_tokens": 7}
        fake = FakeLLM(side_effect=[AIMessage(content="from-provider", usage_metadata=usage)])
        node = make_node(inputs={"user_prompt": "hi"}, deps=make_fake_deps(fake))
        result = run_node(node)
        outputs = result["nodes__llm1__outputs"]
        assert outputs["response"] == "from-provider"
        assert outputs["model"] == "gpt-4o-mini"
        assert outputs["tokens"] == {"in": 3, "out": 4, "total": 7}

    def test_missing_usage_metadata_yields_zero_tokens(self) -> None:
        fake = FakeLLM()
        node = make_node(inputs={"user_prompt": "hi"}, deps=make_fake_deps(fake))
        result = run_node(node)
        assert result["nodes__llm1__outputs"]["tokens"] == {"in": 0, "out": 0, "total": 0}

    def test_template_writes_meta_finished_at(self) -> None:
        fake = FakeLLM()
        node = make_node(inputs={"user_prompt": "hi"}, deps=make_fake_deps(fake))
        result = run_node(node)
        assert result["nodes__llm1__meta"]["finished_at"]

    def test_execute_rejects_missing_user_prompt(self) -> None:
        fake = FakeLLM()
        node = make_node(inputs={"system_prompt": "only-system"}, deps=make_fake_deps(fake))
        with pytest.raises(ValueError, match="user_prompt"):
            run_node(node)
        assert fake.calls == []

    def test_missing_system_prompt_degrades_to_empty_string(self) -> None:
        fake = FakeLLM()
        node = make_node(inputs={"user_prompt": "solo"}, deps=make_fake_deps(fake))
        run_node(node)
        received = fake.calls[0]
        assert len(received) == 2
        assert isinstance(received[0], SystemMessage)
        assert received[0].content == ""
        assert received[1].content == "solo"


class TestRetry:
    def test_retry_on_429_then_success(self, monkeypatch: pytest.MonkeyPatch) -> None:
        delays = patch_sleep(monkeypatch)
        fake = FakeLLM(
            side_effect=[
                FakeStatusError("Error code: 429 - rate limit", 429),
                FakeStatusError("Error code: 429 - rate limit", 429),
                AIMessage(content="ok"),
            ]
        )
        node = make_node(inputs={"user_prompt": "hi"}, deps=make_fake_deps(fake))
        result = run_node(node)
        assert result["nodes__llm1__outputs"]["response"] == "ok"
        assert len(fake.calls) == 3
        assert delays == [1.0, 2.0]

    def test_retry_on_5xx(self, monkeypatch: pytest.MonkeyPatch) -> None:
        delays = patch_sleep(monkeypatch)
        fake = FakeLLM(side_effect=[FakeStatusError("Error code: 500", 500), AIMessage(content="ok")])
        node = make_node(inputs={"user_prompt": "hi"}, deps=make_fake_deps(fake))
        result = run_node(node)
        assert result["nodes__llm1__outputs"]["response"] == "ok"
        assert len(fake.calls) == 2
        assert delays == [1.0]

    def test_non_rate_limit_error_no_retry(self, monkeypatch: pytest.MonkeyPatch) -> None:
        delays = patch_sleep(monkeypatch)
        fake = FakeLLM(side_effect=[FakeStatusError("Error code: 400 - bad request", 400)])
        node = make_node(inputs={"user_prompt": "hi"}, deps=make_fake_deps(fake))
        with pytest.raises(LLMNodeError, match="bad request"):
            node._invoke_with_retry(fake, [HumanMessage(content="hello")])  # noqa: SLF001
        assert len(fake.calls) == 1
        assert delays == []

    def test_retry_exhausted_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        delays = patch_sleep(monkeypatch)
        fake = FakeLLM(side_effect=[FakeStatusError("Error code: 429", 429)] * 3)
        node = make_node({"max_retries": 2}, inputs={"user_prompt": "hi"}, deps=make_fake_deps(fake))
        with pytest.raises(LLMNodeError, match="3 attempts"):
            node._invoke_with_retry(fake, [HumanMessage(content="hello")])  # noqa: SLF001
        assert len(fake.calls) == 3
        assert delays == [1.0, 2.0]

    def test_retry_respects_custom_base_delay(self, monkeypatch: pytest.MonkeyPatch) -> None:
        delays = patch_sleep(monkeypatch)
        fake = FakeLLM(side_effect=[FakeStatusError("429", 429)] * 3)
        node = make_node(
            {"max_retries": 2, "retry_base_delay": 0.5},
            inputs={"user_prompt": "hi"},
            deps=make_fake_deps(fake),
        )
        with pytest.raises(LLMNodeError):
            node._invoke_with_retry(fake, [HumanMessage(content="hello")])  # noqa: SLF001
        assert delays == [0.5, 1.0]

    def test_invoke_failure_records_error_log(self) -> None:
        from app.workflow.nodes.base import set_run_collector

        collector = FakeCollector()
        token = set_run_collector(collector)
        try:
            fake = FakeLLM(side_effect=[FakeStatusError("Error code: 400", 400)])
            node = make_node(inputs={"user_prompt": "hi"}, deps=make_fake_deps(fake))
            with pytest.raises(LLMNodeError):
                run_node(node)
        finally:
            set_run_collector(None)
            del token
        assert len(collector.logs) == 1
        assert collector.logs[0].error is not None
        assert "400" in collector.logs[0].error


class TestClientConstruction:
    def test_openai_client_construction_params(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("OPENAI_API_KEY", DUMMY_KEY)
        monkeypatch.setenv("OPENAI_BASE_URL", "https://proxy.example.com/v1")
        captured: dict[str, Any] = {}

        def fake_ctor(**kwargs: Any) -> FakeLLM:
            captured.update(kwargs)
            return FakeLLM()

        monkeypatch.setattr("app.workflow.nodes.llm_node.ChatOpenAI", fake_ctor)
        node = make_node({"provider_ref": None, "extra_params": {"seed": 7}})
        node._build_client()  # noqa: SLF001
        assert captured["api_key"] == DUMMY_KEY
        assert captured["base_url"] == "https://proxy.example.com/v1"
        assert captured["max_retries"] == 0
        assert captured["model"] == "gpt-4o-mini"
        assert captured["model_kwargs"] == {"seed": 7}

    def test_anthropic_branch_uses_safe_default_max_tokens(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("ANTHROPIC_API_KEY", DUMMY_KEY)
        captured: dict[str, Any] = {}

        def fake_ctor(**kwargs: Any) -> FakeLLM:
            captured.update(kwargs)
            return FakeLLM()

        monkeypatch.setattr("app.workflow.nodes.llm_node.ChatAnthropic", fake_ctor)
        node = make_node({"provider_ref": None, "llm_type": "anthropic", "model_name": "claude-x"})
        node._build_client()  # noqa: SLF001
        assert captured["model"] == "claude-x"
        assert captured["api_key"] == DUMMY_KEY
        assert captured["max_tokens"] == 4096
        assert captured["max_retries"] == 0

    def test_no_cross_run_instance_state(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("OPENAI_API_KEY", DUMMY_KEY)
        fake = FakeLLM()
        node = make_node({"provider_ref": None}, inputs={"user_prompt": "hi"})
        monkeypatch.setattr("app.workflow.nodes.llm_node.ChatOpenAI", lambda **kwargs: fake)
        before = set(vars(node))
        run_node(node)
        run_node(node)
        assert set(vars(node)) == before
        assert len(fake.calls) == 2


class TestProviderRef:
    def test_factory_result_used_with_overrides(self) -> None:
        sentinel = FakeLLM()
        captured: dict[str, Any] = {}

        def fake_factory(ref: str, overrides: dict[str, Any]) -> FakeLLM:
            captured["ref"] = ref
            captured["overrides"] = overrides
            return sentinel

        node = make_node(
            {"temperature": 0.3, "max_tokens": 256},
            inputs={"user_prompt": "hi"},
            deps=NodeDeps(chat_model_factory=fake_factory),
        )
        result = run_node(node)
        assert captured["ref"] == "acme/gpt-4o"
        assert captured["overrides"] == {"temperature": 0.3, "max_tokens": 256}
        assert result["nodes__llm1__outputs"]["response"] == "hi"

    def test_unset_max_tokens_omitted_from_overrides(self) -> None:
        captured: dict[str, Any] = {}

        def fake_factory(ref: str, overrides: dict[str, Any]) -> FakeLLM:
            captured["overrides"] = overrides
            return FakeLLM()

        node = make_node(inputs={"user_prompt": "hi"}, deps=NodeDeps(chat_model_factory=fake_factory))
        run_node(node)
        assert captured["overrides"] == {"temperature": 0.7}
        assert "max_tokens" not in captured["overrides"]

    def test_provider_ref_without_factory_raises_config_error(self) -> None:
        node = make_node({}, inputs={"user_prompt": "hi"}, deps=None)
        with pytest.raises(ConfigError) as excinfo:
            run_node(node)
        message = str(excinfo.value)
        assert "acme/gpt-4o" in message
        assert "llm1" in message
        assert DUMMY_KEY not in message

    def test_provider_ref_path_bypasses_env_constructors(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)

        def boom(**kwargs: Any) -> FakeLLM:
            raise AssertionError("env-path client constructor must not be called")

        monkeypatch.setattr("app.workflow.nodes.llm_node.ChatOpenAI", boom)
        monkeypatch.setattr("app.workflow.nodes.llm_node.ChatAnthropic", boom)
        node = make_node(inputs={"user_prompt": "hi"}, deps=make_fake_deps(FakeLLM()))
        assert run_node(node)["nodes__llm1__outputs"]["response"] == "hi"

    def test_no_provider_ref_keeps_env_path_despite_factory(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("OPENAI_API_KEY", DUMMY_KEY)
        captured: dict[str, Any] = {}

        def fake_ctor(**kwargs: Any) -> FakeLLM:
            captured.update(kwargs)
            return FakeLLM()

        def fail_factory(ref: str, overrides: dict[str, Any]) -> FakeLLM:
            raise AssertionError("factory must not be called without provider_ref")

        monkeypatch.setattr("app.workflow.nodes.llm_node.ChatOpenAI", fake_ctor)
        node = make_node(
            {"provider_ref": None, "model_name": "gpt-4o-mini"},
            inputs={"user_prompt": "hi"},
            deps=NodeDeps(chat_model_factory=fail_factory),
        )
        run_node(node)
        assert captured["model"] == "gpt-4o-mini"
        assert captured["api_key"] == DUMMY_KEY


class TestLogsAndIsolation:
    def test_success_log_is_summary_only(self) -> None:
        from app.workflow.nodes.base import set_run_collector

        collector = FakeCollector()
        token = set_run_collector(collector)
        try:
            fake = FakeLLM()
            node = make_node(inputs={"user_prompt": "hello"}, deps=make_fake_deps(fake))
            run_node(node)
        finally:
            set_run_collector(None)
            del token
        assert len(collector.logs) == 1
        log = collector.logs[0]
        assert log.node_name == "llm1"
        assert log.input_data == {"message_count": 2, "model": "gpt-4o-mini"}
        assert log.execution_time_ms >= 0
        assert log.error is None

    def test_no_secret_or_state_leak_in_logs(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from app.workflow.nodes.base import set_run_collector

        secret_value = "sk-super-secret-value-leak-check"  # noqa: S105 — dummy sentinel
        monkeypatch.setenv("OPENAI_API_KEY", secret_value)
        state_payload = "confidential-state-payload-marker"
        collector = FakeCollector()
        token = set_run_collector(collector)
        try:
            fake = FakeLLM()
            node = make_node(inputs={"user_prompt": state_payload}, deps=make_fake_deps(fake))
            run_node(node, _state(extra={"marker": state_payload}))
        finally:
            set_run_collector(None)
            del token
        assert collector.logs
        for log in collector.logs:
            serialized = log.model_dump_json()
            assert secret_value not in serialized
            assert state_payload not in serialized

    def test_no_instance_log_history(self) -> None:
        fake = FakeLLM()
        node = make_node(inputs={"user_prompt": "hi"}, deps=make_fake_deps(fake))
        run_node(node)
        assert not hasattr(node, "get_execution_history")
        assert not hasattr(node, "_execution_history")


class TestEngineImportGuard:
    def test_engine_modules_stay_free_of_host_imports(self) -> None:
        import re
        from pathlib import Path

        entry_layer = {"api.py", "auth.py", "security.py"}
        pattern = re.compile(r"^\s*(?:from|import)\s+app\.(?:core|services|api)\b", re.MULTILINE)
        root = Path(__file__).resolve().parents[4] / "app" / "workflow"
        scanned: set[str] = set()
        for path in sorted(root.rglob("*.py")):
            if path.name in entry_layer:
                continue
            relative = str(path.relative_to(root))
            scanned.add(relative)
            source = path.read_text(encoding="utf-8")
            assert not pattern.search(source), f"{relative} must not import app.core/app.services/app.api"
        assert {"registry.py", "graph_builder.py", "nodes/subworkflow_node.py"} <= scanned
        assert len(scanned) >= 20


@pytest.mark.parametrize("llm_type", ["openai", "anthropic"])
def test_explicit_generation_parameters_are_applied(llm_type: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Spec 01: zero is explicit, not a default, on both environment clients."""
    captured: dict[str, Any] = {}
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake")
    monkeypatch.setattr("app.workflow.nodes.llm_node.ChatOpenAI", lambda **kwargs: captured.update(kwargs))
    monkeypatch.setattr("app.workflow.nodes.llm_node.ChatAnthropic", lambda **kwargs: captured.update(kwargs))
    node = make_node(
        config={
            "provider_ref": None,
            "llm_type": llm_type,
            "temperature": 0,
            "max_tokens": 0,
            "top_p": 0,
            "extra_params": {"seed": 17},
        }
    )
    node._build_client()
    assert captured["temperature"] == 0
    assert captured["max_tokens"] == 0
    assert captured["top_p"] == 0
    assert captured["model_kwargs"] == {"seed": 17}
    assert captured["max_retries"] == 0


def test_provider_generation_params_and_actual_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    """Provider response identity wins over the editor's stale model hint."""
    recorded: dict[str, Any] = {}
    fake = FakeLLM([AIMessage(content="ok", response_metadata={"model_name": "actual-model"})])

    def factory(reference: str, overrides: dict[str, Any]) -> FakeLLM:
        recorded.update(overrides)
        return fake

    node = make_node(
        config={"top_p": 0, "extra_params": {"seed": 17}},
        inputs={"user_prompt": "hi"},
        deps=NodeDeps(chat_model_factory=factory),
    )
    result = run_node(node)
    assert recorded == {"temperature": 0.7, "top_p": 0, "seed": 17}
    assert result["nodes__llm1__outputs"]["model"] == "actual-model"


@pytest.mark.parametrize("extra", [{"api_key": "bad"}, {"max_retries": 4}, {"temperature": 0.1}])
def test_extra_parameters_cannot_override_reserved_or_duplicate_fields(extra: dict[str, Any]) -> None:
    """New submissions diagnose conflicts without tightening old snapshot assembly."""
    declaration = Node(key="llm1", type="llm", config={"extra_params": extra})
    issues = check_node_static(declaration, mode="submission")
    assert any(issue.path == ("config", "extra_params", next(iter(extra))) for issue in issues)
    assert check_node_static(declaration, mode="snapshot") == []


def test_concurrent_invocations_do_not_share_resolved_model_identity() -> None:
    """Two overlapping invocations of the same node keep their client identity local."""
    barrier = Barrier(2)

    class Client:
        def __init__(self) -> None:
            self.model_name = current_thread().name

        def invoke(self, messages: Any, config: Any = None) -> AIMessage:
            barrier.wait(timeout=5)
            return AIMessage(content=self.model_name)

    node = make_node(inputs={"user_prompt": "hi"}, deps=NodeDeps(chat_model_factory=lambda ref, overrides: Client()))
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(run_node, node) for _ in range(2)]
        outputs = [future.result()["nodes__llm1__outputs"] for future in futures]
    assert outputs[0]["model"] != outputs[1]["model"]
    assert all(output["model"] == output["response"] for output in outputs)

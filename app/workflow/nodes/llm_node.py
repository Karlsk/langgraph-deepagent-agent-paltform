"""LLM node: multi-provider chat invocation with env-only secrets (CONTRACT §4.8).

V-13: the default message pair is ``[SystemMessage(system_prompt),
HumanMessage(user_prompt)]`` — both resolved through the unified value syntax;
``inputs.messages`` overrides the pair in declared order; no global messages or
history are ever read. V-15: no cross-run mutable instance state — the provider
client is built per execution (K10 laziness reinterpreted). AD-03 tenacity
retry, AD-04 top-level imports, AD-12 default env names, S20 provider_ref
injection, H6/S15 summary-only logs.

Dependency red-line: never import registry / graph_builder (nodes know nothing
about graphs); never import app.core.* (engine self-contained).
"""

from __future__ import annotations

import json
import os
import time
from http import HTTPStatus
from collections.abc import Mapping
from typing import Any, override
from urllib.parse import urlsplit

import structlog
import tenacity
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from tenacity import RetryError, Retrying, retry_if_exception, stop_after_attempt, wait_exponential

from app.workflow._audit import _LLM_INVOCATION, _NODE_META, _RUN_CONTEXT, _LLMInvocation, _log_safe_exception
from app.workflow._callbacks import _invocation_config
from app.workflow._events import _emit_with_fallback
from app.workflow.answer_stream import _ANSWER_STREAM_POLICY
from app.workflow.node_configs import LLMConfig as LLMConfig, ReactConfig
from app.workflow.llm_structured import _json_instruction, decode_structured_result, prepare_structured_invocation
from app.workflow.node_output_contracts import llm_output_contract
from app.workflow.node_types import _generation_config_issues, builtin_node_descriptor
from app.workflow.dsl import FieldDef
from app.workflow.models import ConfigError, ExecutionLog, LLMNodeError
from app.workflow.model_parameters import validate_explicit_sampling
from app.workflow.nodes.base import BaseNode
from app.workflow.nodes.factory import register_node_type
from app.workflow.ports import NodeDeps, RunEvent
from app.workflow.value_resolver import resolve_value
from app.workflow.var_pool import VarPool

logger = structlog.get_logger(__name__)

# AD-12: default env names per llm_type (api_key only; base_url default is openai-only)
_DEFAULT_API_KEY_ENV: dict[str, str] = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}
_DEFAULT_BASE_URL_ENV: dict[str, str] = {"openai": "OPENAI_BASE_URL"}

# V-13 escape-hatch roles; unknown roles are rejected at validate_config time.
MESSAGE_TYPES: dict[str, type[BaseMessage]] = {
    "system": SystemMessage,
    "user": HumanMessage,
    "ai": AIMessage,
    "assistant": AIMessage,
}

DEFAULT_OUTPUTS: list[FieldDef] = builtin_node_descriptor("llm").default_outputs


def _is_retryable_llm_error(exc: BaseException) -> bool:
    """EXP-L3 finalized predicate: retry only on status_code 429 or >= 500 (S8)."""
    status = getattr(exc, "status_code", None)
    return isinstance(status, int) and (status == 429 or status >= 500)


def message_text(value: Any) -> str:
    """Frozen message-content stringification (str as-is, containers via json)."""
    if isinstance(value, str):
        return value
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _usage_count(value: Any) -> int:
    """Coerce one usage_metadata counter to int (bool/None degrade to 0)."""
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _raw_response(response: Any) -> Any:
    """SDK structured wrappers retain raw messages even when parsing fails."""
    return response.get("raw") if isinstance(response, Mapping) and "raw" in response else response


def _response_tokens(response: Any) -> dict[str, int]:
    """Read only actual raw counters, ignoring nested usage details."""
    usage = getattr(response, "usage_metadata", None) or {}
    return {
        "in": _usage_count(usage.get("input_tokens")),
        "out": _usage_count(usage.get("output_tokens")),
        "total": _usage_count(usage.get("total_tokens")),
    }


class LLMNode(BaseNode):
    """LLM chat node: prompt-explicit messages (V-13), per-execution client (V-15)."""

    def __init__(
        self,
        key: str,
        config: LLMConfig | dict[str, Any],
        inputs: dict[str, Any],
        outputs: list[FieldDef] | None = None,
        deps: NodeDeps | None = None,
    ) -> None:
        """Validate config shape and materialize the default outputs contract (§4.8)."""
        cfg = config if isinstance(config, LLMConfig) else LLMConfig(**config)
        contract = outputs or llm_output_contract(cfg)
        super().__init__(key, "llm", cfg.model_dump(), contract, deps)
        self._llm_config = cfg
        self.inputs = dict(inputs)

    @override
    def validate_config(self) -> None:
        """Static checks: non-empty model_name and legal message roles (V-13)."""
        if not self._llm_config.model_name:
            msg = f"LLMNode '{self.key}': model_name must be a non-empty string"
            raise ValueError(msg)
        declared = self.inputs["messages"] if "messages" in self.inputs else None
        if isinstance(declared, list):
            for item in declared:
                role = item.get("role") if isinstance(item, Mapping) else None
                if isinstance(role, str) and role not in MESSAGE_TYPES:
                    msg = f"LLMNode '{self.key}': unknown message role {role!r}"
                    raise ValueError(msg)

    @override
    def execute(self, pool: VarPool) -> dict[str, Any]:
        """Build messages (V-13), invoke with retry (S8) and return the frozen outputs."""
        started = time.perf_counter()
        message_count = 0
        output: dict[str, Any] = {}
        try:
            messages = self._build_messages(pool)
            message_count = len(messages)
            client = self._build_client()
            if self._llm_config.output_mode == "structured":
                invocation, native = prepare_structured_invocation(client, self._llm_config.business_schema)
                if not native:
                    messages = [SystemMessage(content=_json_instruction(self._llm_config.business_schema)), *messages]
                    message_count = len(messages)
                response = self._invoke_with_retry(invocation, messages)
                raw = _raw_response(response)
                output = {
                    "model": actual_model_name(raw, client, self._llm_config.model_name),
                    "tokens": _response_tokens(raw),
                }
                decoded = decode_structured_result(response, self._llm_config.business_schema, native=native)
                output["result"] = decoded.result
            else:
                response = self._invoke_with_retry(client, messages)
                output = self._project_output(response, client)
            self._log(message_count, output, (time.perf_counter() - started) * 1000, error=None)
        except Exception as exc:
            # 异常分支：记录后重抛（H2/R6，禁止死 except）
            self._log(message_count, output, (time.perf_counter() - started) * 1000, error=str(exc))
            _log_safe_exception(logger, "llm_node_execution_failed", exc, node=self.key)
            raise
        return output

    def _build_messages(self, pool: VarPool) -> list[BaseMessage]:
        """V-13 message construction, shared with the react node."""
        return build_chat_messages(self.inputs, pool, key=self.key)

    def _project_output(self, response: Any, client: Any = None) -> dict[str, Any]:
        """Map one provider response onto the frozen §4.8 outputs contract."""
        return {
            "response": response.content,
            "model": actual_model_name(response, client, self._llm_config.model_name),
            "tokens": _response_tokens(response),
        }

    def _build_client(self) -> Any:
        """Build one provider client for this execution (V-15: never memoized)."""
        return build_chat_client(self._llm_config, key=self.key, deps=self.deps)

    def _resolve_api_key(self) -> str:
        """Resolve the API key from the environment; ConfigError names the env var only (H6)."""
        return resolve_api_key(self._llm_config, key=self.key)

    def _resolve_base_url(self) -> str | None:
        """Explicit base_url wins, then base_url_env, then the llm_type default env (AD-12)."""
        return resolve_base_url(self._llm_config)

    def _invoke_with_retry(self, llm: Any, messages: list[BaseMessage]) -> Any:
        """Invoke with tenacity exponential backoff on 429/5xx (AD-03, S8)."""
        cfg = self._llm_config
        retrying = Retrying(
            stop=stop_after_attempt(cfg.max_retries + 1),
            wait=wait_exponential(multiplier=cfg.retry_base_delay),
            retry=retry_if_exception(_is_retryable_llm_error),
            reraise=True,
            # Dynamic nap reference so tests can monkeypatch tenacity.nap.sleep (AD-03)
            sleep=tenacity.nap.sleep,
        )
        result: Any = None
        run_ctx = _RUN_CONTEXT.get()
        policy = _ANSWER_STREAM_POLICY.get()
        stream_answer = (
            cfg.output_mode == "text"
            and run_ctx is not None
            and policy is not None
            and policy.run_id == run_ctx.run_id
            and policy.node_key == self.key
            and run_ctx.parent_run_id is None
        )
        try:
            for attempt in retrying:
                with attempt:
                    probe = _LLMInvocation()
                    token = _LLM_INVOCATION.set(probe)
                    meta = _NODE_META.get()
                    if meta is not None:
                        meta.attempt = attempt.retry_state.attempt_number
                        meta.span_id = None
                        meta.tokens = None
                    try:
                        config = _invocation_config(self.deps.callbacks if self.deps else None)
                        if stream_answer:
                            result = self._stream_answer(llm, messages, config, run_ctx, meta)
                        else:
                            result = llm.invoke(messages, config=config)
                        probe.tokens = _response_tokens(_raw_response(result))
                    finally:
                        if meta is not None:
                            meta.span_id = probe.span_id
                            meta.tokens = probe.tokens
                        _LLM_INVOCATION.reset(token)
            return result
        except RetryError:
            raise  # unreachable with reraise=True, but satisfies the type checker
        except Exception as exc:  # noqa: BLE001 — safe wrapper excludes SDK credential/payload causes
            attempts = retrying.statistics.get("attempt_number", 1)
            status = getattr(exc, "status_code", None)
            detail = type(exc).__name__
            if isinstance(status, int) and not isinstance(status, bool):
                try:
                    detail = HTTPStatus(status).phrase.lower()
                except ValueError:
                    pass
                detail = f"{detail} (status {status})"
            # The caller logs this safe exception; SDK payloads/chained errors can echo credentials.
            msg = f"LLMNode '{self.key}': LLM invocation failed after {attempts} attempts: {detail}"
            raise LLMNodeError(msg) from None

    def _stream_answer(self, llm: Any, messages: list[BaseMessage], config: Any, run_ctx: Any, meta: Any) -> Any:
        """Aggregate genuine provider chunks; expose text only after a second fragment."""
        combined: Any = None
        first_text: str | None = None
        emitted = False
        # ChatOpenAI disables streamed usage by default for custom base URLs.
        # Its supported per-call flag requests the final usage chunk; other
        # injected models retain their own stream API and configuration.
        stream_kwargs: dict[str, Any] = {"stream_usage": True} if isinstance(llm, ChatOpenAI) else {}
        try:
            for chunk in llm.stream(messages, config=config, **stream_kwargs):
                combined = chunk if combined is None else combined + chunk
                content = getattr(chunk, "content", None)
                if not isinstance(content, str) or not content:
                    continue
                if first_text is None:
                    first_text = content
                    continue
                if not emitted:
                    self._emit_answer_event("answer_delta", run_ctx, meta, first_text)
                self._emit_answer_event("answer_delta", run_ctx, meta, content)
                emitted = True
            if combined is None:
                raise ValueError("provider stream returned no message")
            return combined
        except Exception:
            if emitted:
                self._emit_answer_event("answer_reset", run_ctx, meta, None)
            raise

    def _emit_answer_event(self, event_type: str, run_ctx: Any, meta: Any, content: str | None) -> None:
        """Attach the active node attempt and activation to one Answer event."""
        policy = _ANSWER_STREAM_POLICY.get()
        if policy is not None:
            policy.visible_execution_id = (
                meta.execution_id if event_type == "answer_delta" and meta is not None else None
            )
            policy.visible_attempt = meta.attempt if event_type == "answer_delta" and meta is not None else None
        _emit_with_fallback(
            RunEvent(
                type=event_type,
                run_id=run_ctx.run_id,
                root_run_id=run_ctx.root_run_id,
                workflow_id=run_ctx.workflow_id,
                workflow_version=run_ctx.workflow_version,
                node_key=self.key,
                node_type="llm",
                execution_id=meta.execution_id if meta is not None else None,
                attempt=meta.attempt if meta is not None else None,
                content=content,
            ),
            self.deps.event_sink if self.deps is not None else None,
        )

    def _log(self, message_count: int, output: dict[str, Any], execution_time_ms: float, error: str | None) -> None:
        """Write an ExecutionLog whose data is a summary only (S15/H6: no prompts, no content)."""
        self.log_execution(
            ExecutionLog(
                node_name=self.key,
                node_type=self.node_type,
                input_data={"message_count": message_count, "model": self._llm_config.model_name},
                output_data={
                    "model": output.get("model", self._llm_config.model_name),
                    "tokens": output.get("tokens", {}),
                },
                execution_time_ms=execution_time_ms,
                error=error,
            )
        )


def build_chat_messages(
    inputs: Mapping[str, Any],
    pool: VarPool,
    *,
    key: str,
    label: str = "LLMNode",
) -> list[BaseMessage]:
    """V-13: the ``messages`` escape hatch wins over the default [System, Human] pair.

    Shared by the llm and react nodes so both read their prompts the same way:
    nothing is ever pulled from a global conversation history.
    """
    declared = inputs["messages"] if "messages" in inputs else None
    if declared is not None:
        return [_message_from_entry(entry, label=label) for entry in resolve_value(declared, pool)]
    user = inputs["user_prompt"] if "user_prompt" in inputs else None
    if user is None:
        msg = f"{label} '{key}': inputs.user_prompt is required when inputs.messages is not declared"
        raise ValueError(msg)
    system = inputs["system_prompt"] if "system_prompt" in inputs else None
    return [
        SystemMessage(content=message_text(resolve_value(system, pool)) if system is not None else ""),
        HumanMessage(content=message_text(resolve_value(user, pool))),
    ]


def resolve_api_key(cfg: LLMConfig | ReactConfig, *, key: str, label: str = "LLMNode") -> str:
    """Env-only api key resolution; ConfigError names the env var, never a value (H6)."""
    env_name = cfg.api_key_env or _DEFAULT_API_KEY_ENV[cfg.llm_type]
    api_key = os.environ.get(env_name)
    if not api_key:
        msg = f"{label} '{key}': missing required env var '{env_name}' for llm_type '{cfg.llm_type}'"
        raise ConfigError(msg)
    return api_key


def resolve_base_url(cfg: LLMConfig | ReactConfig) -> str | None:
    """Explicit base_url wins, then base_url_env, then the llm_type default env (AD-12)."""
    if cfg.base_url:
        return cfg.base_url
    env_name = cfg.base_url_env or _DEFAULT_BASE_URL_ENV.get(cfg.llm_type)
    if env_name:
        return os.environ.get(env_name)
    return None


def actual_model_name(response: Any, client: Any, fallback: str) -> str:
    """Read identity locally from the response, then the resolved client."""
    metadata = getattr(response, "response_metadata", None) or {}
    candidates = (
        metadata.get("model_name"),
        metadata.get("model"),
        getattr(client, "model_name", None),
        getattr(client, "model", None),
    )
    return next((value for value in candidates if isinstance(value, str) and value), fallback)


def build_chat_client(cfg: LLMConfig | ReactConfig, *, key: str, deps: NodeDeps | None, label: str = "LLMNode") -> Any:
    """Build one provider client (V-15: per execution, never memoized).

    S20 resolution: ``provider_ref`` set -> host-injected factory builds the
    client from the provider store; ``provider_ref`` set but no factory ->
    ConfigError (never a silent env fallback — that would call the wrong
    endpoint with the wrong credentials); otherwise the env-var path below.
    """
    if _generation_config_issues(cfg.model_dump()):
        raise ConfigError("model generation parameter conflicts with current configuration")
    if cfg.provider_ref:
        return _client_from_provider(cfg, key=key, deps=deps, label=label)
    common: dict[str, Any] = {
        "model": cfg.model_name,
        "api_key": resolve_api_key(cfg, key=key, label=label),
        # EXP-L3: disable SDK built-in retries; tenacity is the single retry owner (AD-03)
        "max_retries": 0,
        "model_kwargs": cfg.extra_params,
    }
    if cfg.temperature is not None:
        common["temperature"] = cfg.temperature
    if cfg.top_p is not None:
        common["top_p"] = cfg.top_p
    if cfg.llm_type == "openai":
        if cfg.max_tokens is not None:
            common["max_tokens"] = cfg.max_tokens
        return _validate_model_overrides(
            _restrict_env_profile(ChatOpenAI(base_url=resolve_base_url(cfg), **common), cfg.llm_type), cfg
        )
    if cfg.max_tokens is not None:
        common["max_tokens"] = cfg.max_tokens
    base_url = resolve_base_url(cfg)
    if base_url:
        common["base_url"] = base_url
    return _validate_model_overrides(_restrict_env_profile(ChatAnthropic(**common), cfg.llm_type), cfg)


def _validate_model_overrides(client: Any, cfg: LLMConfig | ReactConfig) -> Any:
    """An explicit unsupported parameter fails; omission leaves resource/SDK defaults alone."""
    profile = getattr(client, "profile", None)
    if cfg.temperature is not None and isinstance(profile, Mapping) and profile.get("temperature") is False:
        raise ConfigError("model does not support an explicit temperature override")
    try:
        validate_explicit_sampling(
            client, {"temperature": cfg.temperature, "top_p": cfg.top_p, "max_tokens": cfg.max_tokens}
        )
    except ValueError as exc:
        raise ConfigError(str(exc)) from None
    return client


def _restrict_env_profile(client: Any, llm_type: str) -> Any:
    """An SDK model-name profile proves native generation only on its official endpoint."""
    profile = getattr(client, "profile", None)
    if not isinstance(profile, Mapping) or profile.get("structured_output") is not True:
        return client
    endpoint = (
        getattr(client, "anthropic_api_url", None)
        if llm_type == "anthropic"
        else getattr(getattr(client, "root_client", None), "base_url", None)
    )
    try:
        url = urlsplit(str(endpoint or ""))
        trusted = (
            url.scheme == "https"
            and url.hostname == {"anthropic": "api.anthropic.com", "openai": "api.openai.com"}[llm_type]
            and url.port in (None, 443)
        )
    except ValueError:
        trusted = False
    if not trusted:
        client.profile = {**profile, "structured_output": False}
    return client


def _client_from_provider(cfg: LLMConfig | ReactConfig, *, key: str, deps: NodeDeps | None, label: str) -> Any:
    """Build the client via the injected factory; node config wins over provider defaults (S20)."""
    factory = deps.chat_model_factory if deps is not None else None
    if factory is None:
        msg = (
            f"{label} '{key}': provider_ref '{cfg.provider_ref}' requires a "
            "chat_model_factory injected by the host composition root, but none was provided"
        )
        raise ConfigError(msg)
    overrides: dict[str, Any] = dict(cfg.extra_params)
    if cfg.temperature is not None:
        overrides["temperature"] = cfg.temperature
    if cfg.top_p is not None:
        overrides["top_p"] = cfg.top_p
    if cfg.max_tokens is not None:
        overrides["max_tokens"] = cfg.max_tokens
    return _validate_model_overrides(factory(str(cfg.provider_ref), overrides), cfg)


def _message_from_entry(entry: Any, *, label: str = "LLMNode") -> BaseMessage:
    """Build one chat message from a ``{role, content}`` escape-hatch entry (V-13)."""
    role = entry.get("role") if isinstance(entry, Mapping) else None
    message_type = MESSAGE_TYPES.get(role) if isinstance(role, str) else None
    if message_type is None:
        msg = f"{label} message entry has unknown role {role!r}: {entry!r}"
        raise ValueError(msg)
    content = entry.get("content") if isinstance(entry, Mapping) else None
    return message_type(content=message_text(content if content is not None else ""))


# 模块底部自注册（CONTRACT §4.8；factory 无内置分支，R4）
register_node_type("llm", LLMNode, descriptor=builtin_node_descriptor("llm"))

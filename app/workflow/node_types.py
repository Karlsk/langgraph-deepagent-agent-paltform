"""Pure descriptor/constructor registrations shared by admission and runtime.

Constructors are opaque values here. Importing this module constructs no node,
client, tool or resource. Each replacement installs one complete registration.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
from threading import RLock
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from app.workflow.dsl import FieldDef, Node
from app.workflow.loop_config import LoopConfig
from app.workflow.node_configs import (
    HTTPConfig,
    LLMConfig,
    PythonConfig,
    ReactConfig,
    OutputConfig,
    RESERVED_GENERATION_PARAMETERS as RESERVED_GENERATION_PARAMETERS,
    EXPLICIT_GENERATION_PARAMETERS as EXPLICIT_GENERATION_PARAMETERS,
    HTTP_METHODS,
    MESSAGE_ROLES,
)
from app.workflow.node_descriptors import (
    DEFAULT_NODE_OUTPUTS,
    INPUT_PARAM_TYPES,
    InputSlot,
    NodeCapabilities,
    NodeDescriptor,
    NodeDescriptorCollection,
    NodeStaticIssue,
)
from app.workflow.rules import SubWorkflowNodeConfig
from app.workflow.node_output_contracts import effective_node_outputs

StaticCheck = Callable[[Node], list[NodeStaticIssue]]
_CONFIG_MODELS: dict[str, type[BaseModel]] = {
    "output": OutputConfig,
    "llm": LLMConfig,
    "react": ReactConfig,
    "http": HTTPConfig,
    "python": PythonConfig,
    "loop": LoopConfig,
    "subworkflow": SubWorkflowNodeConfig,
}


def _content_hash(value: Any) -> str:
    """Hash canonical JSON content, independent of dict/registration order."""
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def _versioned(descriptor: NodeDescriptor) -> NodeDescriptor:
    copy = descriptor.model_copy(deep=True)
    copy.revision = _content_hash(copy.model_dump(mode="json", exclude={"revision"}))
    return copy


def _make_builtin(kind: str, model: type[BaseModel]) -> NodeDescriptor:
    defaults = {
        field.alias or key: deepcopy(field.get_default(call_default_factory=True))
        for key, field in model.model_fields.items()
        if not field.is_required() and key not in {"temperature", "max_tokens", "top_p"}
    }
    slots = {
        key: InputSlot(accepted_types=sorted(types, key=lambda item: item.value))
        for key, types in INPUT_PARAM_TYPES.get(kind, {}).items()
    }
    if kind in {"llm", "react"}:
        slots["user_prompt"].required = True
        slots["user_prompt"].exclusive_with = ["messages"]
    if kind == "http":
        slots["url"].required = True
    modes: dict[str, Literal["fixed", "declared", "dependency", "response-schema"]] = {
        "output": "declared",
        "python": "declared",
        "subworkflow": "dependency",
        "http": "response-schema",
    }
    input_placeholders: dict[str, Any] = {"system_prompt": "", "user_prompt": ""} if kind in {"llm", "react"} else {}
    if kind == "react":
        input_placeholders["tools"] = []
    if kind == "http":
        input_placeholders = {"url": "", "method": "POST"}
    config_placeholders = (
        {"code": "def main():\n    return {}"}
        if kind == "python"
        else {"body": [], "items": []}
        if kind == "loop"
        else {"workflow_id": "", "inputs_mapping": {}}
        if kind == "subworkflow"
        else {}
    )
    return _versioned(
        NodeDescriptor(
            type=kind,
            config_schema=model.model_json_schema(),
            defaults=defaults,
            input_slots=slots,
            inputs_open=kind not in {"llm", "react", "http", "subworkflow"},
            output_mode=modes.get(kind, "fixed"),
            default_outputs=deepcopy(DEFAULT_NODE_OUTPUTS.get(kind, [])),
            capabilities=NodeCapabilities(
                debug_supported=kind != "loop",
                topology="loop" if kind == "loop" else "ordinary",
                side_effects=kind in {"http", "python", "react", "subworkflow"},
            ),
            editor_hints={
                "form": kind,
                "input_placeholders": input_placeholders,
                "config_placeholders": config_placeholders,
            },
        )
    )


_BUILTINS = {kind: _make_builtin(kind, model) for kind, model in _CONFIG_MODELS.items()}


@dataclass(frozen=True)
class _Registration:
    descriptor: NodeDescriptor
    constructor: Any = None
    config_model: type[BaseModel] | None = None
    static_check: StaticCheck | None = None


_LOCK = RLock()
_REGISTRATIONS = {kind: _Registration(value, config_model=_CONFIG_MODELS[kind]) for kind, value in _BUILTINS.items()}


def builtin_node_descriptor(type_name: str) -> NodeDescriptor:
    """Read the original built-in semantic definition, independent of plugins."""
    return _BUILTINS[type_name].model_copy(deep=True)


def register_type(
    type_name: str,
    constructor: Any,
    *,
    descriptor: NodeDescriptor | None = None,
    static_check: StaticCheck | None = None,
) -> None:
    """Install an opaque constructor and detached descriptor together."""
    if descriptor is not None and descriptor.type != type_name:
        raise ValueError("descriptor.type must match the registration key")
    value = _versioned(descriptor or NodeDescriptor(type=type_name, editor_hints={"form": "json"}))
    model = (
        _CONFIG_MODELS.get(type_name)
        if descriptor is not None
        and descriptor.config_schema == _BUILTINS.get(type_name, NodeDescriptor(type=type_name)).config_schema
        else None
    )
    registration = _Registration(value, constructor, model, static_check)
    with _LOCK:
        _REGISTRATIONS[type_name] = registration


def get_node_descriptor(type_name: str) -> NodeDescriptor | None:
    """Return a deep-isolated public descriptor, never the registration object."""
    with _LOCK:
        item = _REGISTRATIONS.get(type_name)
        return item.descriptor.model_copy(deep=True) if item else None


def list_node_descriptors() -> NodeDescriptorCollection:
    """Take a sorted, deep-isolated atomic catalog snapshot."""
    with _LOCK:
        values = [item.descriptor.model_copy(deep=True) for _kind, item in sorted(_REGISTRATIONS.items())]
    return NodeDescriptorCollection(
        revision=_content_hash([item.model_dump(mode="json") for item in values]), node_types=values
    )


def _constructor(type_name: str) -> Any:
    with _LOCK:
        item = _REGISTRATIONS.get(type_name)
        return item.constructor if item else None


def _construction_snapshot(type_name: str) -> tuple[Any, list[FieldDef]]:
    """Detach constructor and default contracts under the same registration lock."""
    with _LOCK:
        item = _REGISTRATIONS.get(type_name)
        return (item.constructor, deepcopy(item.descriptor.default_outputs)) if item else (None, [])


def _constructor_types() -> list[str]:
    with _LOCK:
        return [kind for kind, item in _REGISTRATIONS.items() if item.constructor is not None]


def _unregister(type_name: str) -> None:
    with _LOCK:
        del _REGISTRATIONS[type_name]


def _registry_snapshot() -> dict[str, _Registration]:
    with _LOCK:
        return {
            kind: _Registration(
                item.descriptor.model_copy(deep=True), item.constructor, item.config_model, item.static_check
            )
            for kind, item in _REGISTRATIONS.items()
        }


def _restore_registry(snapshot: dict[str, _Registration]) -> None:
    with _LOCK:
        _REGISTRATIONS.clear()
        _REGISTRATIONS.update(snapshot)


def _generation_issues(node: Node) -> list[NodeStaticIssue]:
    return _generation_config_issues(node.config)


def _generation_config_issues(config: dict[str, Any]) -> list[NodeStaticIssue]:
    """Reject generation conflicts for both static admission and direct model construction."""
    issues: list[NodeStaticIssue] = []
    extra = config.get("extra_params", {})
    if isinstance(extra, dict):
        for key in sorted(set(extra) & (RESERVED_GENERATION_PARAMETERS | EXPLICIT_GENERATION_PARAMETERS)):
            code = "NODE_PARAMETER_CONFLICT" if key in EXPLICIT_GENERATION_PARAMETERS else "NODE_PARAMETER_UNSUPPORTED"
            issues.append(
                NodeStaticIssue(
                    code=code,
                    path=("config", "extra_params", key),
                    message="extra parameter conflicts with explicit configuration or model assembly",
                )
            )
    temperature = config.get("temperature")
    if (
        config.get("llm_type") == "anthropic"
        and not config.get("provider_ref")
        and isinstance(temperature, (int, float))
        and temperature > 1
    ):
        issues.append(
            NodeStaticIssue(
                code="NODE_PARAMETER_UNSUPPORTED",
                path=("config", "temperature"),
                message="Anthropic temperature must be between 0 and 1",
            )
        )
    value = config.get("top_p")
    if value is not None and (not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 1):
        issues.append(
            NodeStaticIssue(
                code="NODE_PARAMETER_UNSUPPORTED", path=("config", "top_p"), message="top_p must be between 0 and 1"
            )
        )
    value = config.get("max_tokens")
    if value is not None and isinstance(value, (int, float)) and value < 0:
        issues.append(
            NodeStaticIssue(
                code="NODE_PARAMETER_UNSUPPORTED",
                path=("config", "max_tokens"),
                message="max_tokens cannot be negative",
            )
        )
    return issues


def check_node_static(node: Node) -> list[NodeStaticIssue]:
    """Apply one current registration, config and parameter contract."""
    with _LOCK:
        registration = _REGISTRATIONS.get(node.type)
    if registration is None:
        return [NodeStaticIssue(code="NODE_TYPE_UNKNOWN", path=("type",), message="node type is not registered")]
    issues: list[NodeStaticIssue] = []
    normalized_config = node.config
    if registration.config_model is not None:
        try:
            normalized_config = registration.config_model.model_validate(node.config).model_dump(by_alias=True)
        except ValidationError as exc:
            fields = {field.alias or key for key, field in registration.config_model.model_fields.items()}
            for error in exc.errors(include_url=False, include_context=False, include_input=False):
                loc = tuple(str(part) for part in error["loc"])
                safe = loc[:1] if loc and loc[0] in fields else ()
                issues.append(
                    NodeStaticIssue(
                        code="NODE_CONFIG_INVALID",
                        path=("config", *safe),
                        message="node config does not match its registered model",
                    )
                )
    descriptor = registration.descriptor
    for key, slot in descriptor.input_slots.items():
        if slot.required and key not in node.inputs and not any(other in node.inputs for other in slot.exclusive_with):
            issues.append(
                NodeStaticIssue(
                    code="NODE_INPUT_REQUIRED", path=("inputs", key), message="required node input is missing"
                )
            )
    if registration.config_model in {LLMConfig, ReactConfig}:
        issues.extend(_generation_issues(node.model_copy(update={"config": normalized_config})))
        if not normalized_config.get("model_name", "gpt-4o-mini"):
            issues.append(
                NodeStaticIssue(
                    code="NODE_CONFIG_INVALID", path=("config", "model_name"), message="model name must be nonempty"
                )
            )
        if (
            registration.config_model is ReactConfig
            and node.inputs.get("tools") is None
            and not normalized_config.get("mcp_servers")
        ):
            issues.append(
                NodeStaticIssue(
                    code="NODE_INPUT_REQUIRED", path=("inputs", "tools"), message="declare tools or MCP servers"
                )
            )
    if registration.config_model is LLMConfig and not issues:
        try:
            effective_node_outputs(node, defaults=descriptor.default_outputs)
        except ValueError:
            issues.append(
                NodeStaticIssue(
                    code="OUTPUT_SCHEMA_CONFLICT",
                    path=("outputs",),
                    message="LLM outputs conflict with the generation mode",
                )
            )
    if registration.config_model in {LLMConfig, ReactConfig}:
        messages = node.inputs.get("messages")
        if isinstance(messages, list):
            for index, item in enumerate(messages):
                role = item.get("role") if isinstance(item, dict) else None
                if isinstance(role, str) and role not in MESSAGE_ROLES:
                    issues.append(
                        NodeStaticIssue(
                            code="NODE_CONFIG_INVALID",
                            path=("inputs", "messages", str(index), "role"),
                            message="message role is unsupported",
                        )
                    )
        tools = node.inputs.get("tools")
        if registration.config_model is ReactConfig and tools is not None and not isinstance(tools, (list, str, dict)):
            issues.append(
                NodeStaticIssue(
                    code="NODE_CONFIG_INVALID",
                    path=("inputs", "tools"),
                    message="tools must be names or a value expression",
                )
            )
    if registration.config_model is HTTPConfig:
        method = node.inputs.get("method")
        if isinstance(method, str) and method not in HTTP_METHODS:
            issues.append(
                NodeStaticIssue(
                    code="NODE_CONFIG_INVALID", path=("inputs", "method"), message="HTTP method is unsupported"
                )
            )
        if normalized_config.get("mock_enabled") and not normalized_config.get("mock_responses"):
            issues.append(
                NodeStaticIssue(
                    code="NODE_CONFIG_INVALID",
                    path=("config", "mock_responses"),
                    message="mock responses are required when enabled",
                )
            )
    if registration.config_model is PythonConfig and not node.outputs:
        issues.append(
            NodeStaticIssue(code="NODE_CONFIG_INVALID", path=("outputs",), message="Python outputs must be declared")
        )
    if registration.static_check is not None:
        issues.extend(registration.static_check(node))
    return issues

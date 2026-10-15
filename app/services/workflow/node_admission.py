"""Shared host node policy and safe admission facts; no runtime construction."""

import re
import ipaddress
from urllib.parse import urlparse

from pydantic import BaseModel, ValidationError
from collections.abc import Callable

from sqlmodel import Session as DBSession, col, select

from app.core.langgraph.builtin_tool_names import BUILTIN_TOOL_NAMES
from app.models.agent_assets import McpServerConfig
from app.services.provider_facts import parse_model_ref
from app.workflow.models import InvalidRefError, WorkflowValidationError
from app.workflow.node_configs import (
    _validate_model_resource_parameters,
    HTTPConfig,
    LLMConfig,
    PythonConfig,
    ReactConfig,
)
from app.workflow.node_types import builtin_node_descriptor
from app.workflow.nodes.http_node import _check_request_method
from app.workflow.nodes.llm_node import MESSAGE_TYPES
from app.workflow.value_resolver import extract_ref_paths
from app.models.provider import ModelConfig, Provider
from app.workflow import dsl
from app.workflow.sandbox import validate_code_ast
from app.workflow.security import validate_http_url, _PRIVATE_NETWORKS
from app.workflow.validation import INPUT_PARAM_TYPES, ValidationIssue, ValidationReport

_STATIC_CONFIG_MODELS: dict[str, type[BaseModel]] = {
    "python": PythonConfig,
    "http": HTTPConfig,
    "llm": LLMConfig,
    "react": ReactConfig,
}

_TEMPLATE_RE = re.compile(r"\$\{")

_SAFE_DSL_LOCATORS = frozenset(
    {
        "schema_version",
        "workflow_id",
        "kind",
        "name",
        "description",
        "status",
        "entry_point",
        "version",
        "inputs",
        "outputs",
        "features",
        "config",
        "secrets",
        "state",
        "max_cycles",
        "nodes",
        "edges",
        "ui_layout",
        "key",
        "type",
        "required",
        "default",
        "fields",
        "source",
        "target",
        "condition",
        "label",
        "code",
        "entry",
        "provider_ref",
        "url",
        "body",
        "while",
        "max_iterations",
        "is_answer",
        "left",
        "right",
        "items",
        "exit_when",
        "inputs_mapping",
    }
)

# Only trusted built-in field names are added; arbitrary plugin/config keys still
# use the established wildcard locator and configuration values never travel.
_SAFE_DSL_LOCATORS |= frozenset({"extra_params"}) | frozenset(
    key
    for kind in ("llm", "react", "http", "python", "loop", "subworkflow")
    for key in builtin_node_descriptor(kind).config_schema.get("properties", {})
)


def _safe_shape_locator(loc: tuple[str | int, ...]) -> str:
    """Expose only known DSL field names and list indices, never arbitrary keys."""
    parts = [str(part) for part in loc if isinstance(part, int) or part in _SAFE_DSL_LOCATORS]
    return "/".join(parts)


def _safe_issue_locator(field: str, definition: dsl.WorkflowDefinition | None = None) -> str:
    """Keep DSL structure, replacing submitted map keys and descendants with `*`."""
    segments = field.split("/")
    if segments[0] == "accepted_types":
        return (
            field if all(segment.isascii() and segment.isdecimal() for segment in segments[1:]) else "accepted_types/*"
        )
    if segments[0] == "consumer":
        if len(segments) == 1:
            return field
        if segments[1] in {"node_key", "field_path", "phase", "binding_mode"} and (
            len(segments) == 2
            or (segments[1] == "field_path" and all(part.isascii() and part.isdecimal() for part in segments[2:]))
        ):
            return field
        return "consumer/*"
    parts: list[str] = []
    for segment in field.split("/"):
        if not segment:
            break
        if parts and parts[-1] in {"secrets", "state", "ui_layout", "inputs_mapping"}:
            parts.append("*")
            break
        if len(parts) == 3 and parts[0] == "nodes" and parts[2] == "inputs":
            index = int(parts[1]) if parts[1].isdecimal() else -1
            if (
                definition is not None
                and 0 <= index < len(definition.nodes)
                and definition.nodes[index].type == "output"
                and dsl.FIELD_KEY_RE.fullmatch(segment)
                and segment in definition.nodes[index].inputs
            ):
                # Formal result names are public contract ports, not input values.
                parts.append(segment)
                continue
            registered = (
                INPUT_PARAM_TYPES.get(definition.nodes[index].type, {})
                if definition is not None and 0 <= index < len(definition.nodes)
                else {}
            )
            if segment not in registered:
                parts.append("*")
                break
            parts.append(segment)
            continue
        if segment.isdecimal() and parts and parts[-1] in {"nodes", "edges", "outputs", "fields"}:
            parts.append(segment)
        elif segment in _SAFE_DSL_LOCATORS:
            parts.append(segment)
        else:
            parts.append("*")
            break
    return "/".join(parts) or "document"


def _enforce_python_node_policy(node: dsl.Node) -> None:
    """S18: admit a python node over HTTP only as sandboxed, statically-checked code.

    Mutates ``node.config`` to force ``sandboxed=true`` so both the registry
    entry and the persisted definition carry it — the flag is a security
    property, not a user preference, so the request body never decides it.

    Raises:
        ValueError: If the node uses ``entry`` mode or has no usable ``code``.
        WorkflowValidationError: If the code fails the sandbox AST pre-check.
    """
    config = node.config
    if "entry" in config:
        msg = f"node '{node.key}': python 'entry' mode cannot be registered over HTTP; use 'code'"
        raise ValueError(msg)
    code = config.get("code")
    if not isinstance(code, str) or not code.strip():
        msg = f"node '{node.key}': python node requires a non-empty 'code' string"
        raise ValueError(msg)
    validate_code_ast(code)
    config["sandboxed"] = True


def _validate_http_node_url(
    node: dsl.Node, *, allow_private_networks: bool, validator: Callable[..., None] = validate_http_url
) -> None:
    """Run the spec-20 SSRF check on the node's ``url`` input.

    Skipped for mock nodes (they never send a request) and for values that are
    not literal strings — an unresolved ``${...}`` template or a ``{ref: [...]}``
    has no host yet. Skipping opens no hole: the execution-time check on the
    *rendered* URL applies to literal and template URLs alike.
    """
    if node.config.get("mock_enabled", False):
        return
    url = node.inputs.get("url")
    if not isinstance(url, str) or not url or _TEMPLATE_RE.search(url):
        return
    validator(url, allow_private_networks=allow_private_networks)


def _provider_facts_report(
    db: DBSession,
    definition: dsl.WorkflowDefinition,
    *,
    lock: bool,
    validator: Callable[[DBSession, str], tuple[Provider, ModelConfig]],
) -> ValidationReport:
    """Validate provider facts on the request session; lock selected rows for PUT."""
    for index, node in enumerate(definition.nodes):
        if node.type not in {"llm", "react"} or not node.config.get("provider_ref"):
            continue
        reference = str(node.config["provider_ref"])
        try:
            provider, model = validator(db, reference)
            _validate_model_resource_parameters(getattr(model, "extra_params", None) or {})
            if lock and db.get_bind().dialect.name == "postgresql":
                db.exec(select(Provider).where(Provider.id == provider.id).with_for_update(read=True)).one_or_none()
                db.exec(select(ModelConfig).where(ModelConfig.id == model.id).with_for_update(read=True)).one_or_none()
                db.expire_all()
                validator(db, reference)
        except ValueError:
            return ValidationReport(
                issues=[
                    ValidationIssue(
                        code="NODE_POLICY_INVALID",
                        path=("nodes", str(index), "config", "provider_ref"),
                        message="provider_ref invalid",
                    )
                ]
            )
    return ValidationReport()


def _snippet_safe_issue_locator(field: str) -> str:
    """Allow original model's fixed config fields without exposing arbitrary keys."""
    parts = field.split("/")
    if len(parts) == 4 and parts[0] == "nodes" and parts[1].isdecimal() and parts[2] == "config":
        if any(parts[3] in model.model_fields for model in _STATIC_CONFIG_MODELS.values()):
            return field
    return _safe_issue_locator(field)


def _snippet_static_node_issues(
    node: dsl.Node,
    path: tuple[str, ...],
    *,
    allow_private_networks: bool,
    reader: Callable[[], DBSession],
) -> list[ValidationIssue]:
    """Reuse original models on an isolated proof node; never resolve values.

    Importing the host initializes the existing builtin registration lifecycle.
    This helper itself does not construct nodes, register types, probe DNS or
    resolve environment/provider secrets. Remote DNS and tool advertisements
    remain formal execution checks, not claims made by snippet preparation.
    """
    model = _STATIC_CONFIG_MODELS.get(node.type)
    if model is None:
        return []  # Unknown plugins remain portable structural declarations.

    def issue(*location: str) -> list[ValidationIssue]:
        return [ValidationIssue(code="NODE_POLICY_INVALID", path=(*path, *location), message="node policy invalid")]

    proof = node.model_copy(deep=True)
    try:
        if proof.type == "python":
            _enforce_python_node_policy(proof)
        cfg = model.model_validate(proof.config)
        if isinstance(cfg, HTTPConfig):
            # Original model coercion controls only this isolated admission proof.
            proof.config["mock_enabled"] = cfg.mock_enabled
            if "url" not in proof.inputs:
                return issue("inputs", "url")
            method = proof.inputs.get("method")
            if isinstance(method, str):
                try:
                    _check_request_method(method, key=proof.key)
                except WorkflowValidationError:
                    return issue("inputs", "method")
            if cfg.mock_enabled and not cfg.mock_responses:
                return issue("config", "mock_responses")
            _validate_http_node_url(proof, allow_private_networks=True)
            url = proof.inputs.get("url")
            if not allow_private_networks and not cfg.mock_enabled and isinstance(url, str):
                hostname = urlparse(url).hostname
                try:
                    address = ipaddress.ip_address(hostname or "")
                except ValueError:
                    address = None  # Resolving hostnames would perform forbidden DNS.
                if address is not None and any(address in network for network in _PRIVATE_NETWORKS):
                    return issue("inputs", "url")
    except ValidationError as exc:
        return [
            ValidationIssue(
                code="NODE_POLICY_INVALID",
                path=(
                    *path,
                    "config",
                    *(str(part) for part in error["loc"] if part in model.model_fields or isinstance(part, int)),
                ),
                message="node configuration invalid",
            )
            for error in exc.errors(include_input=False, include_context=False, include_url=False)
        ]
    except (ValueError, WorkflowValidationError):
        return issue("inputs", "url") if proof.type == "http" else issue("config", "code")
    if not isinstance(cfg, (LLMConfig, ReactConfig)):
        return []
    if not cfg.model_name:
        return issue("config", "model_name")
    if "messages" not in proof.inputs and "user_prompt" not in proof.inputs:
        return issue("inputs", "user_prompt")
    messages = proof.inputs.get("messages")
    if isinstance(messages, list):
        for index, item in enumerate(messages):
            role = item.get("role") if isinstance(item, dict) else None
            if isinstance(role, str) and role not in MESSAGE_TYPES:
                return issue("inputs", "messages", str(index))
    if cfg.provider_ref:
        try:
            provider_name, model_name = parse_model_ref(cfg.provider_ref)
        except ValueError:
            return issue("config", "provider_ref")
        # Only availability columns: never fetch Provider.auth_config/endpoint.
        available = (
            reader()
            .exec(
                select(Provider.id)
                .join(ModelConfig, col(ModelConfig.provider_id) == col(Provider.id))
                .where(
                    col(Provider.name) == provider_name,
                    col(ModelConfig.name) == model_name,
                    col(Provider.enabled) == True,  # noqa: E712
                    col(Provider.deleted) == False,  # noqa: E712
                    col(ModelConfig.enabled) == True,  # noqa: E712
                    col(ModelConfig.deleted) == False,  # noqa: E712
                )
            )
            .first()
        )
        if available is None:
            return issue("config", "provider_ref")
    if not isinstance(cfg, ReactConfig):
        return []
    names = proof.inputs.get("tools")
    servers = set(cfg.mcp_servers)
    try:
        dynamic = bool(extract_ref_paths(names))
        if isinstance(names, list):
            for index, name in enumerate(names):
                if extract_ref_paths(name):
                    continue
                if not isinstance(name, str) or not name:
                    return issue("inputs", "tools", str(index))
                if name in BUILTIN_TOOL_NAMES:
                    continue
                server, separator, tool = name.partition("__")
                if not separator or not server or not tool:
                    return issue("inputs", "tools", str(index))
                servers.add(server)
        elif names is not None and not dynamic:
            return issue("inputs", "tools")
        if not names and not servers:
            return issue("inputs", "tools")
    except InvalidRefError:
        return [ValidationIssue(code="REF_INVALID", path=(*path, "inputs", "tools"), message="reference invalid")]
    for name in sorted(servers):
        # Formal transport requirements, without env/headers/auth data or a connection mapping.
        fact = (
            reader()
            .exec(
                select(
                    McpServerConfig.enabled, McpServerConfig.transport, McpServerConfig.command, McpServerConfig.url
                ).where(McpServerConfig.name == name)
            )
            .one_or_none()
        )
        if (
            fact is None
            or not fact[0]
            or not (fact[1] == "stdio" and fact[2] or fact[1] in {"sse", "http"} and fact[3])
        ):
            return issue("config", "mcp_servers")
    return []

"""Shared host node policy and safe admission facts; no runtime construction."""

import re
from collections.abc import Callable

from sqlmodel import Session as DBSession, select

from app.models.provider import ModelConfig, Provider
from app.workflow import dsl
from app.workflow.sandbox import validate_code_ast
from app.workflow.security import validate_http_url
from app.workflow.validation import INPUT_PARAM_TYPES, ValidationIssue, ValidationReport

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


def _safe_shape_locator(loc: tuple[str | int, ...]) -> str:
    """Expose only known DSL field names and list indices, never arbitrary keys."""
    parts = [str(part) for part in loc if isinstance(part, int) or part in _SAFE_DSL_LOCATORS]
    return "/".join(parts)


def _safe_issue_locator(field: str, definition: dsl.WorkflowDefinition | None = None) -> str:
    """Keep DSL structure, replacing submitted map keys and descendants with `*`."""
    parts: list[str] = []
    for segment in field.split("/"):
        if not segment:
            break
        if parts and parts[-1] in {"secrets", "state", "ui_layout", "inputs_mapping"}:
            parts.append("*")
            break
        if len(parts) == 3 and parts[0] == "nodes" and parts[2] == "inputs":
            index = int(parts[1]) if parts[1].isdecimal() else -1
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

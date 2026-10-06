"""Host database implementation of the frozen workflow audit port."""

from __future__ import annotations

import ast
import json
import re
from collections.abc import Callable
from contextvars import ContextVar
from datetime import UTC, datetime
from threading import Lock
from typing import Any

import yaml
from pydantic import ValidationError
from sqlmodel import Session, select

from app.models.workflow_run import WorkflowNodeRunAsset, WorkflowRun
from app.workflow._audit import _LOOP_ACTIVATION
from app.workflow.logging_conf import SECRET_KEY_PATTERNS, redact
from app.workflow.nodes.llm_node import LLMConfig
from app.workflow.nodes.react_node import ReactConfig
from app.workflow.ports import NodeMeta, RunContext
from app.workflow.registry import RunResult

_REDACTED = "***REDACTED***"
_SECRET_KEY_RE = re.compile("|".join(re.escape(part) for part in SECRET_KEY_PATTERNS), re.IGNORECASE)
_SECRET_TEXT_RE = re.compile(
    r'(?P<key>["\']?(?:api_key|apikey|token|secret|password|authorization|cookie)["\']?\s*[:=]\s*)'
    r'(?P<value>"[^"]*"|\'[^\']*\'|(?:Basic|Bearer)\s+\S+|\S+)',
    re.IGNORECASE,
)


def _mask_text(value: str) -> str:
    """Mask credential assignments in free text as well as JSON fragments."""
    return _SECRET_TEXT_RE.sub(r"\g<key>***", value)


def _mask_snapshot_text(value: str) -> str:
    """Leave DSL template references intact while masking literal assignments."""
    return _SECRET_TEXT_RE.sub(
        lambda match: match.group(0) if "${" in match.group("value") else f"{match.group('key')}***",
        value,
    )


def _mask_code_literals(code: str) -> str:
    """Mask string literals assigned to secret names, never type annotations."""
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return code

    def secret_target(target: ast.expr) -> bool:
        if isinstance(target, ast.Name):
            return _SECRET_KEY_RE.search(target.id) is not None
        if isinstance(target, ast.Attribute):
            return _SECRET_KEY_RE.search(target.attr) is not None
        if isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant):
            return isinstance(target.slice.value, str) and _SECRET_KEY_RE.search(target.slice.value) is not None
        return False

    candidates: list[ast.expr] = []

    def static_string_literals(value: ast.expr | None) -> list[ast.expr]:
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            return [value]
        if isinstance(value, ast.JoinedStr) and all(
            isinstance(part, ast.Constant) and isinstance(part.value, str) for part in value.values
        ):
            return [value]
        if isinstance(value, ast.BinOp) and isinstance(value.op, ast.Add):
            left = static_string_literals(value.left)
            right = static_string_literals(value.right)
            return [*left, *right] if left and right else []
        if isinstance(value, ast.BinOp) and isinstance(value.op, ast.Mult):
            if isinstance(value.left, ast.Constant) and type(value.left.value) is int:
                return static_string_literals(value.right)
            if isinstance(value.right, ast.Constant) and type(value.right.value) is int:
                return static_string_literals(value.left)
        return []

    def add_literal(value: ast.expr | None) -> None:
        candidates.extend(static_string_literals(value))

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(secret_target(target) for target in node.targets):
            add_literal(node.value)
        elif isinstance(node, ast.AnnAssign) and secret_target(node.target):
            add_literal(node.value)
        elif isinstance(node, ast.NamedExpr) and secret_target(node.target):
            add_literal(node.value)
        elif isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values, strict=True):
                if isinstance(key, ast.Constant) and isinstance(key.value, str) and _SECRET_KEY_RE.search(key.value):
                    add_literal(value)
        elif isinstance(node, ast.Call):
            for keyword in node.keywords:
                if keyword.arg is not None and _SECRET_KEY_RE.search(keyword.arg):
                    add_literal(keyword.value)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            positional = [*node.args.posonlyargs, *node.args.args]
            if node.args.defaults:
                for argument, default in zip(positional[-len(node.args.defaults) :], node.args.defaults, strict=True):
                    if _SECRET_KEY_RE.search(argument.arg):
                        add_literal(default)
            for argument, default in zip(node.args.kwonlyargs, node.args.kw_defaults, strict=True):
                if _SECRET_KEY_RE.search(argument.arg):
                    add_literal(default)

    lines = code.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line.encode("utf-8")))
    replacements: dict[tuple[int, int], bytes] = {}
    for literal in candidates:
        segment = ast.get_source_segment(code, literal)
        if segment is None or literal.end_lineno is None or literal.end_col_offset is None:
            continue
        quote = next((mark for mark in ('"""', "'''", '"', "'") if segment.startswith(mark)), '"')
        start = offsets[literal.lineno - 1] + literal.col_offset
        end = offsets[literal.end_lineno - 1] + literal.end_col_offset
        replacements[(start, end)] = f"{quote}***{quote}".encode("utf-8")
    result = code.encode("utf-8")
    for (start, end), replacement in sorted(replacements.items(), reverse=True):
        result = result[:start] + replacement + result[end:]
    return result.decode("utf-8")


def _sanitize(value: Any, *, max_len: int) -> Any:
    """Normalize arbitrary runtime data before key and text redaction."""
    if isinstance(value, dict):
        return {
            str(key): _REDACTED if _SECRET_KEY_RE.search(str(key)) else _sanitize(item, max_len=max_len)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_sanitize(item, max_len=max_len) for item in value]
    if isinstance(value, str):
        return redact(_mask_text(value), max_len=max_len)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    normalized = json.loads(json.dumps(value, default=str))
    return _sanitize(normalized, max_len=max_len)


def _sanitize_snapshot(snapshot: str) -> tuple[str, int]:
    """Keep the full DSL while masking literals and retaining env references."""
    if not snapshot:
        return "", 0
    try:
        definition = yaml.safe_load(snapshot)
    except yaml.YAMLError:
        return _mask_text(snapshot), 0
    if not isinstance(definition, dict):
        return _mask_text(snapshot), 0
    nodes = definition.get("nodes")
    node_count = len(nodes) if isinstance(nodes, list) else 0

    def scrub_ref(ref: Any) -> Any:
        if not isinstance(ref, dict):
            return _REDACTED
        return {str(key): scrub(item) if key in {"env", "provider"} else _REDACTED for key, item in ref.items()}

    def scrub_secret_value(value: Any) -> Any:
        if value is None or value == "":
            return value
        if isinstance(value, dict) and set(value) == {"ref"}:
            return scrub(value)
        if isinstance(value, dict):
            return {str(key): scrub_secret_value(item) for key, item in value.items()}
        if isinstance(value, list):
            return [scrub_secret_value(item) for item in value]
        if isinstance(value, str) and "${" in value:
            return _mask_snapshot_text(value)
        return _REDACTED

    def scrub(
        value: Any,
        *,
        root: bool = False,
        path: tuple[str, ...] = (),
        llm_config: bool = False,
    ) -> Any:
        if isinstance(value, dict):
            cleaned: dict[str, Any] = {}
            field_is_secret = _SECRET_KEY_RE.search(str(value.get("key", ""))) is not None
            for key, item in value.items():
                name = str(key)
                if root and key == "secrets" and isinstance(item, dict):
                    cleaned[name] = {str(ref_name): scrub_ref(ref) for ref_name, ref in item.items()}
                elif path == ("nodes", "[]") and name == "config" and value.get("type") in {"llm", "react"}:
                    config_model = LLMConfig if value["type"] == "llm" else ReactConfig
                    try:
                        config_model.model_validate(item)
                    except ValidationError:
                        cleaned[name] = scrub(item, path=(*path, name))
                    else:
                        cleaned[name] = scrub(item, path=(*path, name), llm_config=True)
                elif key == "code" and isinstance(item, str):
                    cleaned[name] = _mask_code_literals(item)
                elif llm_config and name in {"max_tokens", "api_key_env", "base_url_env"}:
                    cleaned[name] = scrub(item, path=(*path, name))
                elif _SECRET_KEY_RE.search(name) or (field_is_secret and key == "default"):
                    cleaned[name] = scrub_secret_value(item)
                else:
                    cleaned[name] = scrub(item, path=(*path, name))
            return cleaned
        if isinstance(value, list):
            return [scrub(item, path=(*path, "[]")) for item in value]
        if isinstance(value, str):
            return _mask_snapshot_text(value)
        return value

    return yaml.safe_dump(scrub(definition, root=True), sort_keys=False, allow_unicode=True), node_count


class DbRunRecorder:
    """Persist each audit transition in a fresh host-owned SQLModel session."""

    def __init__(self, session_factory: Callable[[], Session]) -> None:
        """Store a factory; no Session is retained across recorder calls."""
        self._session_factory = session_factory
        self._pending_loops: dict[tuple[str, str, str], int] = {}
        self._loop_lock = Lock()
        self._pending_nodes: ContextVar[tuple[tuple[str, str, int], ...]] = ContextVar(
            "workflow_pending_node_rows", default=()
        )

    def start_run(self, ctx: RunContext) -> None:
        """Commit a running row before execution begins."""
        snapshot, node_count = _sanitize_snapshot(ctx.definition_snapshot)
        row = WorkflowRun(
            workflow_id=ctx.workflow_id,
            run_id=ctx.run_id,
            status="running",
            input_data=_sanitize(ctx.input_data, max_len=500),
            root_run_id=ctx.root_run_id or ctx.run_id,
            parent_run_id=ctx.parent_run_id,
            parent_node_key=ctx.parent_node_key,
            session_id=ctx.session_id,
            trace_id=ctx.trace_id,
            workflow_version=ctx.workflow_version,
            kind=ctx.kind,
            mode=ctx.mode,
            trigger=ctx.trigger,
            definition_snapshot=snapshot,
            created_by=ctx.created_by,
            node_count=node_count,
        )
        with self._session_factory() as session:
            try:
                session.add(row)
                session.commit()
            except Exception:
                session.rollback()
                raise

    def finish_run(self, run_id: str, result: RunResult) -> None:
        """Update the exact running row with the final result."""
        with self._session_factory() as session:
            try:
                row = session.exec(select(WorkflowRun).where(WorkflowRun.run_id == run_id)).one()
                row.status = result.status
                row.output_data = _sanitize(result.output, max_len=10_000)
                row.error_message = _sanitize(result.error_message, max_len=10_000)
                row.execution_logs = [
                    _sanitize(log.model_dump(mode="json"), max_len=500) for log in result.execution_logs
                ]
                row.duration_ms = result.duration_ms
                session.add(row)
                session.commit()
            except Exception:
                session.rollback()
                raise

    def start_node(self, run_id: str, node_key: str, node_type: str, inputs: dict) -> None:
        """Commit a running node row and retain its ID in this invocation."""
        row = WorkflowNodeRunAsset(
            run_id=run_id,
            node_key=node_key,
            node_type=node_type,
            status="running",
            inputs=_sanitize(inputs, max_len=500),
            started_at=datetime.now(UTC),
        )
        with self._session_factory() as session:
            try:
                session.add(row)
                session.commit()
                session.refresh(row)
                row_id = row.id
            except Exception:
                session.rollback()
                raise
        if row_id is None:
            raise LookupError("persisted node row has no id")
        activation = _LOOP_ACTIVATION.get()
        if activation is not None:
            with self._loop_lock:
                self._pending_loops[(run_id, node_key, activation)] = row_id
        else:
            self._pending_nodes.set((*self._pending_nodes.get(), (run_id, node_key, row_id)))

    def finish_node(
        self,
        run_id: str,
        node_key: str,
        outputs: dict | None,
        error: str | None,
        meta: NodeMeta,
    ) -> None:
        """Finish only the row started in this execution context."""
        pending = self._pending_nodes.get()
        index = next(
            (index for index in range(len(pending) - 1, -1, -1) if pending[index][:2] == (run_id, node_key)),
            None,
        )
        activation = _LOOP_ACTIVATION.get()
        if activation is not None:
            with self._loop_lock:
                row_id = self._pending_loops.pop((run_id, node_key, activation), None)
            if row_id is None:
                raise LookupError("no pending row for this loop activation")
        elif index is not None:
            row_id = pending[index][2]
        else:
            raise LookupError("no pending node row for this execution context")
        try:
            with self._session_factory() as session:
                try:
                    row = session.get(WorkflowNodeRunAsset, row_id)
                    if row is None:
                        raise LookupError("pending node row is missing")
                    row.status = "failed" if error is not None else "success"
                    row.outputs = _sanitize(outputs or {}, max_len=10_000)
                    row.error = _sanitize(error, max_len=10_000)
                    row.attempt = meta.attempt
                    row.iteration_index = meta.iteration_index
                    row.sub_run_id = meta.sub_run_id
                    row.span_id = meta.span_id
                    row.tokens = dict(meta.tokens) if meta.tokens is not None else None
                    row.meta = _sanitize(
                        {
                            **meta.meta,
                            **({"execution_id": meta.execution_id} if meta.execution_id is not None else {}),
                        },
                        max_len=500,
                    )
                    row.finished_at = datetime.now(UTC)
                    started = row.started_at
                    if started is not None and started.tzinfo is None:
                        started = started.replace(tzinfo=UTC)
                    row.duration_ms = (
                        (row.finished_at - started).total_seconds() * 1000.0 if started is not None else None
                    )
                    session.add(row)
                    session.commit()
                except Exception:
                    session.rollback()
                    raise
        finally:
            if activation is None and index is not None:
                self._pending_nodes.set((*pending[:index], *pending[index + 1 :]))

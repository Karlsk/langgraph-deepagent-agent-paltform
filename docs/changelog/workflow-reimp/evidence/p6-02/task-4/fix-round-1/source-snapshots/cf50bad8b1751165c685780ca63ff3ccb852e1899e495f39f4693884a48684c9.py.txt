"""Request-local bounded implementation of the frozen workflow audit port."""

import math
from collections.abc import Iterator
from contextlib import contextmanager
from threading import Lock
from time import monotonic
from typing import Any, Literal, cast

from pydantic import JsonValue

from app.schemas.workflow_debug import (
    DebugLimits,
    DebugNodeView,
    DebugProcessSnapshot,
    DebugProjectionIssue,
    DebugRunView,
)
from app.services.workflow._audit_redaction import _mask_text
from app.services.workflow.debug_projection import _json_bytes, _project_debug_payload
from app.workflow._audit import _LOOP_ACTIVATION, _NODE_META
from app.workflow.models import RunResult
from app.workflow.ports import NodeMeta, RunContext

_Reason = Literal["record_limit", "byte_limit", "recorder_error"]


def _identity(value: Any) -> str:
    """Keep actual identities or omit the record; never truncate into collisions."""
    if type(value) is not str or not value or len(value) > 500 or _mask_text(value) != value:
        raise ValueError("invalid display identity")
    value.encode("utf-8")
    return value


def _optional_identity(value: str | None) -> str | None:
    return None if value is None else _identity(value)


def _integer(value: int) -> int:
    if type(value) is not int or value.bit_length() > 63:
        raise ValueError("invalid display integer")
    return value


def _completion_reserve(view: DebugNodeView | DebugRunView | None) -> int:
    """Reserve mandatory attempt growth and a truthful nullable iteration omission."""
    if isinstance(view, DebugNodeView) and view.status == "running":
        return 20 - _json_bytes(view.attempt) + max(0, 4 - _json_bytes(view.iteration_index))
    return 0


class MemoryRunRecorder:
    """Collect real starts/finishes, sharing one lock across all graph workers.

    The optional display budget covers three compact JSON arrays, including
    separators and issues. Below their six framing bytes all arrays stay empty.
    Fixed incomplete/reason flags belong to the response envelope. Pairing maps
    contain only admitted records, never a set of rejected execution IDs.
    """

    def __init__(self, *, limits: DebugLimits) -> None:
        """Retain only immutable limits and this request's bounded collections."""
        self._limit = limits.process_bytes
        self._node_limit = limits.process_nodes
        self._lock = Lock()
        self._runs: dict[str, DebugRunView] = {}
        self._nodes: dict[tuple[str, str, str], DebugNodeView] = {}
        self._started: dict[tuple[str, str, str], float] = {}
        self._sizes: dict[tuple[str, ...], int] = {}
        self._issues: list[DebugProjectionIssue] = []
        self._reasons: list[_Reason] = []
        self._used = 6
        self._reserved = 0
        self._closed = False
        self._accepted_nodes = 0

    @contextmanager
    def _collect(self) -> Iterator[None]:
        with self._lock:
            try:
                yield
            except Exception:  # noqa: BLE001 — collector failure cannot change execution
                self._reason("recorder_error")

    def _reason(self, reason: _Reason) -> None:
        if reason not in self._reasons:
            self._reasons.append(reason)
        if reason in ("record_limit", "byte_limit"):
            self._closed = True

    def _payload(
        self, value: Any, *, max_text: int, path: list[str], issues: list[DebugProjectionIssue], reclaim: int = 0
    ) -> JsonValue:
        projected, found, omitted = _project_debug_payload(
            value, max_text=max_text, max_bytes=max(0, self._limit - self._used - self._reserved + reclaim)
        )
        if omitted:
            self._reason("byte_limit" if not found or found[0].kind == "payload_omitted" else "recorder_error")
        for issue in found:
            issues.append(DebugProjectionIssue(kind=issue.kind, path=[*path, *issue.path]))
        return projected

    def _add_issues(self, issues: list[DebugProjectionIssue]) -> None:
        for issue in issues:
            if issue in self._issues:
                continue
            size = _json_bytes(issue.model_dump()) + bool(self._issues)
            if self._used + self._reserved + size > self._limit:
                self._reason("byte_limit")
                # One aggregate marker replaces all location detail if needed.
                aggregate = DebugProjectionIssue(kind="payload_omitted", path=[])
                old_size = sum(_json_bytes(item.model_dump()) for item in self._issues) + max(0, len(self._issues) - 1)
                new_size = _json_bytes(aggregate.model_dump())
                if self._used + self._reserved - old_size + new_size <= self._limit:
                    self._issues = [aggregate]
                    self._used += new_size - old_size
                return
            self._issues.append(issue)
            self._used += size

    def _store(
        self, key: tuple[str, ...], view: DebugNodeView | DebugRunView, issues: list[DebugProjectionIssue]
    ) -> bool:
        old_size = self._sizes.get(key, 0)
        node_key = cast(tuple[str, str, str], key[1:])
        old_view = self._nodes.get(node_key) if isinstance(view, DebugNodeView) else self._runs.get(key[1])
        old_reserve = _completion_reserve(old_view)
        new_reserve = _completion_reserve(view)
        count = len(self._nodes) if isinstance(view, DebugNodeView) else len(self._runs)
        separator = int(not old_size and count > 0)
        available = self._limit - self._used + old_size - self._reserved + old_reserve - new_reserve - separator
        data = view.model_dump()
        size = _json_bytes(data)
        if size > available:
            self._reason("byte_limit")
            groups = (
                (("inputs", "outputs", "error", "tokens", "meta", "duration_ms"), ("iteration_index", "sub_run_id"))
                if isinstance(view, DebugNodeView)
                else (("error", "duration_ms"),)
            )
            # Prefer shedding the largest diagnostic; keep actual linkage and
            # iteration when that is sufficient. Null must save bytes, never
            # grow a cheap actual value such as {}, index 0 or a short ID.
            omitted: dict[str, None] = {}
            for fields in groups:
                savings = sorted(((_json_bytes(data[name]) - 4, name) for name in fields), reverse=True)
                for saved, name in savings:
                    if size <= available or saved <= 0:
                        break
                    omitted[name] = None
                    size -= saved
            view = view.model_copy(update=omitted)
            issues = [DebugProjectionIssue(kind="payload_omitted", path=[])]
        if size > available:
            # Reject an unadmittable start without retaining its identity.
            # Accepted finishes fit: their mandatory growth was reserved and
            # their nullable details can never be larger than the start row.
            self._add_issues(issues)
            return False
        self._used += size + separator - old_size
        self._reserved += new_reserve - old_reserve
        self._sizes[key] = size
        if isinstance(view, DebugNodeView):
            self._nodes[cast(tuple[str, str, str], key[1:])] = view
        else:
            self._runs[key[1]] = view
        self._add_issues(issues)
        return True

    def start_run(self, ctx: RunContext) -> None:
        """Record only run identity, never copy snapshots, inputs or logs."""
        with self._collect():
            if self._closed:
                return
            run_id = _identity(ctx.run_id)
            if run_id in self._runs:
                self._reason("recorder_error")
                return
            view = DebugRunView(
                run_id=run_id,
                workflow_id=_identity(ctx.workflow_id),
                root_run_id=_identity(ctx.root_run_id or run_id),
                parent_run_id=_optional_identity(ctx.parent_run_id),
                parent_node_key=_optional_identity(ctx.parent_node_key),
                kind=cast(Literal["task", "chat"], ctx.kind),
                base_version=_integer(ctx.workflow_version),
                status="running",
                duration_ms=None,
                error=None,
            )
            self._store(("run", run_id), view, [])

    def finish_run(self, run_id: str, result: RunResult) -> None:
        """Retain actual run status even when optional diagnostics are omitted."""
        with self._collect():
            run_id = _identity(run_id)
            old = self._runs.get(run_id)
            if old is None:
                if not self._closed:
                    self._reason("recorder_error")
                return
            issues: list[DebugProjectionIssue] = []
            error = self._payload(
                result.error_message,
                max_text=10_000,
                path=["runs", "error"],
                issues=issues,
                reclaim=self._sizes[("run", run_id)],
            )
            duration = result.duration_ms
            if not math.isfinite(duration):
                raise ValueError("invalid duration")
            view = DebugRunView(
                **{**old.model_dump(), "status": result.status, "duration_ms": duration, "error": error}
            )
            self._store(("run", run_id), view, issues)

    def start_node(self, run_id: str, node_key: str, node_type: str, inputs: dict) -> None:
        """Admit one real activation using engine context, never guessed IDs."""
        with self._collect():
            if self._closed:
                return
            if self._accepted_nodes >= self._node_limit:
                self._reason("record_limit")
                return
            meta = _NODE_META.get()
            activation = _LOOP_ACTIVATION.get()
            execution_id = activation if activation is not None else meta.execution_id if meta is not None else None
            key = (_identity(run_id), _identity(node_key), _identity(execution_id))
            if key in self._nodes:
                self._reason("recorder_error")
                return
            issues: list[DebugProjectionIssue] = []
            payload = self._payload(inputs, max_text=500, path=["nodes", "inputs"], issues=issues)
            view = DebugNodeView(
                run_id=key[0],
                execution_id=key[2],
                node_key=key[1],
                node_type=_identity(node_type),
                status="running",
                attempt=_integer(meta.attempt) if meta is not None and activation is None else 1,
                iteration_index=_integer(meta.iteration_index)
                if meta is not None and meta.iteration_index is not None and activation is None
                else None,
                sub_run_id=None,
                inputs=cast(dict[str, JsonValue] | None, payload),
                outputs=None,
                error=None,
                duration_ms=None,
                tokens=None,
                meta=None,
            )
            if self._store(("node", *key), view, issues):
                self._started[key] = monotonic()
                self._accepted_nodes += 1

    def finish_node(self, run_id: str, node_key: str, outputs: dict | None, error: str | None, meta: NodeMeta) -> None:
        """Update only this admitted activation; rejected finishes add no state."""
        with self._collect():
            activation = _LOOP_ACTIVATION.get()
            key = (
                _identity(run_id),
                _identity(node_key),
                _identity(activation if activation is not None else meta.execution_id),
            )
            old = self._nodes.get(key)
            if old is None or key not in self._started:
                if not self._closed:
                    self._reason("recorder_error")
                return
            issues: list[DebugProjectionIssue] = []
            reclaim = self._sizes[("node", *key)] + _completion_reserve(old)
            projected_outputs = self._payload(
                outputs, max_text=10_000, path=["nodes", "outputs"], issues=issues, reclaim=reclaim
            )
            projected_error = self._payload(
                error, max_text=10_000, path=["nodes", "error"], issues=issues, reclaim=reclaim
            )
            projected_meta = self._payload(
                meta.meta, max_text=500, path=["nodes", "meta"], issues=issues, reclaim=reclaim
            )
            projected_tokens = self._payload(
                meta.tokens, max_text=500, path=["nodes", "tokens"], issues=issues, reclaim=reclaim
            )
            if projected_tokens is not None and (
                type(projected_tokens) is not dict
                or any(type(value) is not int for value in projected_tokens.values())
            ):
                projected_tokens = None
                self._reason("recorder_error")
                issues.append(DebugProjectionIssue(kind="non_json_value", path=["nodes", "tokens"]))
            view = DebugNodeView(
                **{
                    **old.model_dump(),
                    "status": "failed" if error is not None else "success",
                    "attempt": _integer(meta.attempt),
                    "iteration_index": _integer(meta.iteration_index) if meta.iteration_index is not None else None,
                    "sub_run_id": _optional_identity(meta.sub_run_id),
                    "outputs": projected_outputs,
                    "error": projected_error,
                    "duration_ms": round((monotonic() - self._started[key]) * 1000, 3),
                    "tokens": projected_tokens,
                    "meta": projected_meta,
                }
            )
            if self._store(("node", *key), view, issues):
                self._started.pop(key)

    def snapshot(self) -> DebugProcessSnapshot:
        """Copy only admitted finite projections while holding the writer lock."""
        with self._lock:
            reasons = list(self._reasons)
            if (
                self._started or any(run.status == "running" for run in self._runs.values())
            ) and "recorder_error" not in reasons:
                reasons.append("recorder_error")
            return DebugProcessSnapshot(
                runs=[row.model_copy(deep=True) for row in self._runs.values()],
                nodes=[row.model_copy(deep=True) for row in self._nodes.values()],
                process_incomplete=bool(reasons),
                process_reasons=reasons,
                projection_issues=[issue.model_copy(deep=True) for issue in self._issues],
            )

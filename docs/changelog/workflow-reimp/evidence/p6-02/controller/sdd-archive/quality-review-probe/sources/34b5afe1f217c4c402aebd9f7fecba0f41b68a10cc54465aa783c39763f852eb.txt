"""VarPool: read-only view over LangGraph state plus per-node write collector.

Frozen signatures live in CONTRACT-v2 §4.2 (AD-V2-14, v2.2.2 constructor
extension). No cross-node mutable shared state (R14): fan-out pools never see
each other's pending writes.
"""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from typing import Any, TypeAlias

from app.workflow.dsl import StateVar
from app.workflow.models import InvalidRefError, MissingRefError, WriteOutOfScopeError

RESERVED_ROOTS: tuple[str, ...] = (
    "sys",
    "input",
    "nodes",
    "output",
    "config",
    "secrets",
    "state",
)
_REF_ROOTS: frozenset[str] = frozenset({"sys", "input", "output", "config", "secrets"})
RefPath: TypeAlias = tuple[str, ...]
_MISSING: Any = object()
_CURSOR_SUFFIX = ".__cursor__"


def channel_name_for(path: RefPath) -> tuple[str, tuple[str, ...]]:
    """Map a RefPath to (LangGraph channel name, remaining segments).

    Single mapping point for every reserved root (CONTRACT §4.2):
    ``("nodes", key, "outputs", rest...) -> (f"nodes__{key}__outputs", rest)``,
    ``("nodes", key, "meta", rest...) -> (f"nodes__{key}__meta", rest)``,
    ``("state", var) -> (f"state__{var}", ())``. Illegal root, truncated node
    path or non-flat state path raises InvalidRefError.
    """
    if not path:
        raise InvalidRefError("ref path must not be empty")
    root = path[0]
    if root == "nodes":
        if len(path) < 3:
            raise InvalidRefError(
                f"node ref path needs <nodes> <key> <outputs|meta>: {'.'.join(path)}"
            )
        kind = path[2]
        if kind == "outputs":
            return (f"nodes__{path[1]}__outputs", path[3:])
        if kind == "meta":
            return (f"nodes__{path[1]}__meta", path[3:])
        raise InvalidRefError(
            f"node ref segment 3 must be outputs|meta, got {kind!r}: {'.'.join(path)}"
        )
    if root == "state":
        if len(path) != 2:
            raise InvalidRefError(
                f"state ref must be exactly <state> <var>: {'.'.join(path)}"
            )
        return (f"state__{path[1]}", ())
    if root in _REF_ROOTS:
        return (root, path[1:])
    raise InvalidRefError(f"illegal ref root {root!r}: {'.'.join(path)}")


class VarPool:
    """Read-only state view + pending-write collector for one node run.

    Reads see the run state (plus the iteration overlay); writes accumulate in a
    private pending map handed out by :meth:`drain` as channel updates.
    ``overlay`` shadows ``sys.iteration_index`` / ``sys.iteration_item``.
    """

    def __init__(
        self,
        state: Mapping[str, Any],
        *,
        writer_key: str | None = None,
        overlay: Mapping[str, Any] | None = None,
        state_vars: Mapping[str, StateVar] | None = None,
        writer_kind: str | None = None,
    ) -> None:
        """Bind the state view, write identity and optional state-var declarations.

        EXP-VARCHAN 备忘 1: LangGraph hands nodes the state *model instance*, not a
        Mapping; normalize via ``dict(state)`` so the frozen §4.2 signature stands.
        """
        self._state = state if isinstance(state, Mapping) else dict(state)
        self._writer_key = writer_key
        self._overlay = deepcopy(dict(overlay)) if overlay else {}
        self._state_vars = state_vars
        self._writer_kind = writer_kind
        self._pending: dict[str, Any] = {}
        self._pending_sys: dict[str, Any] = {}

    # --- reads ---

    def get(self, path: RefPath) -> Any:
        """Return a detached value at ``path``; raise MissingRefError on absence."""
        channel, rest = channel_name_for(path)
        current = self._channel_value(channel)
        for segment in rest:
            if isinstance(current, Mapping) and segment in current:
                current = current[segment]
            else:
                raise MissingRefError(f"ref not found: {'.'.join(path)}")
        return deepcopy(current)

    def get_or(self, path: RefPath, default: Any = None) -> Any:
        """Like :meth:`get` but returns ``default`` on a miss (shape errors still raise)."""
        try:
            return self.get(path)
        except MissingRefError:
            return default

    def has(self, path: RefPath) -> bool:
        """True when ``path`` resolves to a value, including an explicit None."""
        try:
            self.get(path)
        except MissingRefError:
            return False
        return True

    def snapshot(self) -> dict[str, Any]:
        """Return a nested copy of every channel, for audit export."""
        channels = {name: deepcopy(value) for name, value in self._state.items()}
        if self._overlay:
            merged = {**deepcopy(self._channel_value("sys")), **deepcopy(self._overlay)}
            channels["sys"] = merged
        return channels

    def _channel_value(self, channel: str) -> Any:
        value = self._state.get(channel, _MISSING)
        if channel == "sys":
            sys_value = {} if value is _MISSING else value
            return {**sys_value, **self._overlay} if self._overlay else sys_value
        if value is _MISSING:
            raise MissingRefError(f"ref not found: channel {channel!r} is absent")
        return value

    # --- writes (collected into pending) ---

    def set(self, field: str, value: Any) -> None:
        """Collect ``field`` into this node's own outputs channel update."""
        key = self._assert_writable()
        outputs = self._pending.setdefault(f"nodes__{key}__outputs", {})
        outputs[field] = deepcopy(value)

    def set_meta(self, key: str, value: Any) -> None:
        """Collect ``key`` into this node's own meta channel update."""
        writer = self._assert_writable()
        meta = self._pending.setdefault(f"nodes__{writer}__meta", {})
        meta[key] = deepcopy(value)

    def set_system(self, key: str, value: Any) -> None:
        """Collect a ``sys.*`` key; reserved for cursor / engine bootstrap nodes."""
        writer = self._assert_writable()
        if not writer.endswith(_CURSOR_SUFFIX):
            raise WriteOutOfScopeError(
                f"set_system is reserved for cursor/engine nodes, got {writer!r}"
            )
        self._pending_sys[key] = deepcopy(value)

    def set_state(self, var: str, value: Any) -> None:
        """Collect a state write (V-19): assign-only, add wraps / last overwrites."""
        self._assert_writable()
        if self._writer_kind != "assign":
            raise WriteOutOfScopeError(
                f"state writes are reserved for assign nodes, got writer_kind={self._writer_kind!r}"
            )
        declared = self._state_vars or {}
        if var not in declared:
            raise WriteOutOfScopeError(f"state var {var!r} is not declared in workflow state")
        channel = f"state__{var}"
        if declared[var].reducer == "add":
            self._pending[channel] = self._pending.get(channel, []) + [deepcopy(value)]
        else:
            self._pending[channel] = deepcopy(value)

    def drain(self) -> dict[str, Any]:
        """Hand out detached channel updates and reset the collector."""
        drained = dict(self._pending)
        if self._pending_sys:
            drained["sys"] = {**self._channel_value("sys"), **self._pending_sys}
        drained = deepcopy(drained)
        self._pending.clear()
        self._pending_sys.clear()
        return drained

    def _assert_writable(self) -> str:
        """Reject read-only pools and return the bound writer key."""
        if self._writer_key is None:
            raise WriteOutOfScopeError("pool is read-only (writer_key=None)")
        return self._writer_key

    # --- derived views ---

    def iteration_overlay(self, index: int, item: Any) -> VarPool:
        """Return a read-only view with ``sys.iteration_index/item`` shadowed."""
        return VarPool(
            self._state,
            overlay={**self._overlay, "iteration_index": index, "iteration_item": item},
            state_vars=self._state_vars,
        )

    def scoped(self, writer_key: str) -> VarPool:
        """Return the same view under a different write identity (no state writes)."""
        return VarPool(
            self._state,
            writer_key=writer_key,
            overlay=self._overlay,
            state_vars=self._state_vars,
        )


__all__ = [
    "RESERVED_ROOTS",
    "InvalidRefError",
    "MissingRefError",
    "RefPath",
    "VarPool",
    "WriteOutOfScopeError",
    "channel_name_for",
]

"""Variable catalog: the editor picker's single data source (spec-p2 §3.6, CONTRACT §4.6).

A pure projection of a ``WorkflowDefinition`` into every reference path the
save-time rules accept, so the picker and ``validation.check_refs`` cannot
drift apart: the same closed ``sys`` key set, the same **effective** node
outputs contract, the same ``type: json`` blackbox rule (§3.4 hard rule 2) and
the same ``MAX_FIELDS_DEPTH`` ceiling. No I/O and no ``app.core`` imports
(AD-02) — the composition root serving it is ``api.py``'s
``GET /workflows/{id}/catalog``, which reads the registry's in-memory
definition so an uncompiled draft is catalogued too (§4.16).
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Literal

from pydantic import BaseModel

from app.workflow.dsl import FieldDef, FieldType, WorkflowDefinition
from app.workflow.validation import (
    MAX_FIELDS_DEPTH,
    SYS_BOOTSTRAP_KEYS,
    SYS_CHAT_KEYS,
    SYS_LOOP_KEYS,
    effective_outputs,
    raw_loop_bodies,
)


class CatalogEntry(BaseModel):
    """One pickable reference: its full ref path, its type, an optional hint."""

    path: list[str]
    type: str
    description: str = ""


class NodeCatalog(BaseModel):
    """One node's visible contract; ``scope`` drives the picker's body filter."""

    key: str
    kind: str
    outputs: list[CatalogEntry] = []
    meta: list[CatalogEntry] = []
    scope: Literal["global", "loop_body"] = "global"
    loop_key: str | None = None


class VariableCatalog(BaseModel):
    """The frozen §4.6 catalog shape — deliberately without a ``secrets`` section (R5)."""

    sys: list[CatalogEntry]
    input: list[CatalogEntry]
    config: list[CatalogEntry]
    state: list[CatalogEntry]
    nodes: dict[str, NodeCatalog]


# Types are catalog-only knowledge (validation judges key membership, not types);
# the key set is drift-locked against validation's closed sets in test_catalog.py.
_SYS_TYPES: dict[str, str] = {
    "trace_id": "str",
    "run_id": "str",
    "started_at": "str",
    "history": "list",
    "history_text": "str",
    "iteration_index": "int",
    "iteration_item": "json",
}

# The only meta key a ref may use (CONTRACT §12-6 closed 2026-09-24).
_META_TYPES: dict[str, str] = {"finished_at": "str"}

# Config values are host-owned: only the top-level key is a contract, so the
# picker gets the blackbox type (validation's flat-root rule).
_HOST_OWNED_TYPE: str = FieldType.json.value


def _entry(path: list[str], type_: str, description: str = "") -> CatalogEntry:
    """Build one catalog entry."""
    return CatalogEntry(path=path, type=type_, description=description)


def _visible_sys_keys(defn: WorkflowDefinition) -> set[str]:
    """The closed ``sys`` subset this definition actually exposes.

    Chat history is kind-gated (V-12) and the iteration cursor only exists once
    a loop injects it (``VarPool.iteration_overlay``), so listing them for a
    loopless task definition would offer refs ``check_refs`` rejects.
    """
    keys = set(SYS_BOOTSTRAP_KEYS)
    if defn.kind == "chat":
        keys |= SYS_CHAT_KEYS
    if any(node.type == "loop" for node in defn.nodes):
        keys |= SYS_LOOP_KEYS
    return keys


def _sys_entries(defn: WorkflowDefinition) -> list[CatalogEntry]:
    """Catalogue ``sys`` in the frozen table order, filtered to the visible keys."""
    visible = _visible_sys_keys(defn)
    return [_entry(["sys", key], type_) for key, type_ in _SYS_TYPES.items() if key in visible]


def _expand_fields(fields: list[FieldDef], prefix: list[str], depth: int = 1) -> Iterator[CatalogEntry]:
    """One entry per declared field, recursing into objects up to the ref ceiling.

    A ``type: json`` field is never expanded (§3.4 hard rule 2: passable as a
    whole, sub-paths forbidden), and nesting stops at ``MAX_FIELDS_DEPTH`` —
    the same ceiling ``check_refs`` enforces, so the picker cannot offer a path
    that would fail to save.
    """
    for field in fields:
        path = [*prefix, field.key]
        yield _entry(path, field.type.value, field.description)
        if field.type is FieldType.object and field.fields and depth < MAX_FIELDS_DEPTH:
            yield from _expand_fields(field.fields, path, depth + 1)


def _config_entries(defn: WorkflowDefinition) -> list[CatalogEntry]:
    """Top-level config keys only — nested values are host-owned, not a contract."""
    return [_entry(["config", key], _HOST_OWNED_TYPE) for key in defn.config]


def _state_entries(defn: WorkflowDefinition) -> list[CatalogEntry]:
    """Restricted globals (V-19), annotated with the reducer that decides writes."""
    return [
        _entry(["state", name], var.type.value, f"reducer={var.reducer}")
        for name, var in defn.state.items()
    ]


def _loop_owners(defn: WorkflowDefinition) -> dict[str, str]:
    """Owning loop per body member, from the declared ``config.body`` (§5.1).

    Membership is declared, never edge-inferred — the same source
    ``validation.raw_loop_bodies`` judges loop structure from. A member belongs
    to exactly one body (cross-containment is LOOP_NESTED_CROSS), so the map is
    the innermost enclosing loop by construction.
    """
    return {member: key for key, members in raw_loop_bodies(defn).items() for member in members}


def _node_catalog(defn: WorkflowDefinition, owners: dict[str, str]) -> dict[str, NodeCatalog]:
    """Per-node contracts, keyed by node key in declaration order."""
    catalogs: dict[str, NodeCatalog] = {}
    for node in defn.nodes:
        loop_key = owners.get(node.key)
        catalogs[node.key] = NodeCatalog(
            key=node.key,
            kind=node.type,
            outputs=list(_expand_fields(effective_outputs(node), ["nodes", node.key, "outputs"])),
            meta=[
                _entry(["nodes", node.key, "meta", key], type_) for key, type_ in _META_TYPES.items()
            ],
            scope="loop_body" if loop_key is not None else "global",
            loop_key=loop_key,
        )
    return catalogs


def build_catalog(defn: WorkflowDefinition) -> VariableCatalog:
    """Project ``defn`` into the variable catalog served to the editor (§4.6).

    Args:
        defn: The DSL definition to catalogue; only its declared contracts are read.

    Returns:
        A ``VariableCatalog`` whose entries are full ref paths ready to be
        dropped into ``{ref: [...]}`` / ``${...}`` value syntax.
    """
    return VariableCatalog(
        sys=_sys_entries(defn),
        input=list(_expand_fields(defn.inputs, ["input"])),
        config=_config_entries(defn),
        state=_state_entries(defn),
        nodes=_node_catalog(defn, _loop_owners(defn)),
    )

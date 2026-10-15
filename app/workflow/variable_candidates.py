"""Consumer-aware declaration projection using the existing reference proof (§4.21)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from app.workflow.catalog import CatalogEntry, build_catalog
from app.workflow.dsl import FieldDef, FieldType, WorkflowDefinition
from app.workflow.editor_contracts import VariableCandidate, VariableCandidates, VariableConsumer
from app.workflow.node_types import get_node_descriptor, list_node_descriptors
from app.workflow.snippet_models import _snippet_wire
from app.workflow.validation import (
    ValidationContext,
    ValidationIssue,
    ValidationReport,
    _RefPhase,
    _RefScope,
    _RefSite,
    _check_ref_site,
    _iter_ref_sites,
    _ref_type_compatible,
    _selected_child,
    _subworkflow_config,
)

_ALL_TYPES = frozenset(FieldType)


@dataclass(frozen=True)
class _ConsumerSite:
    site: _RefSite
    types: frozenset[FieldType]


def _invalid(ctx: ValidationContext, field: str = "field_path") -> ValidationReport:
    return ValidationReport(
        issues=[
            ValidationIssue(
                code="VARIABLE_CONSUMER_INVALID",
                path=("consumer", field),
                phase=ctx.phase,
                message="变量消费位置、阶段或绑定模式与当前字段不符",
            )
        ]
    )


def _index(segment: str, size: int) -> int | None:
    if not segment.isascii() or not segment.isdecimal() or len(segment) > len(str(size)):
        return None
    index = int(segment)
    return index if str(index) == segment and index < size else None


def _insert_probe(document: dict[str, Any], path: list[str], value: Any) -> bool:
    """Replace a value leaf, allowing an absent final dictionary key only."""
    parent: Any = document
    for segment in path[:-1]:
        if isinstance(parent, dict):
            if set(parent) == {"ref"} or segment not in parent:
                return False
            parent = parent[segment]
        elif isinstance(parent, list):
            index = _index(segment, len(parent))
            if index is None:
                return False
            parent = parent[index]
        else:
            return False
    if isinstance(parent, dict) and set(parent) != {"ref"}:
        parent[path[-1]] = value
        return True
    if isinstance(parent, list) and (index := _index(path[-1], len(parent))) is not None:
        parent[index] = value
        return True
    return False


def _declared_leaf(
    fields: list[FieldDef], path: list[str], *, allow_new_root: bool = False
) -> tuple[FieldDef | None, bool]:
    for depth, segment in enumerate(path):
        field = next((item for item in fields if item.key == segment), None)
        if field is None:
            return None, allow_new_root and depth == 0 and len(path) == 1
        if depth == len(path) - 1:
            return field, True
        if field.type in {FieldType.json, FieldType.list} or (field.type is FieldType.object and field.fields is None):
            return None, True
        if field.type is not FieldType.object:
            return None, False
        fields = field.fields or []
    return None, False


def _consumer_site(
    defn: WorkflowDefinition,
    consumer: VariableConsumer,
    ctx: ValidationContext,
    accepted_types: list[FieldType] | None,
) -> tuple[_ConsumerSite | None, ValidationReport]:
    path = consumer.field_path
    expected_phase = _RefPhase.before_node
    slot_types = _ALL_TYPES
    template_supported = True
    output_field: FieldDef | None = None
    if len(path) >= 4 and path[0] == "nodes" and (index := _index(path[1], len(defn.nodes))) is not None:
        node = defn.nodes[index]
        if node.key != consumer.node_key:
            return None, _invalid(ctx, "node_key")
        descriptor = get_node_descriptor(node.type)
        if descriptor is None:
            return None, _invalid(ctx)
        if path[2] == "inputs" and consumer.phase == "input":
            slot = descriptor.input_slots.get(path[3])
            if slot is None and not descriptor.inputs_open:
                return None, _invalid(ctx)
            if slot is not None:
                if consumer.binding_mode == "ref" and not slot.supports_ref:
                    return None, _invalid(ctx, "binding_mode")
                template_supported = slot.supports_template
                if len(path) == 4:
                    slot_types = frozenset(slot.accepted_types)
            if node.type in {"llm", "react"} and path[3] == "messages" and len(path) > 4:
                if len(path) < 6 or path[5] != "content":
                    return None, _invalid(ctx)
            if node.type == "output":
                output_field, valid = _declared_leaf(node.outputs, path[3:], allow_new_root=True)
                if not valid:
                    return None, _invalid(ctx)
        elif path[2:4] == ["config", "inputs_mapping"] and node.type == "subworkflow" and len(path) >= 5:
            if consumer.phase != "input":
                return None, _invalid(ctx, "phase")
            config = _subworkflow_config(node)
            child = _selected_child(config, ctx) if config is not None else None
            if child is None or not any(field.key == path[4] for field in child.inputs):
                return None, _invalid(ctx)
            output_field, valid = _declared_leaf(child.inputs, path[4:])
            if not valid:
                return None, _invalid(ctx)
        elif path[2] == "config" and node.type == "loop":
            if path[3] == "items" and consumer.phase == "input":
                if len(path) == 4:
                    slot_types = frozenset({FieldType.list, FieldType.json})
            elif len(path) >= 5 and path[3] in {"while", "exit_when"} and path[4] in {"left", "right"}:
                if consumer.phase not in {"loop-condition-initial", "loop-condition-late"}:
                    return None, _invalid(ctx, "phase")
                if consumer.phase == "loop-condition-initial" and node.config.get("check_before_first") is not True:
                    return None, _invalid(ctx, "phase")
                expected_phase = _RefPhase.loop_boundary
            else:
                return None, _invalid(ctx)
        else:
            return None, _invalid(ctx)
    elif (
        len(path) >= 4
        and path[0] == "edges"
        and path[2] == "condition"
        and path[3] in {"left", "right"}
        and (index := _index(path[1], len(defn.edges))) is not None
    ):
        if defn.edges[index].source != consumer.node_key or not any(
            node.key == consumer.node_key for node in defn.nodes
        ):
            return None, _invalid(ctx, "node_key")
        if consumer.phase != "edge-condition":
            return None, _invalid(ctx, "phase")
        expected_phase = _RefPhase.after_node
    else:
        return None, _invalid(ctx)
    probe = defn.model_dump(mode="python")
    marker: Any = (
        {"ref": ["input", "candidate_probe"]} if consumer.binding_mode == "ref" else "${input.candidate_probe}"
    )
    if not _insert_probe(probe, path, marker):
        return None, _invalid(ctx)
    try:
        isolated = WorkflowDefinition.model_validate(probe)
    except ValidationError:
        return None, _invalid(ctx)
    site = next(
        (item for item in _iter_ref_sites(isolated, ctx) if isinstance(item, _RefSite) and item.path == tuple(path)),
        None,
    )
    if site is None or site.owner != consumer.node_key or site.phase is not expected_phase:
        return None, _invalid(ctx)
    field = output_field or site.field
    if field is not None:
        slot_types = frozenset({field.type})
    if consumer.binding_mode == "template":
        if not template_supported or (FieldType.str not in slot_types and slot_types != {FieldType.json}):
            return None, _invalid(ctx, "binding_mode")
        effective = _ALL_TYPES if accepted_types is None or FieldType.str in accepted_types else frozenset()
    else:
        narrowed = frozenset(accepted_types) if accepted_types is not None else _ALL_TYPES
        effective = frozenset(
            actual
            for actual in FieldType
            if _ref_type_compatible(slot_types, actual) and _ref_type_compatible(narrowed, actual)
        )
    return _ConsumerSite(site, effective), ValidationReport()


def _field_location(fields: list[FieldDef], names: list[str], prefix: list[str]) -> list[str]:
    location = list(prefix)
    for depth, segment in enumerate(names):
        index = next((i for i, field in enumerate(fields) if field.key == segment), None)
        if index is None:
            return prefix
        location.append(str(index))
        field = fields[index]
        fields = field.fields or []
        if depth < len(names) - 1:
            location.append("fields")
    return location


def _candidate(defn: WorkflowDefinition, entry: CatalogEntry, reason: str | None) -> VariableCandidate:
    path = list(entry.path)
    root = path[0]
    source: Any = root
    declaration: list[str] = []
    label = ".".join(path)
    if root == "input" and defn.kind != "chat":
        declaration = _field_location(defn.inputs, path[1:], ["inputs"])
    elif root in {"config", "state"}:
        declaration = path[:2]
    elif root == "nodes":
        index = next(i for i, node in enumerate(defn.nodes) if node.key == path[1])
        node = defn.nodes[index]
        prefix = ["nodes", str(index)]
        source = "meta" if path[2] == "meta" else "node"
        declaration = prefix if source == "meta" else _field_location(node.outputs, path[3:], [*prefix, "outputs"])
        name = node.name or node.key
        if sum((other.name or other.key) == name for other in defn.nodes) > 1:
            length = min(8, len(node.key))
            while length < len(node.key) and any(
                other.key != node.key and other.key.startswith(node.key[:length]) for other in defn.nodes
            ):
                length = min(length + 4, len(node.key))
            name = f"{name} · {node.type} · {node.key[:length]}"
        label = ".".join([name, *(path[2:] if source == "meta" else path[3:])])
    return VariableCandidate(
        path=path,
        label=label,
        source=source,
        type=FieldType(entry.type),
        available=reason is None,
        reason=reason,
        declaration_path=declaration,
    )


def build_variable_candidates(
    defn: WorkflowDefinition,
    consumer: VariableConsumer,
    *,
    ctx: ValidationContext,
    accepted_types: list[FieldType] | None = None,
) -> tuple[VariableCandidates | None, ValidationReport]:
    """Project declarations using the same scope proof as save-time references; never read values."""
    prepared, report = _consumer_site(defn, consumer, ctx, accepted_types)
    if prepared is None:
        return None, report
    catalog = build_catalog(defn)
    entries = [
        *catalog.sys,
        *catalog.input,
        *catalog.config,
        *catalog.state,
        *(entry for node in catalog.nodes.values() for entry in [*node.outputs, *node.meta]),
    ]
    scope = _RefScope.build(defn)
    candidates: list[VariableCandidate] = []
    for entry in entries:
        # The slot range is applied below; all declaration/scope checks remain the
        # existing checker, including the conservative first Loop evaluation.
        site = prepared.site._replace(ref=tuple(entry.path), param=None, field=None)
        issues = _check_ref_site(defn, scope, site)
        reason = issues[0].code if issues else None
        if reason is None and FieldType(entry.type) not in prepared.types:
            reason = "REF_TYPE_INCOMPATIBLE"
        candidates.append(_candidate(defn, entry, reason))
    content = {
        "definition": _snippet_wire(defn),
        "descriptors": list_node_descriptors().model_dump(mode="json"),
        "consumer": consumer.model_dump(mode="json"),
        "types": sorted(item.value for item in prepared.types),
    }
    revision = hashlib.sha256(
        json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return VariableCandidates(revision=revision, entries=candidates), report

"""Pure bounded selection and source-scope export for portable workflow snippets."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any, cast

from pydantic import BaseModel, ValidationError

from app.workflow.dsl import FieldDef, WorkflowDefinition
from app.workflow.snippet_models import (
    JsonObject,
    SnippetDependency,
    SnippetDocument,
    SnippetFieldShape,
    SnippetLimits,
    SnippetOmittedEdge,
    _snippet_wire,
)
from app.workflow.validation import (
    SYS_BOOTSTRAP_KEYS,
    SYS_LOOP_KEYS,
    ValidationContext,
    ValidationReport,
    _RefSite,
    _SnippetRefUse,
    _debug_definition_issues,
    _debug_field,
    _snippet_expand_keys,
    _snippet_issue,
    _snippet_needed_keys,
    _snippet_parse_source,
    _snippet_ref_sites,
    _subworkflow_config,
    _selected_child,
    _validate_snippet_source,
)
from app.workflow.var_pool import RefPath


@dataclass(frozen=True)
class _SnippetExportResult:
    snippet: SnippetDocument | None
    selected_node_keys: list[str]
    expanded_node_keys: list[str]
    omitted_edges: list[SnippetOmittedEdge]
    report: ValidationReport


def _snippet_capacity(definition: Any, limits: SnippetLimits) -> ValidationReport:
    """Check container depth and single-graph size before model/graph analysis."""
    if isinstance(definition, dict):
        for name, maximum in (("nodes", limits.graph_nodes), ("edges", limits.graph_edges)):
            items = definition.get(name)
            if isinstance(items, list) and len(items) > maximum:
                return ValidationReport(issues=[_snippet_issue("SNIPPET_LIMIT_EXCEEDED", ("definition", name))])
    pending = [(definition, 1)]
    active: set[int] = set()
    # JSON values have no shared cycle; remember ancestry with explicit exits.
    while pending:
        value, depth = pending.pop()
        if depth < 0:
            active.remove(id(value))
            continue
        if not isinstance(value, BaseModel | dict | list):
            continue
        if id(value) in active:
            return ValidationReport(issues=[_snippet_issue("DSL_SHAPE_INVALID", ("definition",))])
        if depth > limits.json_depth:
            return ValidationReport(issues=[_snippet_issue("SNIPPET_LIMIT_EXCEEDED", ("definition",))])
        active.add(id(value))
        pending.append((value, -1))
        children = (
            (getattr(value, name) for name in type(value).model_fields)
            if isinstance(value, BaseModel)
            else (value.values() if isinstance(value, dict) else value)
        )
        pending.extend((item, depth + 1) for item in children)
    return ValidationReport()


def _snippet_selection(
    definition: JsonObject, *, node_keys: tuple[str, ...], limits: SnippetLimits
) -> tuple[tuple[str, ...], ValidationReport]:
    """Bounded structural closure used before a host loads any child facts."""
    report = _snippet_capacity(definition, limits)
    if not report.ok:
        return (), report
    parsed, report = _snippet_parse_source(definition)
    if parsed is None:
        return (), report
    _selected, expanded, report = _snippet_expand_keys(parsed, node_keys, max_nodes=limits.nodes)
    return (expanded if report.ok else ()), report


def _snippet_closure_capacity(
    definition: WorkflowDefinition, selected: frozenset[str], ctx: ValidationContext, limits: SnippetLimits
) -> ValidationReport:
    """Bound necessary pinned facts before formal recursive nesting validation."""
    sites = [
        site for site in _snippet_ref_sites(definition, selected, ctx, preliminary=True) if isinstance(site, _RefSite)
    ]
    needed = _snippet_needed_keys(definition, sites, selected)
    pending: list[tuple[WorkflowDefinition, frozenset[str], tuple[str, ...], bool]] = [
        (definition, needed, (definition.workflow_id,), True)
    ]
    seen: set[tuple[str, int]] = set()
    nodes, edges = len(definition.nodes), len(definition.edges)
    while pending:
        parent, keys, ancestry, root = pending.pop()
        for node in parent.nodes:
            if node.key not in keys or node.type != "subworkflow":
                continue
            config = _subworkflow_config(node, source_only=root and node.key not in selected)
            if config is None:
                continue  # Formal preparation owns config diagnostics.
            if root and config.version is None:
                meta = ctx.known_workflows.get(config.workflow_id)
                config.version = max(meta.versions, default=None) if meta else None
            child = _selected_child(config, ctx)
            if child is None:
                continue  # Formal preparation/nesting owns unavailable facts.
            identity = (child.workflow_id, child.version)
            if identity not in seen:
                seen.add(identity)
                nodes += len(child.nodes)
                edges += len(child.edges)
                if nodes > limits.graph_nodes or edges > limits.graph_edges:
                    return ValidationReport(issues=[_snippet_issue("SNIPPET_LIMIT_EXCEEDED", ("definition", "nodes"))])
                report = _snippet_capacity(child, limits)
                if not report.ok:
                    return report
                if _debug_definition_issues(child):
                    return ValidationReport(issues=[_snippet_issue("DSL_SHAPE_INVALID", ("definition", "nodes"))])
            # Stop invalid paths before descending; formal nesting reports why.
            if child.workflow_id in ancestry or len(ancestry) >= ctx.max_nesting_depth:
                continue
            if not root or node.key in selected:
                pending.append(
                    (child, frozenset(item.key for item in child.nodes), (*ancestry, child.workflow_id), False)
                )
    return ValidationReport()


def _snippet_field_shape(field: FieldDef) -> SnippetFieldShape:
    return SnippetFieldShape(
        key=field.key,
        type=field.type,
        required=field.required,
        description=field.description,
        fields=[_snippet_field_shape(child) for child in field.fields] if field.fields is not None else None,
    )


def _snippet_dependencies(
    definition: WorkflowDefinition, uses: tuple[_SnippetRefUse, ...], internal: frozenset[str]
) -> list[SnippetDependency]:
    grouped: dict[RefPath, list[list[str]]] = {}
    for use in uses:
        path = use.path
        if path[0] == "nodes" and path[1] in internal:
            continue
        if path[0] == "sys" and path[1] in SYS_BOOTSTRAP_KEYS | SYS_LOOP_KEYS:
            continue  # Already formally proved at its actual use site.
        locations = grouped.setdefault(path, [])
        location = list(use.location)
        if location not in locations:
            locations.append(location)
    dependencies = []
    for path, locations in grouped.items():
        unknown = path[0] in {"config", "secrets"} or (
            path[0] == "nodes" and path[2] == "meta" and path[3:] != ("finished_at",)
        )
        field = None if unknown else _debug_field(definition, path)
        dependencies.append(
            SnippetDependency(
                path=list(path),
                type=field.type if field else None,
                fields=[_snippet_field_shape(child) for child in field.fields]
                if field is not None and field.fields is not None
                else None,
                uses=locations,
            )
        )
    return dependencies


def _export_snippet(
    definition: JsonObject, *, node_keys: tuple[str, ...], ctx: ValidationContext, limits: SnippetLimits
) -> _SnippetExportResult:
    expanded, report = _snippet_selection(definition, node_keys=node_keys, limits=limits)
    if not report.ok:
        return _SnippetExportResult(None, [], [], [], report)
    parsed, _report = _snippet_parse_source(definition)
    if parsed is None:
        return _SnippetExportResult(None, [], [], [], _report)
    report = _snippet_closure_capacity(parsed, frozenset(expanded), ctx, limits)
    if not report.ok:
        return _SnippetExportResult(None, [], list(expanded), [], report)
    source = _validate_snippet_source(definition, selected_keys=node_keys, ctx=ctx)
    if source.definition is None:
        return _SnippetExportResult(None, list(source.selected_keys), list(source.expanded_keys), [], source.report)
    internal = frozenset(source.expanded_keys)
    raw = deepcopy(definition)
    nodes: list[Any] = []
    for index, node in enumerate(source.definition.nodes):
        if node.key not in internal:
            continue
        original = cast(dict[str, Any], cast(list[Any], raw["nodes"])[index])
        if node.type == "subworkflow":
            original["config"]["version"] = node.config["version"]
            original["outputs"] = [_snippet_wire(field) for field in node.outputs]
        nodes.append(original)
    edges = []
    omitted = []
    for index, edge in enumerate(source.definition.edges):
        if edge.source in internal and edge.target in internal:
            edges.append(cast(list[Any], raw.get("edges", []))[index])
        elif edge.source in internal or edge.target in internal:
            omitted.append(
                SnippetOmittedEdge(
                    source=edge.source, target=edge.target, label=edge.label, has_condition=edge.condition is not None
                )
            )
    source_layout = cast(dict[str, Any], raw.get("ui_layout", {}))
    layout = source_layout.get("nodes", {})
    if not isinstance(layout, dict):
        report = ValidationReport(issues=[_snippet_issue("DSL_SHAPE_INVALID", ("definition", "ui_layout", "nodes"))])
        return _SnippetExportResult(None, list(source.selected_keys), list(source.expanded_keys), omitted, report)
    payload = {
        "format": "workflow-snippet",
        "snippet_version": 1,
        "schema_version": "2",
        "source": {"workflow_id": source.definition.workflow_id, "kind": source.definition.kind},
        "nodes": nodes,
        "edges": edges,
        "layout": {key: value for key, value in layout.items() if key in internal},
        "dependencies": _snippet_dependencies(source.definition, source.ref_uses, internal),
    }
    try:
        snippet = SnippetDocument.model_validate(payload)
    except ValidationError:
        report = ValidationReport(issues=[_snippet_issue("DSL_SHAPE_INVALID", ("definition", "ui_layout"))])
        return _SnippetExportResult(None, list(source.selected_keys), list(source.expanded_keys), omitted, report)
    return _SnippetExportResult(
        snippet, list(source.selected_keys), list(source.expanded_keys), omitted, source.report
    )

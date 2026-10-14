"""Pure bounded export and binding preparation for portable workflow snippets."""

from __future__ import annotations

import hashlib
import json
import uuid
from copy import deepcopy
from dataclasses import dataclass
from typing import Any, cast

from pydantic import BaseModel, ValidationError

from app.workflow.dsl import NODE_KEY_RE, FieldDef, WorkflowDefinition
from app.workflow.snippet_models import (
    JsonObject,
    SnippetBinding,
    SnippetDependency,
    SnippetDocument,
    SnippetFieldShape,
    SnippetLimits,
    SnippetOmittedEdge,
    SnippetPatch,
    SnippetVariable,
    _snippet_wire,
)
from app.workflow.validation import (
    SYS_BOOTSTRAP_KEYS,
    SYS_LOOP_KEYS,
    ValidationContext,
    ValidationIssue,
    ValidationReport,
    _RefPhase,
    _RefSite,
    _SnippetRefUse,
    _debug_definition_issues,
    _debug_field,
    _debug_json_safe,
    _node_ref_sites,
    _normalize_scoped_outputs,
    _prepare_subworkflows,
    _ref_shape_issue,
    _selected_child,
    _sites_in,
    _snippet_expand_keys,
    _snippet_import_ref_sites,
    _snippet_issue,
    _snippet_needed_keys,
    _snippet_parse_source,
    _snippet_ref_sites,
    _snippet_target_components,
    _subworkflow_config,
    _validate_snippet_import,
    _validate_snippet_source,
)
from app.workflow.value_resolver import _rewrite_snippet_value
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
    definition: WorkflowDefinition,
    selected: frozenset[str],
    ctx: ValidationContext,
    limits: SnippetLimits,
    *,
    allow_pin: bool = True,
    needed_keys: frozenset[str] | None = None,
) -> ValidationReport:
    """Bound necessary pinned facts before formal recursive nesting validation."""
    sites = [
        site for site in _snippet_ref_sites(definition, selected, ctx, preliminary=True) if isinstance(site, _RefSite)
    ]
    needed = needed_keys if needed_keys is not None else _snippet_needed_keys(definition, sites, selected)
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
            if root and config.version is None and allow_pin:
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
        if node.type in {"subworkflow", "llm", "output"}:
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


@dataclass(frozen=True)
class _SnippetPrepareResult:
    """Isolated patch readiness with blockers independent of real-draft completeness."""

    ready_to_apply: bool
    prepared: SnippetPatch | None
    key_mapping: dict[str, str]
    requirements: list[SnippetDependency]
    variables: list[SnippetVariable]
    remaining_dependencies: list[list[str]]
    report: ValidationReport
    draft_report: ValidationReport
    target_hash: str
    snippet_hash: str


def _snippet_import_issue(code: str, path: tuple[str, ...]) -> ValidationIssue:
    """Sanitized import diagnostics never include submitted values."""
    return ValidationIssue(
        code=code,
        path=path,
        message={
            "SNIPPET_FORMAT_UNSUPPORTED": "片段格式或版本不支持",
            "SNIPPET_BINDING_INVALID": "绑定必须唯一对应实际完整外部引用，不能重绑生成字段",
            "SNIPPET_BINDING_MISSING": "实际外部路径尚未显式绑定",
            "GRAPH_TOPOLOGY_INVALID": "片段边端点必须属于实际片段节点",
            "FIELDS_DEPTH_INVALID": "片段声明超过正式字段深度上限",
            "NODE_KEY_INVALID": "片段原节点 key 超过正式格式或长度限制",
            "NODE_KEY_DUP": "片段节点 key 必须唯一",
            "REF_INVALID": "片段引用不符合正式路径形态",
        }[code],
    )


def _snippet_raw_hash(value: JsonObject) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    ).hexdigest()


def _snippet_actual_requirements(
    document: SnippetDocument, ctx: ValidationContext
) -> tuple[list[SnippetDependency], dict[RefPath, RefPath], ValidationReport]:
    """Rebuild uses from actual formal sites; source hints cannot authorize reads."""
    nodes = frozenset(node.key for node in document.nodes)
    sites: list[_RefSite | ValidationIssue] = []
    for index, node in enumerate(document.nodes):
        sites.extend(_node_ref_sites(node, index, ctx, mapping_without_child=True))
    for index, edge in enumerate(document.edges):
        if edge.condition is not None:
            for side in ("left", "right"):
                sites.extend(
                    _sites_in(
                        getattr(edge.condition, side),
                        ("edges", str(index), "condition", side),
                        edge.source,
                        None,
                        phase=_RefPhase.after_node,
                    )
                )
    report = ValidationReport()
    locations: dict[RefPath, list[list[str]]] = {}
    paths: dict[RefPath, RefPath] = {}
    for site in sites:
        if isinstance(site, ValidationIssue):
            report.issues.append(site)
            continue
        path = site.ref
        paths[path] = path
        invalid = _ref_shape_issue(site)
        if invalid is not None:
            report.issues.append(invalid)
            continue
        if (
            path[0] == "nodes"
            and path[1] in nodes
            or path[0] == "sys"
            and path[1] in SYS_BOOTSTRAP_KEYS | SYS_LOOP_KEYS
        ):
            continue
        uses = locations.setdefault(path, [])
        location = list(site.path)
        if location not in uses:
            uses.append(location)
    metadata = {tuple(dependency.path): dependency for dependency in document.dependencies}
    if len(metadata) != len(document.dependencies) or metadata.keys() != locations.keys():
        report.issues.append(_snippet_import_issue("SNIPPET_BINDING_INVALID", ("snippet", "dependencies")))
    requirements = [
        SnippetDependency(
            path=list(path),
            type=metadata[path].type if path in metadata else None,
            fields=deepcopy(metadata[path].fields) if path in metadata else None,
            uses=uses,
        )
        for path, uses in locations.items()
    ]
    return requirements, paths, report


def _snippet_key_mapping(document: SnippetDocument, target_keys: frozenset[str]) -> dict[str, str]:
    reserved = set(target_keys) | {node.key for node in document.nodes}
    mapping: dict[str, str] = {}
    for node in document.nodes:
        key = node.key
        if key not in target_keys:
            mapping[key] = key
            continue
        renamed = _paste_conflict_key(key, reserved)
        mapping[key] = renamed
        reserved.add(renamed)
    return mapping


def _paste_conflict_key(key: str, reserved: set[str]) -> str:
    """Slug keys keep the readable ``_copy`` suffix; uuid keys get a fresh uuid4."""
    number = 1
    while True:
        suffix = "_copy" if number == 1 else f"_copy_{number}"
        candidate = key[: 128 - len(suffix)] + suffix
        if not NODE_KEY_RE.fullmatch(candidate):
            fresh = str(uuid.uuid4())
            while fresh in reserved:
                fresh = str(uuid.uuid4())
            return fresh
        if candidate not in reserved:
            return candidate
        number += 1


def _snippet_rewrite_patch(
    document: SnippetDocument, key_mapping: dict[str, str], paths: dict[RefPath, RefPath]
) -> SnippetPatch:
    """Only official runtime value locations consume the original full-path table."""
    payload = cast(dict[str, Any], _snippet_wire(document))
    for node in payload["nodes"]:
        node["key"] = key_mapping[node["key"]]
        node["inputs"] = _rewrite_snippet_value(node["inputs"], paths)
        config = node["config"]
        if node["type"] == "subworkflow" and "inputs_mapping" in config:
            config["inputs_mapping"] = _rewrite_snippet_value(config["inputs_mapping"], paths)
        if node["type"] == "loop":
            if isinstance(config.get("body"), list):
                config["body"] = [key_mapping.get(key, key) if isinstance(key, str) else key for key in config["body"]]
            for name in ("items", "while", "exit_when"):
                if name not in config:
                    continue
                if name == "items":
                    config[name] = _rewrite_snippet_value(config[name], paths)
                elif isinstance(config[name], dict):
                    _snippet_rewrite_condition(config[name], paths)
    for edge in payload["edges"]:
        edge["source"], edge["target"] = key_mapping[edge["source"]], key_mapping[edge["target"]]
        if edge.get("condition") is not None:
            _snippet_rewrite_condition(edge["condition"], paths)
    return SnippetPatch(
        nodes=payload["nodes"],
        edges=payload["edges"],
        layout={key_mapping[key]: record for key, record in payload["layout"].items()},
    )


def _snippet_rewrite_condition(condition: dict[str, Any], paths: dict[RefPath, RefPath]) -> None:
    # Only the formal ConditionTree operands are runtime value positions.
    for side in ("left", "right"):
        if side in condition:
            condition[side] = _rewrite_snippet_value(condition[side], paths)


def _prepare_snippet(
    definition: JsonObject,
    *,
    snippet: JsonObject,
    bindings: tuple[SnippetBinding, ...],
    ctx: ValidationContext,
    limits: SnippetLimits,
) -> _SnippetPrepareResult:
    report, draft = ValidationReport(), ValidationReport()
    mapping: dict[str, str] = {}
    requirements: list[SnippetDependency] = []
    variables: list[SnippetVariable] = []
    remaining: list[list[str]] = []
    target_hash, snippet_hash = "", ""

    def result(patch: SnippetPatch | None = None) -> _SnippetPrepareResult:
        ready = patch is not None and report.ok and not remaining
        return _SnippetPrepareResult(
            ready,
            patch if ready else None,
            mapping,
            requirements,
            variables,
            remaining,
            report,
            draft,
            target_hash,
            snippet_hash,
        )

    for raw in (definition, snippet):
        bounded = _snippet_capacity(raw, limits)
        report.issues.extend(bounded.issues)
    if not report.ok:
        return result()
    if not _debug_json_safe(definition) or not _debug_json_safe(snippet):
        report.issues.append(_snippet_issue("DSL_SHAPE_INVALID", ("snippet",)))
        return result()
    target_hash, snippet_hash = _snippet_raw_hash(definition), _snippet_raw_hash(snippet)
    components, component_report = _snippet_target_components(definition)
    report.issues.extend(component_report.issues)
    if components is None:
        return result()
    try:
        document = SnippetDocument.model_validate(snippet)
    except ValidationError as exc:
        code = "DSL_SHAPE_INVALID"
        if (
            snippet.get("format") != "workflow-snippet"
            or snippet.get("schema_version") != "2"
            or type(snippet.get("snippet_version")) is not int
            or snippet.get("snippet_version") != 1
        ):
            code = "SNIPPET_FORMAT_UNSUPPORTED"
        else:
            for error in exc.errors(include_input=False):
                message = error["msg"]
                for known in ("GRAPH_TOPOLOGY_INVALID", "NODE_KEY_INVALID", "NODE_KEY_DUP", "FIELDS_DEPTH_INVALID"):
                    if known in message:
                        code = known
                        break
        report.issues.append(
            _snippet_import_issue(code, ("snippet",))
            if code != "DSL_SHAPE_INVALID"
            else _snippet_issue(code, ("snippet",))
        )
        return result()
    if (
        len(document.nodes) > limits.nodes
        or len(components["nodes"]) + len(document.nodes) > limits.graph_nodes
        or len(components["edges"]) + len(document.edges) > limits.graph_edges
    ):
        report.issues.append(_snippet_issue("SNIPPET_LIMIT_EXCEEDED", ("snippet", "nodes")))
        return result()
    requirements, paths, actual_report = _snippet_actual_requirements(document, ctx)
    report.issues.extend(actual_report.issues)
    mapping = _snippet_key_mapping(document, frozenset(node.key for node in components["nodes"]))
    expected = {tuple(requirement.path) for requirement in requirements}
    selected: dict[RefPath, RefPath] = {}
    for index, binding in enumerate(bindings):
        source = tuple(binding.source)
        if source not in expected or source in selected:
            report.issues.append(_snippet_import_issue("SNIPPET_BINDING_INVALID", ("bindings", str(index), "source")))
            continue
        if binding.target[0] == "nodes" and (
            len(binding.target) < 2 or binding.target[1] not in {node.key for node in components["nodes"]}
        ):
            report.issues.append(_snippet_import_issue("SNIPPET_BINDING_INVALID", ("bindings", str(index), "target")))
            continue
        selected[source] = tuple(binding.target)
    remaining = [requirement.path[:] for requirement in requirements if tuple(requirement.path) not in selected]
    for path in paths:
        if path[0] == "nodes" and path[1] in mapping:
            paths[path] = (path[0], mapping[path[1]], *path[2:])
        elif path in selected:
            paths[path] = selected[path]
    if not report.ok:
        return result()
    patch = _snippet_rewrite_patch(document, mapping, paths)
    candidate = WorkflowDefinition.model_validate(
        {**components, "nodes": [*components["nodes"], *patch.nodes], "edges": [*components["edges"], *patch.edges]}
    )
    bounded = _snippet_capacity(candidate, limits)
    report.issues.extend(bounded.issues)
    needed = frozenset(mapping.values())
    if report.ok:
        selected_keys = frozenset(mapping.values())
        sites = [
            site
            for site in _snippet_import_ref_sites(
                candidate,
                selected_keys,
                tuple(requirements),
                bindings,
                ctx,
                node_offset=len(components["nodes"]),
                edge_offset=len(components["edges"]),
                preliminary=True,
            )
            if isinstance(site, _RefSite)
        ]
        needed = _snippet_needed_keys(candidate, sites, selected_keys)
        report.issues.extend(
            _snippet_closure_capacity(
                candidate, selected_keys, ctx, limits, allow_pin=False, needed_keys=needed
            ).issues
        )
    if not report.ok:
        return result()
    imported = _validate_snippet_import(
        definition, patch=patch, requirements=tuple(requirements), bindings=bindings, ctx=ctx
    )
    report.issues.extend(imported.report.issues)
    draft, variables = imported.draft_report, imported.variables
    for path in remaining:
        report.issues.append(_snippet_import_issue("SNIPPET_BINDING_MISSING", ("bindings", *path)))
    if not report.ok:
        return result()
    # Synchronize only selected immutable outputs, never upgrade pins or add globals.
    selected_keys = frozenset(mapping.values())
    proved, _issues = _prepare_subworkflows(
        candidate, ctx, node_keys=needed, source_only=needed - selected_keys, allow_pin=False
    )
    proved, output_issues = _normalize_scoped_outputs(proved, selected_keys, needed)
    report.issues.extend(output_issues)
    if not report.ok:
        return result()
    patch = SnippetPatch(nodes=proved.nodes[len(components["nodes"]) :], edges=patch.edges, layout=patch.layout)
    return result(patch)

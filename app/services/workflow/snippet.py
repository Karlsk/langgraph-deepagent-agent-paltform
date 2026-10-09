"""Read-only committed facts composed with the pure portable snippet transforms."""

from __future__ import annotations

from collections.abc import Iterator, Callable
from contextlib import contextmanager, ExitStack

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import func, text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, select

from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowVersionAsset
from app.schemas.workflow_snippet import (
    SnippetExportRequest,
    SnippetExportResponse,
    SnippetPrepareRequest,
    SnippetPrepareResponse,
)
from app.services.workflow.node_admission import _snippet_static_node_issues
from app.workflow.dsl import Node, WorkflowDefinition
from app.workflow.snippet import (
    _export_snippet,
    _prepare_snippet,
    _snippet_capacity,
    _snippet_selection,
    _snippet_actual_requirements,
    _snippet_key_mapping,
    _snippet_rewrite_patch,
)
from app.workflow.snippet_models import SnippetDocument, SnippetLimits, SnippetNotice
from app.workflow.store import _load_version_definition
from app.workflow.validation import (
    Severity,
    ValidationContext,
    ValidationReport,
    WorkflowMeta,
    _RefSite,
    _snippet_parse_source,
    _snippet_ref_sites,
    _snippet_needed_keys,
    _snippet_target_components,
    _snippet_import_ref_sites,
    _subworkflow_config,
)


@contextmanager
def _snippet_fact_reader(caller: Session) -> Iterator[Session]:
    """Own a fresh Connection and snapshot; never consume the caller transaction.

    SQLite tests only establish the independent-connection/identity-map seam.
    PostgreSQL snapshot isolation is exercised separately in Task 6.
    """
    bind = caller.get_bind()
    engine = bind.engine if isinstance(bind, Connection) else bind
    with engine.connect() as connection:
        if connection.dialect.name == "postgresql":
            connection = connection.execution_options(isolation_level="REPEATABLE READ")
        with connection.begin():
            if connection.dialect.name == "postgresql":
                connection.execute(text("SET TRANSACTION READ ONLY"))
            with Session(connection, autoflush=False, join_transaction_mode="rollback_only") as reader:
                try:
                    yield reader
                finally:
                    # Only our transaction: close cannot commit a successful read.
                    reader.rollback()


def _reject(report: ValidationReport) -> None:
    if report.ok:
        return
    status = 413 if any(issue.code == "SNIPPET_LIMIT_EXCEEDED" for issue in report.issues) else 422
    raise HTTPException(status, report.to_http_422())


def _notices(report: ValidationReport, severity: Severity | None = None) -> list[SnippetNotice]:
    return [
        SnippetNotice(code=issue.code, field="/".join(issue.path or ()), message=f"snippet validation: {issue.code}")
        for issue in report.issues
        if severity is None or issue.severity == severity
    ]


def _context(
    get_reader: Callable[[], Session],
    definition: WorkflowDefinition,
    keys: frozenset[str],
    selected: frozenset[str],
    *,
    allow_pin: bool,
    limits: SnippetLimits,
    max_nesting_depth: int,
) -> tuple[ValidationContext, list[WorkflowDefinition]]:
    """Bound before extending the closure; retain actual pins and pure diagnostics."""
    ctx = ValidationContext(max_nesting_depth=max_nesting_depth)
    loaded: set[tuple[str, int]] = set()
    expanded: set[tuple[str, int]] = set()
    latest_loaded: set[str] = set()
    full_children: list[WorkflowDefinition] = []
    pending: list[tuple[Node, bool, bool, tuple[str, ...]]] = [
        (node, node.key in selected, True, (definition.workflow_id,))
        for node in definition.nodes
        if node.key in keys and node.type == "subworkflow"
    ]
    nodes, edges = len(definition.nodes), len(definition.edges)
    while pending:
        node, actual, direct, ancestry = pending.pop()
        config = _subworkflow_config(node, source_only=direct and not actual)
        if config is None:
            continue
        child_id = config.workflow_id
        # A missing prepare pin is a blocker, never a request to discover latest.
        if config.version is None and not (direct and allow_pin):
            continue
        reader = get_reader()
        if child_id not in ctx.known_workflows:
            row = reader.exec(
                select(
                    WorkflowDefinitionAsset.workflow_id, WorkflowDefinitionAsset.kind, WorkflowDefinitionAsset.status
                ).where(WorkflowDefinitionAsset.workflow_id == child_id)
            ).one_or_none()
            if row is None:
                continue
            ctx.known_workflows[child_id] = WorkflowMeta(workflow_id=child_id, kind=row[1], status=row[2])
        version = config.version
        if version is None:
            if child_id not in latest_loaded:
                latest = reader.exec(
                    select(func.max(WorkflowVersionAsset.version)).where(WorkflowVersionAsset.workflow_id == child_id)
                ).one()
                ctx.known_workflows[child_id].versions = [latest] if latest else []
                latest_loaded.add(child_id)
            version = max(ctx.known_workflows[child_id].versions, default=None)
        if version is None:
            continue
        identity = child_id, version
        if identity not in loaded:
            loaded.add(identity)
            try:
                child = _load_version_definition(reader, child_id, version)
            except ValueError:
                continue  # Pure formal nesting gives the precise unavailable-pin issue.
            nodes += len(child.nodes)
            edges += len(child.edges)
            if nodes > limits.graph_nodes or edges > limits.graph_edges:
                raise HTTPException(413, [{"code": "SNIPPET_LIMIT_EXCEEDED", "field": "definition/nodes"}])
            _reject(_snippet_capacity(child, limits))
            ctx.workflow_versions.setdefault(child_id, {})[version] = child
        child = ctx.workflow_versions.get(child_id, {}).get(version)
        if child is None or not actual or identity in expanded:
            continue
        if child_id in ancestry or len(ancestry) >= max_nesting_depth:
            continue
        expanded.add(identity)
        full_children.append(child)
        pending.extend(
            (item, True, False, (*ancestry, child_id)) for item in child.nodes if item.type == "subworkflow"
        )
    return ctx, full_children


def _static_facts(
    get_reader: Callable[[], Session],
    definition: WorkflowDefinition,
    keys: frozenset[str],
    children: list[WorkflowDefinition],
    *,
    prefix: str,
) -> None:
    report = ValidationReport()
    for parent, needed, origin in [
        (definition, keys, prefix),
        *((child, frozenset(node.key for node in child.nodes), "definition") for child in children),
    ]:
        for index, node in enumerate(parent.nodes):
            if node.key in needed:
                report.issues.extend(
                    _snippet_static_node_issues(
                        node,
                        (origin, "nodes", str(index)),
                        allow_private_networks=parent.features.allow_private_networks,
                        reader=get_reader,
                    )
                )
    _reject(report)


def export_workflow_snippet(
    session: Session,
    request: SnippetExportRequest,
    *,
    limits: SnippetLimits,
    max_nesting_depth: int,
) -> SnippetExportResponse:
    """Export only submitted draft data with the necessary committed facts."""
    selected, report = _snippet_selection(request.definition, node_keys=tuple(request.node_keys), limits=limits)
    _reject(report)
    definition, report = _snippet_parse_source(request.definition)
    _reject(report)
    if definition is None:
        raise RuntimeError("snippet source proof unavailable")
    keys = frozenset(selected)
    sites = [
        site
        for site in _snippet_ref_sites(definition, keys, ValidationContext(), preliminary=True)
        if isinstance(site, _RefSite)
    ]
    needed = _snippet_needed_keys(definition, sites, keys)
    try:
        with ExitStack() as owned:
            reader: Session | None = None

            def get_reader() -> Session:
                nonlocal reader
                if reader is None:
                    reader = owned.enter_context(_snippet_fact_reader(session))
                return reader

            ctx, children = _context(
                get_reader,
                definition,
                needed,
                keys,
                allow_pin=True,
                limits=limits,
                max_nesting_depth=max_nesting_depth,
            )
            result = _export_snippet(request.definition, node_keys=tuple(request.node_keys), ctx=ctx, limits=limits)
            _reject(result.report)
            _static_facts(get_reader, definition, needed, children, prefix="definition")
            if result.snippet is None:
                raise RuntimeError("snippet export proof unavailable")
            return SnippetExportResponse(
                snippet=result.snippet,
                selected_node_keys=result.selected_node_keys,
                expanded_node_keys=result.expanded_node_keys,
                omitted_edges=result.omitted_edges,
                warnings=_notices(result.report, Severity.warning),
                limits=limits,
            )
    except SQLAlchemyError:
        raise HTTPException(503, "snippet facts unavailable") from None


def prepare_workflow_snippet(
    session: Session,
    request: SnippetPrepareRequest,
    *,
    limits: SnippetLimits,
    max_nesting_depth: int,
) -> SnippetPrepareResponse:
    """Read only actual copied nodes and explicit binding target proof facts."""
    for raw in (request.definition, request.snippet):
        _reject(_snippet_capacity(raw, limits))
    components, report = _snippet_target_components(request.definition)
    _reject(report)
    if components is None:
        raise RuntimeError("snippet target proof unavailable")
    try:
        document = SnippetDocument.model_validate(request.snippet)
    except ValidationError:
        # Pure adapter owns exact format/shape diagnostics; no facts need reading.
        result = _prepare_snippet(
            request.definition,
            snippet=request.snippet,
            bindings=tuple(request.bindings),
            ctx=ValidationContext(max_nesting_depth=max_nesting_depth),
            limits=limits,
        )
        _reject(result.report)
        raise AssertionError("invalid document admitted")
    if (
        len(document.nodes) > limits.nodes
        or len(components["nodes"]) + len(document.nodes) > limits.graph_nodes
        or len(components["edges"]) + len(document.edges) > limits.graph_edges
    ):
        raise HTTPException(413, [{"code": "SNIPPET_LIMIT_EXCEEDED", "field": "snippet/nodes"}])
    requirements, paths, report = _snippet_actual_requirements(document, ValidationContext())
    _reject(report)
    # Admission only: invalid supplied sources must not authorize fact reads.
    # Delegate all diagnostic semantics to the original pure preparation adapter.
    sources = [tuple(binding.source) for binding in request.bindings]
    expected = {tuple(requirement.path) for requirement in requirements}
    target_keys = {node.key for node in components["nodes"]}
    if (
        len(set(sources)) != len(sources)
        or any(source not in expected for source in sources)
        or any(
            binding.target[0] == "nodes" and (len(binding.target) < 2 or binding.target[1] not in target_keys)
            for binding in request.bindings
        )
    ):
        invalid = _prepare_snippet(
            request.definition,
            snippet=request.snippet,
            bindings=tuple(request.bindings),
            ctx=ValidationContext(max_nesting_depth=max_nesting_depth),
            limits=limits,
        )
        _reject(invalid.report)
    mapping = _snippet_key_mapping(document, frozenset(node.key for node in components["nodes"]))
    redirects = {tuple(binding.source): tuple(binding.target) for binding in request.bindings}
    for path in paths:
        if path[0] == "nodes" and path[1] in mapping:
            paths[path] = (path[0], mapping[path[1]], *path[2:])
        elif path in redirects:
            paths[path] = redirects[path]
    patch = _snippet_rewrite_patch(document, mapping, paths)
    candidate = WorkflowDefinition.model_validate(
        {**components, "nodes": [*components["nodes"], *patch.nodes], "edges": [*components["edges"], *patch.edges]}
    )
    keys = frozenset(mapping.values())
    sites = [
        site
        for site in _snippet_import_ref_sites(
            candidate,
            keys,
            tuple(requirements),
            tuple(request.bindings),
            ValidationContext(),
            node_offset=len(components["nodes"]),
            edge_offset=len(components["edges"]),
            preliminary=True,
        )
        if isinstance(site, _RefSite)
    ]
    needed = _snippet_needed_keys(candidate, sites, keys)
    try:
        with ExitStack() as owned:
            reader: Session | None = None

            def get_reader() -> Session:
                nonlocal reader
                if reader is None:
                    reader = owned.enter_context(_snippet_fact_reader(session))
                return reader

            ctx, children = _context(
                get_reader,
                candidate,
                needed,
                keys,
                allow_pin=False,
                limits=limits,
                max_nesting_depth=max_nesting_depth,
            )
            result = _prepare_snippet(
                request.definition, snippet=request.snippet, bindings=tuple(request.bindings), ctx=ctx, limits=limits
            )
            _reject(
                ValidationReport(
                    issues=[issue for issue in result.report.issues if issue.code != "SNIPPET_BINDING_MISSING"]
                )
            )
            _static_facts(get_reader, candidate, needed, children, prefix="definition")
            return SnippetPrepareResponse(
                ready_to_apply=result.ready_to_apply,
                prepared=result.prepared,
                key_mapping=result.key_mapping,
                requirements=result.requirements,
                variables=result.variables,
                remaining_dependencies=result.remaining_dependencies,
                blocking_issues=_notices(result.report, Severity.error),
                draft_issues=_notices(result.draft_report),
                warnings=_notices(result.report, Severity.warning),
                target_hash=result.target_hash,
                snippet_hash=result.snippet_hash,
                limits=limits,
            )
    except SQLAlchemyError:
        raise HTTPException(503, "snippet facts unavailable") from None

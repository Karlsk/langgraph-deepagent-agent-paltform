"""Pure, immutable topology facts shared by save validation and compilation.

Edges retain their DSL indexes (and declaration order). No executable nodes,
configuration providers, registries or database adapters are constructed here.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

from app.workflow.conditions import evaluate_condition_static
from app.workflow.dsl import WorkflowDefinition
from app.workflow.models import InvalidRefError


@dataclass(frozen=True)
class TopologyIssue:
    """A structured DSL locator, independent of validation report models."""

    code: str
    message: str
    path: tuple[str, ...]
    node_key: str | None = None


@dataclass(frozen=True)
class TopologyEdge:
    """An immutable locator into the analyzed (possibly effective) definition.

    Compiler fallback alternatives can have indexes beyond the stored DSL;
    their predicates remain the existing runtime router's explicit default.
    """

    index: int
    source: str
    target: str
    conditional: bool


@dataclass(frozen=True)
class BodyTopology:
    """Explicit body DAG and its unique entry and common terminal."""

    members: frozenset[str]
    entry: str
    terminal: str
    edges: tuple[TopologyEdge, ...]
    order: tuple[str, ...]
    longest_path: int


@dataclass(frozen=True)
class BranchRegion:
    """One activated arm and the edges replaced by its completion token."""

    entry: str
    members: frozenset[str]
    completion_edges: tuple[TopologyEdge, ...]


@dataclass(frozen=True)
class JoinRegion:
    """A proven AND split/join region, with arms in declaration order."""

    source: str
    join: str
    branches: tuple[BranchRegion, ...]


@dataclass(frozen=True)
class TopologyAnalysis:
    """Read-only facts; a result with issues is never executable."""

    issues: tuple[TopologyIssue, ...]
    outer_nodes: frozenset[str]
    terminals: frozenset[str]
    body_owner: Mapping[str, str]
    bodies: Mapping[str, BodyTopology]
    joins: tuple[JoinRegion, ...]
    cycle_entries: Mapping[frozenset[str], str]
    guaranteed_before: Mapping[str, frozenset[str]]
    edges: tuple[TopologyEdge, ...]
    outer_edges: tuple[TopologyEdge, ...]
    round_edges: tuple[TopologyEdge, ...]
    descendants: Mapping[str, frozenset[str]]
    cycle_exits: Mapping[frozenset[str], frozenset[str]]
    round_descendants: Mapping[str, frozenset[str]]


def _adjacency(nodes: frozenset[str], edges: Sequence[TopologyEdge]) -> dict[str, set[str]]:
    result: dict[str, set[str]] = {key: set() for key in nodes}
    for edge in edges:
        if edge.source in nodes and edge.target in nodes:
            result[edge.source].add(edge.target)
    return result


def _reach(graph: Mapping[str, set[str]], start: str, stop: str | None = None) -> frozenset[str]:
    seen: set[str] = set()
    pending = list(graph.get(start, ()))
    while pending:
        key = pending.pop()
        if key == stop or key in seen:
            continue
        seen.add(key)
        pending.extend(graph.get(key, ()))
    return frozenset(seen)


def _topological_order(nodes: frozenset[str], edges: Sequence[TopologyEdge]) -> tuple[str, ...]:
    graph = _adjacency(nodes, edges)
    degrees = dict.fromkeys(nodes, 0)
    for targets in graph.values():
        for target in targets:
            degrees[target] += 1
    ready = sorted(key for key, degree in degrees.items() if degree == 0)
    order: list[str] = []
    while ready:
        key = ready.pop(0)
        order.append(key)
        for target in sorted(graph[key]):
            degrees[target] -= 1
            if degrees[target] == 0:
                ready.append(target)
                ready.sort()
    return tuple(order)


def _issue(code: str, key: str, path: tuple[str, ...], detail: str) -> TopologyIssue:
    return TopologyIssue(code, f"节点 {key!r}（{'/'.join(path)}）：{detail}", path, key)


def _body_facts(
    defn: WorkflowDefinition,
    edges: tuple[TopologyEdge, ...],
    issues: list[TopologyIssue],
    relevant: frozenset[str] | None = None,
) -> tuple[dict[str, str], dict[str, BodyTopology]]:
    nodes = {node.key: node for node in defn.nodes}
    owners: dict[str, str] = {}
    members_by_loop: dict[str, frozenset[str]] = {}
    paths: dict[str, tuple[str, ...]] = {}
    for index, node in enumerate(defn.nodes):
        if node.type != "loop" or (relevant is not None and node.key not in relevant):
            continue
        path = ("nodes", str(index), "config", "body")
        paths[node.key] = path
        raw = node.config.get("body")
        if (
            not isinstance(raw, list)
            or not raw
            or any(not isinstance(key, str) for key in raw)
            or len(set(raw)) != len(raw)
        ):
            issues.append(_issue("LOOP_BODY_INVALID", node.key, path, "body 必须是非空、不重复的节点成员列表"))
            continue
        members_by_loop[node.key] = frozenset(raw)
        for member in sorted(raw):
            if member not in nodes:
                issues.append(_issue("LOOP_MEMBER_MISSING", node.key, path, f"body 成员 {member!r} 不是已声明的节点"))
                continue
            if nodes[member].type == "loop":
                issues.append(
                    _issue("LOOP_NESTING_FORBIDDEN", node.key, path, f"禁止同图 loop 嵌套 {member!r}（全部串并组合）")
                )
            if member in owners and owners[member] != node.key:
                issues.append(
                    _issue(
                        "LOOP_NESTED_CROSS",
                        node.key,
                        path,
                        f"成员 {member!r} 已属于 loop {owners[member]!r}，不得跨 loop 共用",
                    )
                )
            else:
                owners[member] = node.key
    for edge in edges:
        source_owner, target_owner = owners.get(edge.source), owners.get(edge.target)
        path = ("edges", str(edge.index))
        if source_owner is not None and edge.target == source_owner:
            issues.append(
                _issue("LOOP_EDGE_BACK_TO_LOOP", edge.source, path, "不得回流到 loop 自身，迭代回边由编译器合成")
            )
        elif source_owner != target_owner and (source_owner is not None or target_owner is not None):
            issues.append(
                _issue("LOOP_BODY_INVALID", edge.source, path, "body 不得跨边界连到外部/END；只能通过 loop 入口进入")
            )
    if defn.entry_point in owners:
        issues.append(
            _issue("LOOP_BODY_INVALID", defn.entry_point, ("entry_point",), "工作流入口不能绕过 loop 进入 body")
        )
    bodies: dict[str, BodyTopology] = {}
    for key, members in members_by_loop.items():
        internal = tuple(edge for edge in edges if edge.source in members and edge.target in members)
        outgoing = [edge for edge in edges if edge.source == key]
        if len(outgoing) > 1 or any(edge.conditional for edge in outgoing):
            bad = outgoing[-1]
            issues.append(_issue("LOOP_BODY_FANOUT", key, ("edges", str(bad.index)), "loop 出口必须是单条无条件边"))
        plain: dict[str, list[TopologyEdge]] = {}
        for edge in internal:
            if not edge.conditional:
                plain.setdefault(edge.source, []).append(edge)
        fanout = [group for group in plain.values() if len(group) > 1]
        for group in fanout:
            bad = group[1]
            issues.append(
                _issue(
                    "LOOP_BODY_FANOUT", bad.source, ("edges", str(bad.index)), "body 内禁止并行 fan-out，允许条件 DAG"
                )
            )
        order = _topological_order(members, internal)
        sources = members - {edge.target for edge in internal}
        sinks = members - {edge.source for edge in internal}
        if len(order) != len(members) or len(sources) != 1 or len(sinks) != 1:
            if not fanout:
                issues.append(
                    _issue(
                        "LOOP_BODY_INVALID",
                        key,
                        paths[key],
                        "body 显式边必须构成唯一入口、共同末节点的连通 DAG，不得缺边或内部回环",
                    )
                )
            continue
        lengths: dict[str, int] = {}
        for member in order:
            lengths[member] = 1 + max((lengths[edge.source] for edge in internal if edge.target == member), default=0)
        terminal = next(iter(sinks))
        bodies[key] = BodyTopology(members, next(iter(sources)), terminal, internal, order, lengths[terminal])
    return owners, bodies


def _cycles(nodes: frozenset[str], edges: tuple[TopologyEdge, ...]) -> tuple[frozenset[str], ...]:
    graph = _adjacency(nodes, edges)
    descendants = {key: _reach(graph, key) for key in nodes}
    found: list[frozenset[str]] = []
    remaining = set(nodes)
    while remaining:
        key = min(remaining)
        members = frozenset(other for other in remaining if other in descendants[key] and key in descendants[other])
        if members:
            found.append(members)
        remaining -= members | {key}
    return tuple(found)


def _round_facts(
    defn: WorkflowDefinition,
    nodes: frozenset[str],
    edges: tuple[TopologyEdge, ...],
    issues: list[TopologyIssue],
) -> tuple[dict[frozenset[str], str], dict[frozenset[str], frozenset[str]], tuple[TopologyEdge, ...]]:
    positions = {node.key: index for index, node in enumerate(defn.nodes)}
    loops = {node.key for node in defn.nodes if node.type == "loop"}
    entries: dict[frozenset[str], str] = {}
    exits: dict[frozenset[str], frozenset[str]] = {}
    backedges: set[int] = set()
    for members in _cycles(nodes, edges):
        key = min(members)
        if members & loops:
            key = min(members & loops)
            issues.append(
                _issue(
                    "LOOP_EDGE_BACK_TO_LOOP", key, ("nodes", str(positions[key])), "外部回路不得重新进入已完成的 loop"
                )
            )
            continue
        candidates = {edge.target for edge in edges if edge.target in members and edge.source not in members}
        if defn.entry_point in members:
            candidates.add(defn.entry_point)
        if len(candidates) != 1:
            issues.append(
                _issue(
                    "CYCLE_ENTRY_AMBIGUOUS",
                    key,
                    ("nodes", str(positions[key])),
                    "普通环必须由 entry_point 或外部连接确定唯一入口",
                )
            )
            continue
        entry = next(iter(candidates))
        path = ("nodes", str(positions[entry]))
        returning = tuple(edge for edge in edges if edge.source in members and edge.target == entry)
        internal = tuple(
            edge for edge in edges if edge.source in members and edge.target in members and edge.target != entry
        )
        if len(_topological_order(members, internal)) != len(members):
            issues.append(
                _issue(
                    "GRAPH_TOPOLOGY_INVALID", entry, path, "移除入口回边后仍有环，无法确定每节点最多执行一次的单轮边界"
                )
            )
            continue
        # Compare return *edge activations*, not source execution. An early
        # conditional return and a later return are exclusive even when both
        # source nodes can execute along the continuing path.
        return_keys = {edge.index: f"__return_{edge.index}" for edge in returning}
        expanded = internal + tuple(
            TopologyEdge(edge.index, edge.source, return_keys[edge.index], edge.conditional) for edge in returning
        )
        round_nodes = members | frozenset(return_keys.values())
        leaving = [edge for edge in edges if edge.source in members and edge.target not in members]
        # Exit alternatives participate in postdominance too: an arm that can
        # leave the round before a join has not necessarily completed there.
        analysis_edges = expanded + tuple(
            TopologyEdge(edge.index, edge.source, "END", edge.conditional) for edge in leaving
        )
        regions = _join_regions(defn, round_nodes, analysis_edges, [])
        joins = {region.source: region.join for region in regions}
        graph = _adjacency(round_nodes, expanded)
        sources = sorted(return_keys.values())
        coactive = False
        for index, left in enumerate(sources):
            for right in sources[index + 1 :]:
                for split in members:
                    branches = [edge.target for edge in expanded if edge.source == split and not edge.conditional]
                    join = joins.get(split)
                    # An arm stops being independently active at its proven
                    # completion barrier. Choices after it execute once, not
                    # once for each ancestral arm.
                    branch_reach = {
                        branch: frozenset() if branch == join else _reach(graph, branch, join) | {branch}
                        for branch in branches
                    }
                    if any(
                        left in branch_reach[a] and right in branch_reach[b]
                        for a in branches
                        for b in branches
                        if a != b
                    ):
                        coactive = True
        if coactive:
            issues.append(
                _issue(
                    "GRAPH_TOPOLOGY_INVALID",
                    entry,
                    path,
                    "并行分支可能独立回到入口；所有活跃分支必须先经过共同完成边界再重入",
                )
            )
            continue
        exits[members] = frozenset(edge.source for edge in leaving if edge.conditional)
        if not exits[members]:
            issues.append(_issue("CYCLE_NO_CONDITIONAL_EXIT", entry, path, "普通环必须具有条件退出边（V-21）"))
        for edge in leaving:
            if not edge.conditional:
                issues.append(
                    _issue(
                        "CYCLE_UNCONDITIONAL_EXIT",
                        edge.source,
                        ("edges", str(edge.index)),
                        "普通环禁止无条件离环（V-21）",
                    )
                )
        entries[members] = entry
        backedges.update(edge.index for edge in returning)
    return entries, exits, tuple(edge for edge in edges if edge.index not in backedges)


def _join_regions(
    defn: WorkflowDefinition,
    nodes: frozenset[str],
    edges: tuple[TopologyEdge, ...],
    issues: list[TopologyIssue],
    *,
    scoped: bool = False,
) -> tuple[JoinRegion, ...]:
    """Find nearest common postdominators and prove disjoint, single-entry arms."""
    order = _topological_order(nodes, edges)
    if len(order) != len(nodes):
        return ()
    # Scoped analysis retains real leaving edges. Their actual targets are
    # proof boundaries, not synthetic END edges or executable replacement nodes.
    boundaries = frozenset(edge.target for edge in edges if edge.target not in nodes) if scoped else frozenset()
    graph = _adjacency(nodes | boundaries | {"END"}, edges)
    for key in nodes:
        if not graph[key]:
            graph[key].add("END")
    post: dict[str, frozenset[str]] = {key: frozenset({key}) for key in boundaries | {"END"}}
    for key in reversed(order):
        post[key] = frozenset({key}) | frozenset.intersection(*(post[target] for target in graph[key]))
    positions = {node.key: index for index, node in enumerate(defn.nodes)}
    joins: list[JoinRegion] = []
    for source in sorted(nodes):
        outgoing = tuple(edge for edge in edges if edge.source == source)
        if len(outgoing) < 2 or any(edge.conditional for edge in outgoing):
            continue
        common = frozenset.intersection(*(post[edge.target] for edge in outgoing))
        join = max(common, key=lambda key: len(post[key])) if common else None
        branches: list[BranchRegion] = []
        bad = False
        for edge in outgoing:
            members = (
                frozenset() if edge.target == join else (_reach(graph, edge.target, join) | {edge.target}) - {"END"}
            )
            if scoped:
                members &= nodes
            completion = tuple(item for item in edges if item.target == join and item.source in members)
            if not members:
                completion = (edge,)
            if any(members & branch.members for branch in branches):
                bad = True
            if any(item.target in members and item.source not in members and item.source != source for item in edges):
                bad = True
            branches.append(BranchRegion(edge.target, members, completion))
        if bad:
            issues.append(
                _issue(
                    "GRAPH_JOIN_AMBIGUOUS",
                    source,
                    ("nodes", str(positions[source])),
                    "并行分支存在交叉或外部入口，无法唯一推导 completion 与 join 边界",
                )
            )
        elif join is not None and join != "END" and (not scoped or join in nodes):
            joins.append(JoinRegion(source, join, tuple(branches)))
    return tuple(joins)


def _guarantees(
    nodes: frozenset[str],
    edges: tuple[TopologyEdge, ...],
    joins: tuple[JoinRegion, ...],
    entry: str | None = None,
) -> dict[str, frozenset[str]]:
    """Intersection for alternatives; union only for independently proven barriers.

    At a shared join, innermost AND regions replace their incoming edges with
    one completed token first. Outer arms can then intersect alternative tokens
    without accidentally intersecting the completed parallel children.
    """
    before: dict[str, frozenset[str]] = {}
    for key in _topological_order(nodes, edges):
        incoming = [edge for edge in edges if edge.target == key and edge.source in nodes]
        terms = {frozenset({edge.index}): before[edge.source] | {edge.source} for edge in incoming}
        regions = sorted(
            (region for region in joins if region.join == key),
            key=lambda region: sum(len(branch.members) for branch in region.branches),
        )
        for region in regions:
            all_ids: set[int] = set()
            completed: set[str] = set()
            for branch in region.branches:
                ids = frozenset(edge.index for edge in branch.completion_edges)
                values = [value for group, value in terms.items() if group <= ids]
                if values:
                    completed.update(frozenset.intersection(*values))
                all_ids.update(ids)
            combined = frozenset(all_ids)
            terms = {group: value for group, value in terms.items() if not group <= combined}
            terms[combined] = frozenset(completed)
        before[key] = frozenset.intersection(*terms.values()) if terms and key != entry else frozenset()
    return before


def analyze_topology(defn: WorkflowDefinition) -> TopologyAnalysis:
    """Analyze a draft without instantiating nodes or mutating its DSL."""
    return _analyze_topology(defn)


def _analyze_topology(
    defn: WorkflowDefinition, relevant: frozenset[str] | None = None, *, component_sources: bool = False
) -> TopologyAnalysis:
    """Shared original facts, optionally scoped to a closed reverse dependency cone."""
    declared = frozenset(node.key for node in defn.nodes)
    nodes = frozenset(node.key for node in defn.nodes if relevant is None or node.key in relevant)
    edges = tuple(
        TopologyEdge(index, edge.source, edge.target, edge.condition is not None)
        for index, edge in enumerate(defn.edges)
        if relevant is None or edge.source in relevant or edge.target in relevant
    )
    issues: list[TopologyIssue] = []
    if defn.entry_point not in {node.key for node in defn.nodes}:
        issues.append(_issue("ENTRY_MISSING", defn.entry_point, ("entry_point",), "入口节点不存在"))
    kinds: dict[str, bool] = {}
    for edge in edges:
        for segment, value in (("source", edge.source), ("target", edge.target)):
            if value not in declared and not (segment == "target" and value == "END"):
                issues.append(
                    _issue(
                        "GRAPH_TOPOLOGY_INVALID",
                        edge.source,
                        ("edges", str(edge.index), segment),
                        f"边 {segment} {value!r} 不是已声明节点或合法 END",
                    )
                )
        if edge.source in kinds and kinds[edge.source] != edge.conditional:
            issues.append(
                _issue(
                    "GRAPH_TOPOLOGY_INVALID",
                    edge.source,
                    ("edges", str(edge.index)),
                    "同一 source 不得混用普通边和条件边",
                )
            )
        kinds[edge.source] = edge.conditional
    owners, bodies = _body_facts(defn, edges, issues, relevant)
    outer = nodes - owners.keys()
    outer_edges = tuple(
        edge
        for edge in edges
        if edge.source in outer
        and (
            edge.target in outer
            or edge.target == "END"
            or (relevant is not None and edge.target in declared and edge.target not in nodes)
        )
    )
    terminals = frozenset(
        (outer - {edge.source for edge in outer_edges}) | {edge.source for edge in outer_edges if edge.target == "END"}
    )
    graph = _adjacency(nodes, edges)
    for key, body in bodies.items():
        graph[key].add(body.entry)
    descendants = {key: _reach(graph, key) for key in nodes}
    entries, cycle_exits, round_edges = _round_facts(defn, frozenset(outer), outer_edges, issues)
    # Declarations outside the entry's reachable graph are editable draft
    # structure, not activated producers. In particular an unreachable split
    # cannot manufacture an AND barrier when execution starts inside one arm.
    if component_sources:
        # Snippet-only conditional proof starts at actual natural sources of
        # each retained round component. The ordinary root entry stays intact.
        component_graph = _adjacency(frozenset(outer), round_edges)
        sources = outer - {edge.target for edge in round_edges if edge.target in outer}
        active = frozenset(key for source in sources for key in _reach(component_graph, source) | {source})
    else:
        active = (descendants.get(defn.entry_point, frozenset()) | {defn.entry_point}) & outer
    active_edges = tuple(
        edge for edge in round_edges if edge.source in active and (edge.target in active or edge.target == "END")
    )
    structural_joins = _join_regions(defn, frozenset(outer), round_edges, issues, scoped=relevant is not None)
    joins = tuple(region for region in structural_joins if region.source in active)
    guaranteed = dict.fromkeys(nodes, frozenset[str]())
    guaranteed.update(
        _guarantees(frozenset(active), active_edges, joins, None if component_sources else defn.entry_point)
    )
    round_graph = _adjacency(nodes, round_edges + tuple(edge for body in bodies.values() for edge in body.edges))
    round_descendants = {key: _reach(round_graph, key) for key in nodes}
    for key, body in bodies.items():
        external = guaranteed.get(key, frozenset())
        for member, local in _guarantees(body.members, body.edges, ()).items():
            guaranteed[member] = external | local
    return TopologyAnalysis(
        tuple(issues),
        frozenset(outer),
        terminals,
        MappingProxyType(owners),
        MappingProxyType(bodies),
        joins,
        MappingProxyType(entries),
        MappingProxyType(guaranteed),
        edges,
        outer_edges,
        round_edges,
        MappingProxyType(descendants),
        MappingProxyType(cycle_exits),
        MappingProxyType(round_descendants),
    )


def guaranteed_completion_groups(
    defn: WorkflowDefinition,
    facts: TopologyAnalysis,
    groups: Mapping[str, frozenset[str]],
) -> frozenset[str]:
    """Prove producer groups over finite successful executions of the outer graph.

    First-match routing discards statically false edges and everything following
    a statically true edge. Unknown predicates remain possible alternatives.
    Successful completion is a least fixed point: conditional choices need one
    completing successor, whereas activated fan-out needs all of them.

    Guarantees are a greatest fixed point *over successful completions*: every
    finite successful exit constrains a cycle, but a nonterminating recursion
    does not invent an additional successful path lacking its exit's provider.
    Alternatives intersect obligations and activated arms union them. Starting
    from all groups cannot manufacture guarantees for a closed cycle because
    only nodes proven capable of finite completion participate. Shared joins
    may be revisited in this pure proof; execution still uses the proven runtime
    barriers. Loop bodies receive no credit because zero rounds are possible.
    """
    active = (facts.descendants.get(defn.entry_point, frozenset()) | {defn.entry_point}) & facts.outer_nodes
    if facts.issues or not active & facts.terminals:
        return frozenset()
    outgoing: dict[str, tuple[str, ...]] = {}
    alternatives: set[str] = set()
    for key in active:
        declared = tuple(edge for edge in facts.outer_edges if edge.source == key)
        possible_targets: list[str] = []
        for edge in declared:
            if not edge.conditional:
                possible_targets.append(edge.target)
                continue
            alternatives.add(key)
            condition = defn.edges[edge.index].condition
            if condition is None:  # mismatched DSL/facts must never prove publication
                return frozenset()
            try:
                matches = evaluate_condition_static(condition)
            except InvalidRefError:
                # Dynamic operands (or a condition whose validity is checked
                # elsewhere) cannot justify pruning a possible successful arm.
                possible_targets.append(edge.target)
                continue
            if matches:
                possible_targets.append(edge.target)
                break
        # All-false routers fail at runtime; only an actual sink implies END.
        outgoing[key] = tuple(possible_targets) if declared else ("END",)

    can_finish = {"END"}
    changed = True
    while changed:
        changed = False
        for key in sorted(active - can_finish):
            targets = outgoing[key]
            if targets and (
                any(target in can_finish for target in targets)
                if key in alternatives
                else all(target in can_finish for target in targets)
            ):
                can_finish.add(key)
                changed = True
    if defn.entry_point not in can_finish:
        return frozenset()

    own = {key: frozenset(name for name, providers in groups.items() if key in providers) for key in active}
    completed = dict.fromkeys(active, frozenset(groups))
    completed["END"] = frozenset()
    changed = True
    while changed:
        changed = False
        for key in sorted(active & can_finish):
            successor_guarantees = [completed[target] for target in outgoing[key] if target in can_finish]
            after = (
                frozenset.intersection(*successor_guarantees)
                if key in alternatives
                else frozenset.union(*successor_guarantees)
            )
            proven = own[key] | after
            if proven != completed[key]:
                completed[key] = proven
                changed = True
    return completed[defn.entry_point]

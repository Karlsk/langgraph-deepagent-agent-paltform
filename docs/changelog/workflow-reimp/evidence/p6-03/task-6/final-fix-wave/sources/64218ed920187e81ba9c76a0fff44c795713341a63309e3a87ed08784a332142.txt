"""Conservative workflow Answer streaming policy."""

from contextvars import ContextVar
from dataclasses import dataclass

from app.workflow.dsl import WorkflowDefinition


@dataclass
class _AnswerStreamPolicy:
    """One root run's eligible source and unconfirmed display identity."""

    run_id: str
    node_key: str
    visible_execution_id: str | None = None
    visible_attempt: int | None = None


_ANSWER_STREAM_POLICY: ContextVar[_AnswerStreamPolicy | None] = ContextVar(
    "workflow_answer_stream_policy", default=None
)


def answer_stream_source(definition: WorkflowDefinition) -> str | None:
    """Return an eligible outer terminal LLM node key, when proven."""
    if definition.kind != "chat" or any(field.key == "answer" for field in definition.outputs):
        return None
    marked = [node for node in definition.nodes if node.is_answer]
    if len(marked) != 1 or marked[0].type != "llm":
        return None
    target = marked[0].key
    # Prove an unconditional single path from entry to the marked outlet.
    # Any synthetic control-flow node or unaccounted edge invalidates the proof.
    if any(node.type in {"branch", "loop", "subworkflow", "parallel", "react"} for node in definition.nodes):
        return None
    if any(edge.condition is not None for edge in definition.edges):
        return None
    successors: dict[str, list[str]] = {node.key: [] for node in definition.nodes}
    indegree = dict.fromkeys(successors, 0)
    for edge in definition.edges:
        if edge.source not in successors or edge.target not in successors:
            if edge.target == "END" and edge.source == target:
                continue
            return None
        successors[edge.source].append(edge.target)
        indegree[edge.target] += 1
    if len(definition.nodes) > 1 and not definition.edges:
        return None
    if any(len(next_keys) > 1 for next_keys in successors.values()):
        return None
    if any(count > 1 for count in indegree.values()):
        return None
    visited: set[str] = set()
    cursor = definition.entry_point
    while cursor in successors and cursor not in visited:
        visited.add(cursor)
        following = successors[cursor]
        if not following:
            break
        cursor = following[0]
    if visited != set(successors) or cursor != target or successors[target]:
        return None
    return target

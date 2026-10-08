"""Offline native recipes for Fix-01; deliberately independent of project compiler."""

import operator
import threading
from collections import Counter
from collections.abc import Callable
from copy import deepcopy
from importlib.metadata import version
from typing import Annotated, Any, TypedDict

import pytest
import structlog
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import MemorySaver
from langgraph.errors import GraphRecursionError, InvalidUpdateError
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send, interrupt
from pydantic import ConfigDict, create_model

pytestmark = pytest.mark.unit


class TraceState(TypedDict, total=False):
    trace: Annotated[list[str], operator.add]
    sys: dict[str, Any]
    outputs: Annotated[list[dict[str, Any]], operator.add]


def _trace_node(key: str) -> Any:
    def run(state: TraceState) -> dict[str, Any]:
        return {"trace": [key]}

    return run


def _unequal(*, fixed: bool = True) -> Any:
    graph = StateGraph(TraceState)
    for key in ("short", "long_a", "long_b", "join"):
        graph.add_node(key, _trace_node(key))
    graph.add_edge(START, "short")
    graph.add_edge(START, "long_a")
    graph.add_edge("long_a", "long_b")
    if fixed:
        graph.add_edge(["short", "long_b"], "join")
    else:
        graph.add_edge("short", "join")
        graph.add_edge("long_b", "join")
    graph.add_edge("join", END)
    return graph.compile()


def test_unequal_join_waits_once() -> None:
    """A direct incoming edge is insufficient as a structured join."""
    trace = _unequal().invoke({"trace": []})["trace"]
    assert trace.count("join") == 1
    assert trace.index("long_b") < trace.index("join")


def test_shared_sys_counterexample() -> None:
    """Two cursor writes must not target the same LastValue sys channel."""
    graph = StateGraph(TraceState)
    graph.add_node("left", lambda state: {"sys": {"iteration_index": 0}})
    graph.add_node("right", lambda state: {"sys": {"iteration_index": 1}})
    graph.add_edge(START, "left")
    graph.add_edge(START, "right")
    graph.add_edge("left", END)
    graph.add_edge("right", END)
    with pytest.raises(InvalidUpdateError, match="sys"):
        graph.compile().invoke({})


def test_send_list_reader_counterexample() -> None:
    """Publishing body outputs as add lists breaks normal downstream dict reads."""
    graph = StateGraph(TraceState)
    graph.add_node("dispatch", lambda state: {})
    graph.add_node("body", lambda state: {"outputs": [{"value": state["index"]}]})
    graph.add_node("reader", lambda state: {"trace": [str(state["outputs"]["value"])]})
    graph.add_edge(START, "dispatch")
    graph.add_conditional_edges("dispatch", lambda state: [Send("body", {"index": i}) for i in range(2)])
    graph.add_edge("body", "reader")
    graph.add_edge("reader", END)
    with pytest.raises(TypeError, match="list indices"):
        graph.compile().invoke({})


def test_direct_join_counterexample() -> None:
    """Keep the measured failure as an executable negative control."""
    assert _unequal(fixed=False).invoke({})["trace"] == ["long_a", "short", "join", "long_b", "join"]


def _schema(*names: str) -> Any:
    """Use frozen Pydantic channels, as the production state factory will."""
    return create_model(
        "ExperimentState",
        __config__=ConfigDict(extra="forbid"),
        trace=(Annotated[list[tuple[str, int]], operator.add], []),
        **{name: (Any, None) for name in names},
    )


def _node(key: str, action: Callable[..., dict[str, Any]] | None = None) -> Any:
    def run(state: Any, config: RunnableConfig) -> dict[str, Any]:
        data = state.model_dump() if hasattr(state, "model_dump") else state
        updates = action(data) if action else {}
        return {**updates, "trace": [(key, config["metadata"]["langgraph_step"])]}

    return run


def _measure(graph: Any, initial: dict[str, Any], expected_steps: int, budget: int) -> dict[str, Any]:
    """Observe with a large diagnostic limit, then rerun at the finite bound."""
    observed = graph.invoke(initial, {"recursion_limit": 10000})
    assert max(step for _, step in observed["trace"]) == expected_steps
    assert expected_steps < budget
    bounded = graph.invoke(initial, {"recursion_limit": budget})
    assert bounded == observed
    assert graph.invoke(initial, {"recursion_limit": expected_steps + 1}) == observed
    with pytest.raises(GraphRecursionError):
        graph.invoke(initial, {"recursion_limit": expected_steps})
    return observed


@pytest.mark.parametrize("length", [1, 25, 26, 100])
def test_chain_budget_strict_fencepost(length: int) -> None:
    """Ordinary chains alone invalidate a fixed base of 25."""
    graph = StateGraph(_schema())
    previous = START
    for index in range(length):
        key = f"node_{index}"
        graph.add_node(key, _node(key))
        graph.add_edge(previous, key)
        previous = key
    graph.add_edge(previous, END)
    _measure(graph.compile(), {}, length, length + 1)


def _structured(*, rounds: int = 1, right: bool | None = False, overlap: bool = False) -> Any:
    """Two nested fan-outs, unequal conditional arm, stable completion per arm."""
    graph = StateGraph(_schema("activation"))
    barrier = threading.Barrier(2)

    def enter(state: dict[str, Any]) -> dict[str, Any]:
        return {"activation": (state["activation"] or 0) + 1}

    def first(state: dict[str, Any]) -> dict[str, Any]:
        if overlap:
            barrier.wait(timeout=5)
        return {}

    graph.add_node("split", _node("split", enter))
    for key in ("short", "inner_split"):
        graph.add_node(key, _node(key, first))
    for key in (
        "a",
        "choose",
        "left",
        "right1",
        "right2",
        "finish",
        "a_done",
        "condition_done",
        "inner_join",
        "inner_done",
        "short_done",
        "join",
    ):
        graph.add_node(key, _node(key))
    graph.add_edge(START, "split")
    graph.add_edge("split", "short")
    graph.add_edge("split", "inner_split")
    graph.add_edge("short", "short_done")
    graph.add_edge("inner_split", "a")
    graph.add_edge("inner_split", "choose")
    graph.add_edge("a", "a_done")
    graph.add_conditional_edges(
        "choose", lambda state: "right1" if (right if right is not None else state.activation % 2 == 0) else "left"
    )
    graph.add_edge("left", "finish")
    graph.add_edge("right1", "right2")
    graph.add_edge("right2", "finish")
    graph.add_edge("finish", "condition_done")
    graph.add_edge(["a_done", "condition_done"], "inner_join")
    graph.add_edge("inner_join", "inner_done")
    graph.add_edge(["short_done", "inner_done"], "join")
    graph.add_conditional_edges("join", lambda state: "split" if state.activation < rounds else END)
    return graph.compile()


@pytest.mark.parametrize("right,steps", [(False, 9), (True, 10)])
@pytest.mark.parametrize("rounds", [1, 3])
def test_nested_conditional_barriers_reactivate_once(right: bool, steps: int, rounds: int) -> None:
    """A conditional branch contributes one token; never await unselected nodes."""
    result = _measure(_structured(rounds=rounds, right=right), {}, steps * rounds, 15 * rounds + 1)
    keys = [key for key, _ in result["trace"]]
    assert keys.count("join") == keys.count("inner_join") == rounds
    assert ("left" not in keys) if right else ("right1" not in keys)
    start = -1
    for _activation in range(rounds):
        start = keys.index("split", start + 1)
        end = keys.index("join", start)
        assert keys.index("condition_done", start) < end
        assert keys.index("short_done", start) < end


def test_structured_fanout_really_overlaps() -> None:
    """Both first branch nodes must enter before either can leave."""
    assert _structured(overlap=True).invoke({})["activation"] == 1


def _add_serial(graph: Any, key: str, rounds: int, *, barrier: threading.Barrier | None = None) -> tuple[str, str]:
    """Flat parent cursor/body cycle; all mutable data lives in per-loop channels."""
    context, body, collected = f"{key}_context", f"{key}_body", f"{key}_collected"

    def cursor(state: dict[str, Any]) -> dict[str, Any]:
        previous = state[context]
        index = 0 if previous is None else previous["index"] + 1
        entries = deepcopy(state[collected] or [])
        if previous is not None:
            entries.append({"iteration_index": previous["index"], "outputs": deepcopy(state[body])})
        return {context: {"index": index, "item": f"{key}-{index}"}, body: {}, collected: entries}

    def body_node(name: str) -> Any:
        def run(state: dict[str, Any]) -> dict[str, Any]:
            index = state[context]["index"]
            if name == "choose":
                assert state[body] == {}
                if barrier is not None and index == 0:
                    barrier.wait(timeout=5)
            assert ("right" if index % 2 == 0 else "left") not in state[body]
            outputs = {**state[body], name: {"value": state[context]["item"], "index": index}}
            return {body: outputs}

        return _node(f"{key}.{name}", run)

    # Deliberately shuffled declarations; explicit edges are the only order.
    for name in ("finish", "right", "choose", "left"):
        graph.add_node(f"{key}.{name}", body_node(name))
    graph.add_node(f"{key}.cursor", _node(f"{key}.cursor", cursor))
    graph.add_node(f"{key}.done", _node(f"{key}.done"))
    graph.add_conditional_edges(
        f"{key}.cursor", lambda state: f"{key}.choose" if getattr(state, context)["index"] < rounds else f"{key}.done"
    )
    graph.add_conditional_edges(
        f"{key}.choose", lambda state: f"{key}.left" if getattr(state, context)["index"] % 2 == 0 else f"{key}.right"
    )
    graph.add_edge(f"{key}.left", f"{key}.finish")
    graph.add_edge(f"{key}.right", f"{key}.finish")
    graph.add_edge(f"{key}.finish", f"{key}.cursor")
    return f"{key}.cursor", f"{key}.done"


def _serial_graph(a: int, b: int | None = None, *, sequential: bool = False, overlap: bool = False) -> Any:
    graph = StateGraph(_schema("a_context", "a_body", "a_collected", "b_context", "b_body", "b_collected", "sys"))
    barrier = threading.Barrier(2) if overlap else None
    first, done = _add_serial(graph, "a", a, barrier=barrier)
    graph.add_edge(START, first)
    graph.add_node("successor", _node("successor"))
    if b is None:
        graph.add_edge(done, "successor")
    else:
        second, second_done = _add_serial(graph, "b", b, barrier=barrier)
        graph.add_edge(done if sequential else START, second)
        graph.add_edge(second_done if sequential else [done, second_done], "successor")
    graph.add_edge("successor", END)
    return graph.compile()


def _assert_collected(entries: list[dict[str, Any]], key: str, count: int) -> None:
    assert [entry["iteration_index"] for entry in entries] == list(range(count))
    for index, entry in enumerate(entries):
        assert set(entry["outputs"]) == {"choose", "left" if index % 2 == 0 else "right", "finish"}
        assert all(value == {"value": f"{key}-{index}", "index": index} for value in entry["outputs"].values())


@pytest.mark.parametrize("rounds,steps", [(0, 3), (1, 7), (2, 11), (5, 23)])
def test_serial_conditional_loop_local_state_and_budget(rounds: int, steps: int) -> None:
    """Cursor resets branch dictionaries before each explicit conditional path."""
    result = _measure(_serial_graph(rounds), {"sys": {"run": "outer"}}, steps, 4 + rounds * 4)
    _assert_collected(result["a_collected"], "a", rounds)
    assert result["sys"] == {"run": "outer"}
    assert result["a_body"] == {}


@pytest.mark.parametrize("sequential,steps", [(False, 15), (True, 25)])
def test_two_independent_loops_budget(sequential: bool, steps: int) -> None:
    """Independent cursor channels support concurrent and sequential loops."""
    result = _measure(_serial_graph(2, 3, sequential=sequential), {}, steps, 26)
    _assert_collected(result["a_collected"], "a", 2)
    _assert_collected(result["b_collected"], "b", 3)
    assert [key for key, _ in result["trace"]].count("successor") == 1


def test_two_loop_branches_overlap() -> None:
    """Per-loop scope isolation must not be obtained by serializing branches."""
    result = _serial_graph(2, 3, overlap=True).invoke({})
    _assert_collected(result["a_collected"], "a", 2)
    _assert_collected(result["b_collected"], "b", 3)


class InstanceState(TypedDict, total=False):
    index: int
    item: dict[str, Any]
    outputs: dict[str, dict[str, Any]]
    trace: Annotated[list[tuple[str, int]], operator.add]


class SendState(TypedDict, total=False):
    items: list[dict[str, Any]]
    selected: list[dict[str, Any]]
    entries: Annotated[list[dict[str, Any]], operator.add]
    collected: list[dict[str, Any]]
    trace: Annotated[list[tuple[str, int]], operator.add]


def _conditional_body(
    *,
    events: list[tuple[str, int]],
    pause: bool = False,
    finish_hook: Callable[[int], None] | None = None,
    invalid: bool = False,
) -> Any:
    graph = StateGraph(InstanceState)

    def body_node(name: str) -> Any:
        def run(state: InstanceState) -> dict[str, Any]:
            index = state["index"]
            events.append((name, index))
            assert isinstance(state["outputs"], dict)
            item = deepcopy(state["item"])
            if name == "choose":
                assert state["outputs"] == {}
                item["nested"].append(index)
            if name in ("left", "right"):
                assert state["outputs"]["choose"]["index"] == index
            if name == "right" and pause and index == 1:
                assert interrupt({"index": index}) == "continue"
            if name == "finish" and finish_hook is not None:
                finish_hook(index)
            out: Any = [] if invalid and name == "choose" else {"index": index, "value": item}
            # Fake business runnable keeps the production output-contract boundary.
            if not isinstance(out, dict):
                raise ValueError("body output contract requires dictionary")
            return {"item": item, "outputs": {**deepcopy(state["outputs"]), name: out}}

        return _node(name, run)

    for name in ("finish", "right", "choose", "left"):
        graph.add_node(name, body_node(name))
    graph.add_edge(START, "choose")
    graph.add_conditional_edges("choose", lambda state: "left" if state["index"] % 2 == 0 else "right")
    graph.add_edge("left", "finish")
    graph.add_edge("right", "finish")
    graph.add_edge("finish", END)
    return graph.compile()


def _send_graph(
    *,
    maximum: int = 3,
    raises: bool = False,
    cap: int = 3,
    pause: bool = False,
    events: list[tuple[str, int]] | None = None,
    start_hook: Callable[[int], None] | None = None,
    finish_hook: Callable[[int], None] | None = None,
    unrelated: Callable[[], None] | None = None,
    invalid: bool = False,
    child_limit: int = 4,
) -> Any:
    events = events if events is not None else []
    body = _conditional_body(events=events, pause=pause, finish_hook=finish_hook, invalid=invalid)
    semaphore = threading.Semaphore(cap)
    graph = StateGraph(SendState)

    def dispatch(state: SendState) -> dict[str, Any]:
        items = state["items"]
        if len(items) > maximum:
            if raises:
                raise ValueError("pre-dispatch iteration limit")
            structlog.get_logger().warning("loop_max_iterations_hit", max_iterations=maximum)
        return {"selected": deepcopy(items[:maximum]), "collected": []}

    def route(state: SendState) -> Any:
        if not state["selected"]:
            return "finalize"
        return [
            Send("instance", {"index": index, "item": deepcopy(item), "outputs": {}})
            for index, item in enumerate(state["selected"])
        ]

    def instance(state: InstanceState, config: RunnableConfig) -> dict[str, Any]:
        events.append(("instance", state["index"]))
        with semaphore:
            if start_hook is not None:
                start_hook(state["index"])
            result = body.invoke(state, {**config, "recursion_limit": child_limit})
        assert max(step for _, step in result["trace"]) == 3
        return {
            "entries": [{"iteration_index": state["index"], "outputs": result["outputs"]}],
            "trace": [("instance", config["metadata"]["langgraph_step"])],
        }

    def finalize(state: SendState) -> dict[str, Any]:
        return {"collected": sorted(state.get("entries", []), key=lambda entry: entry["iteration_index"])}

    graph.add_node("dispatch", _node("dispatch", dispatch))
    graph.add_node("instance", instance)
    graph.add_node("finalize", _node("finalize", finalize))
    graph.add_node("successor", _node("successor"))
    graph.add_edge(START, "dispatch")
    graph.add_conditional_edges("dispatch", route)
    graph.add_edge("instance", "finalize")
    graph.add_edge("finalize", "successor")
    graph.add_edge("successor", END)
    if unrelated is not None:
        graph.add_node("other_gate", _node("other_gate"))

        def other(state: Any) -> dict[str, Any]:
            unrelated()
            return {}

        graph.add_node("other", _node("other", other))
        graph.add_edge(START, "other_gate")
        graph.add_edge("other_gate", "other")
        graph.add_edge("other", END)
    return graph.compile(checkpointer=MemorySaver() if pause else None)


def _items(count: int) -> dict[str, Any]:
    return {"items": [{"nested": []} for _ in range(count)]}


def _assert_send(result: dict[str, Any], count: int) -> None:
    assert [entry["iteration_index"] for entry in result["collected"]] == list(range(count))
    for index, entry in enumerate(result["collected"]):
        assert set(entry["outputs"]) == {"choose", "left" if index % 2 == 0 else "right", "finish"}
        assert all(value == {"index": index, "value": {"nested": [index]}} for value in entry["outputs"].values())
    assert [key for key, _ in result["trace"]].count("finalize") == 1
    assert [key for key, _ in result["trace"]].count("successor") == 1


@pytest.mark.parametrize("count,steps", [(0, 3), (1, 4), (3, 4)])
def test_send_conditional_instances_and_separate_budget(count: int, steps: int) -> None:
    """Child takes three supersteps; parent wrapper takes one regardless of N."""
    initial = _items(count)
    result = _measure(_send_graph(), initial, steps, 5)
    _assert_send(result, count)
    assert initial == _items(count)
    assert result["items"] == _items(count)["items"]


def test_send_child_budget_has_its_own_fencepost() -> None:
    """Increasing only the parent's budget cannot rescue an undersized child."""
    with pytest.raises(GraphRecursionError):
        _send_graph(child_limit=3).invoke(_items(1), {"recursion_limit": 10000})


def test_send_over_limit_raises_before_any_instance() -> None:
    """No body side effect can precede pre-dispatch failure."""
    events: list[tuple[str, int]] = []
    with pytest.raises(ValueError, match="pre-dispatch"):
        _send_graph(raises=True, events=events).invoke(_items(4))
    assert events == []


@pytest.mark.parametrize("count,warns", [(3, False), (5, True)])
def test_send_truncates_only_over_limit(count: int, warns: bool) -> None:
    """Exactly N succeeds quietly; over N exports only the first N indices."""
    with structlog.testing.capture_logs() as logs:
        result = _send_graph().invoke(_items(count))
    _assert_send(result, 3)
    assert [entry["event"] for entry in logs] == (["loop_max_iterations_hit"] if warns else [])


def test_send_output_contract_remains_inside_instance() -> None:
    """An invalid business output fails instead of leaking into collected."""
    with pytest.raises(ValueError, match="output contract"):
        _send_graph(invalid=True).invoke(_items(2))


def test_send_inverse_completion_is_index_sorted() -> None:
    """Events force inverse completion without relying on timing or sleep."""
    finished = [threading.Event() for _ in range(3)]
    order: list[int] = []

    def finish(index: int) -> None:
        if index < 2:
            assert finished[index + 1].wait(timeout=5)
        order.append(index)
        finished[index].set()

    result = _send_graph(finish_hook=finish).invoke(_items(3))
    assert order == [2, 1, 0]
    _assert_send(result, 3)


def test_send_cap_is_local_to_loop_and_covers_whole_instance() -> None:
    """Two active instances plus an unrelated branch must enter together."""
    barrier = threading.Barrier(3)
    lock = threading.Lock()
    active = 0
    peak = 0
    started = 0

    def start(index: int) -> None:
        nonlocal active, peak, started
        with lock:
            active += 1
            peak = max(peak, active)
            started += 1
            first_two = started <= 2
        if first_two:
            barrier.wait(timeout=5)

    def finish(index: int) -> None:
        nonlocal active
        with lock:
            active -= 1

    result = _send_graph(
        maximum=5, cap=2, start_hook=start, finish_hook=finish, unrelated=lambda: barrier.wait(timeout=5)
    ).invoke(_items(5))
    _assert_send(result, 5)
    assert peak == 2
    assert active == 0


def test_send_interrupt_resume_preserves_local_context_and_unique_collection() -> None:
    """MemorySaver resumes only the paused body path; side effects can replay."""
    events: list[tuple[str, int]] = []
    graph = _send_graph(pause=True, events=events)
    config: RunnableConfig = {"configurable": {"thread_id": "fix01-send-interrupt"}, "recursion_limit": 5}
    initial = _items(3)
    paused = graph.invoke(initial, config)
    assert "__interrupt__" in paused
    before = Counter(events)
    result = graph.invoke(Command(resume="continue"), config)
    _assert_send(result, 3)
    assert initial == _items(3)
    after = Counter(events)
    assert after[("right", 1)] == 2
    assert before[("right", 1)] == 1
    assert after[("instance", 1)] == 2
    assert all(count == 1 for event, count in after.items() if event not in {("right", 1), ("instance", 1)})
    assert not any(name == "left" and index == 1 for name, index in events)


@pytest.mark.parametrize("length,rounds,steps", [(1, 1, 2), (2, 3, 7), (3, 25, 76)])
def test_single_entry_ordinary_cycle_budget(length: int, rounds: int, steps: int) -> None:
    """Count every cycle member at most max_cycles times, plus the successor."""
    graph = StateGraph(_schema("round"))
    previous = START
    for index in range(length):
        key = f"cycle_{index}"
        action = (lambda state: {"round": (state["round"] or 0) + 1}) if index == 0 else None
        graph.add_node(key, _node(key, action))
        graph.add_edge(previous, key)
        previous = key
    graph.add_node("successor", _node("successor"))
    graph.add_conditional_edges(previous, lambda state: "cycle_0" if state.round < rounds else "successor")
    graph.add_edge("successor", END)
    result = _measure(graph.compile(), {}, steps, length * rounds + 2)
    assert result["round"] == rounds


def test_installed_versions_are_available_for_reproduction(record_property: Any) -> None:
    """Record the actual package set instead of copying historical versions."""
    for package in ("langgraph", "langgraph-checkpoint", "langchain-core", "pydantic"):
        record_property(package, version(package))


def test_barrier_tokens_do_not_leak_when_conditional_length_changes() -> None:
    """A completed short activation cannot release the next longer activation."""
    result = _measure(_structured(rounds=3, right=None), {}, 28, 46)
    joins = [step for key, step in result["trace"] if key == "join"]
    assert joins == [9, 19, 28]
    assert [step for key, step in result["trace"] if key == "inner_join"] == [7, 17, 26]


def test_unequal_barrier_budget() -> None:
    """A stable token per branch adds a measured step to the longest arm."""
    graph = StateGraph(_schema())
    for key in ("short", "long_a", "long_b", "short_done", "long_done", "join"):
        graph.add_node(key, _node(key))
    graph.add_edge(START, "short")
    graph.add_edge(START, "long_a")
    graph.add_edge("short", "short_done")
    graph.add_edge("long_a", "long_b")
    graph.add_edge("long_b", "long_done")
    graph.add_edge(["short_done", "long_done"], "join")
    graph.add_edge("join", END)
    result = _measure(graph.compile(), {}, 4, 7)
    assert [step for key, step in result["trace"] if key == "join"] == [4]


def _merge_fields(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    return {**deepcopy(left), **deepcopy(right)}


class OutputState(TypedDict, total=False):
    ordinary: dict[str, Any]
    meta: dict[str, Any]
    output: Annotated[dict[str, Any], _merge_fields]


def test_complete_dictionary_overwrite_and_distinct_terminal_merge() -> None:
    """Empty ordinary outputs replace previous keys; terminal fields accumulate."""
    graph = StateGraph(OutputState)
    graph.add_node("first", lambda state: {"ordinary": {"optional": [1]}, "meta": {"old": True}})
    graph.add_node("again", lambda state: {"ordinary": {}, "meta": {"fresh": True}})
    graph.add_node("a", lambda state: {"output": {"a": {"nested": [1]}}})
    graph.add_node("b", lambda state: {"output": {"b": {"nested": [2]}}})
    graph.add_edge(START, "first")
    graph.add_edge("first", "again")
    graph.add_edge("again", "a")
    graph.add_edge("again", "b")
    graph.add_edge("a", END)
    graph.add_edge("b", END)
    result = graph.compile().invoke({})
    assert result == {"ordinary": {}, "meta": {"fresh": True}, "output": {"a": {"nested": [1]}, "b": {"nested": [2]}}}


def test_detached_channel_updates_survive_later_local_mutation() -> None:
    """Native dictionary channels need explicit copies at adapter boundaries."""
    source = {"nested": {"values": [1]}}
    graph = StateGraph(OutputState)

    def writer(state: OutputState) -> dict[str, Any]:
        pending = deepcopy(source)
        delivered = deepcopy(pending)
        pending["nested"]["values"].append(2)
        source["nested"]["values"].append(3)
        return {"ordinary": delivered}

    def reader(state: OutputState) -> dict[str, Any]:
        local_view = deepcopy(state["ordinary"])
        overlay = deepcopy(local_view)
        overlay["nested"]["values"].append(4)
        local_view["nested"]["values"].append(5)
        return {"output": {"seen": deepcopy(state["ordinary"])}}

    graph.add_node("writer", writer)
    graph.add_node("reader", reader)
    graph.add_edge(START, "writer")
    graph.add_edge("writer", "reader")
    graph.add_edge("reader", END)
    result = graph.compile().invoke({})
    assert result["ordinary"] == result["output"]["seen"] == {"nested": {"values": [1]}}
    assert source == {"nested": {"values": [1, 3]}}

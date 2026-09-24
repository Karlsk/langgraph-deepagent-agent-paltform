"""Unit tests for app/workflow/var_pool.py (spec-p2 TC-P2-01, CONTRACT §4.2).

Covers the channel mapping, read accessors, the pending-write collector and
every write guard, including the v2.2.2 set_state rules (add wrap / last
overwrite / assign-only). Zero network / zero LLM / zero external services.
"""

import pytest
from pydantic import BaseModel, create_model

from app.workflow.dsl import StateVar
from app.workflow.models import (
    InvalidRefError,
    MissingRefError,
    WriteOutOfScopeError,
)
from app.workflow.var_pool import (
    RESERVED_ROOTS,
    VarPool,
    channel_name_for,
)

pytestmark = pytest.mark.unit


def _state() -> dict:
    return {
        "sys": {"trace_id": "tr-1", "run_id": "rn-1"},
        "input": {"question": "q"},
        "config": {"region": "cn"},
        "secrets": {"sdn_password": "pw"},
        "output": {},
        "state__evidence": ["seed"],
        "state__latest": "",
        "nodes__a__outputs": {"x": [1, 2], "flag": True},
        "nodes__a__meta": {"started_at": "t0"},
        "nodes__b__outputs": {},
        "nodes__b__meta": {},
    }


def _state_vars() -> dict[str, StateVar]:
    return {
        "evidence": StateVar(type="list", default=[], reducer="add"),
        "latest": StateVar(type="str", default="", reducer="last"),
    }


def _assign_pool(state: dict | None = None) -> VarPool:
    return VarPool(
        state if state is not None else _state(),
        writer_key="assign_round",
        state_vars=_state_vars(),
        writer_kind="assign",
    )


class TestChannelNameFor:
    def test_reserved_roots_frozen(self) -> None:
        assert RESERVED_ROOTS == (
            "sys",
            "input",
            "nodes",
            "output",
            "config",
            "secrets",
            "state",
        )

    @pytest.mark.parametrize("root", ["sys", "input", "config", "secrets", "output"])
    def test_plain_roots_keep_the_rest(self, root: str) -> None:
        assert channel_name_for((root, "k", "deeper")) == (root, ("k", "deeper"))
        assert channel_name_for((root,)) == (root, ())

    def test_nodes_outputs_and_meta(self) -> None:
        assert channel_name_for(("nodes", "a", "outputs", "x")) == (
            "nodes__a__outputs",
            ("x",),
        )
        assert channel_name_for(("nodes", "a", "meta")) == ("nodes__a__meta", ())
        assert channel_name_for(("nodes", "a", "meta", "finished_at")) == (
            "nodes__a__meta",
            ("finished_at",),
        )

    def test_state_is_flat(self) -> None:
        assert channel_name_for(("state", "evidence")) == ("state__evidence", ())

    @pytest.mark.parametrize(
        "path",
        [
            (),
            ("bogus", "x"),
            ("nodes",),
            ("nodes", "a"),
            ("nodes", "a", "weird", "x"),
            ("state",),
            ("state", "evidence", "x"),
        ],
    )
    def test_illegal_paths_raise(self, path: tuple[str, ...]) -> None:
        with pytest.raises(InvalidRefError):
            channel_name_for(path)


class TestReads:
    def test_get_is_type_faithful_and_descends_dicts(self) -> None:
        pool = VarPool(_state())
        assert pool.get(("nodes", "a", "outputs", "x")) == [1, 2]
        assert isinstance(pool.get(("nodes", "a", "outputs", "x")), list)
        assert pool.get(("sys", "trace_id")) == "tr-1"
        assert pool.get(("state", "evidence")) == ["seed"]
        assert pool.get(("sys",)) == {"trace_id": "tr-1", "run_id": "rn-1"}

    def test_miss_raises_missing_ref_with_path_in_message(self) -> None:
        pool = VarPool(_state())
        with pytest.raises(MissingRefError) as exc:
            pool.get(("nodes", "a", "outputs", "missing"))
        assert "nodes.a.outputs.missing" in str(exc.value)
        with pytest.raises(MissingRefError):
            pool.get(("state", "unknown_var"))

    def test_descend_into_scalar_is_a_miss(self) -> None:
        pool = VarPool(_state())
        with pytest.raises(MissingRefError):
            pool.get(("nodes", "a", "outputs", "flag", "sub"))

    def test_present_none_is_not_a_miss(self) -> None:
        pool = VarPool({**_state(), "nodes__a__outputs": {"x": None}})
        assert pool.get(("nodes", "a", "outputs", "x")) is None
        assert pool.has(("nodes", "a", "outputs", "x")) is True

    def test_get_or_defaults_on_miss_but_shape_errors_still_raise(self) -> None:
        pool = VarPool(_state())
        assert pool.get_or(("nodes", "a", "outputs", "missing"), "dft") == "dft"
        assert pool.get_or(("nodes", "a", "outputs", "missing")) is None
        with pytest.raises(InvalidRefError):
            pool.get_or(("bogus", "x"), "dft")

    def test_has_reports_presence(self) -> None:
        pool = VarPool(_state())
        assert pool.has(("input", "question")) is True
        assert pool.has(("input", "absent")) is False

    def test_snapshot_returns_nested_copy(self) -> None:
        pool = VarPool(_state())
        snap = pool.snapshot()
        assert snap["sys"]["trace_id"] == "tr-1"
        snap["sys"]["trace_id"] = "mutated"
        snap["nodes__a__outputs"]["x"].append(3)
        assert pool.get(("sys", "trace_id")) == "tr-1"
        assert pool.get(("nodes", "a", "outputs", "x")) == [1, 2]

    def test_iteration_overlay_shadows_sys_iteration_keys(self) -> None:
        pool = VarPool(_state()).iteration_overlay(7, "item-7")
        assert pool.get(("sys", "iteration_index")) == 7
        assert pool.get(("sys", "iteration_item")) == "item-7"
        assert pool.get(("sys", "trace_id")) == "tr-1"


class TestNonMappingState:
    """EXP-VARCHAN finding 5: node input is the state model instance (not a Mapping)."""

    def test_model_instance_is_normalized_to_its_channel_map(self) -> None:
        model = create_model(  # pyright: ignore[reportCallIssue]
            "ChanState",
            __base__=BaseModel,
            nodes__a__outputs=(dict, {"x": [1, 2]}),
            state__evidence=(list, ["seed"]),
        )(nodes__a__outputs={"x": [1, 2]}, state__evidence=["seed"])
        pool = VarPool(model, writer_key="a")  # pyright: ignore[reportArgumentType]
        assert pool.get(("nodes", "a", "outputs", "x")) == [1, 2]
        assert pool.get(("state", "evidence")) == ["seed"]
        pool.set("flag", True)
        assert pool.drain() == {"nodes__a__outputs": {"flag": True}}


class TestWrites:
    def test_set_collects_into_own_outputs_channel(self) -> None:
        pool = VarPool(_state(), writer_key="a")
        pool.set("x", [9])
        pool.set("flag", False)
        assert pool.drain() == {"nodes__a__outputs": {"x": [9], "flag": False}}
        assert pool.drain() == {}

    def test_set_meta_collects_into_own_meta_channel(self) -> None:
        pool = VarPool(_state(), writer_key="a")
        pool.set_meta("finished_at", "t1")
        assert pool.drain() == {"nodes__a__meta": {"finished_at": "t1"}}

    def test_set_never_leaks_into_top_level_channels(self) -> None:
        pool = VarPool(_state(), writer_key="a")
        pool.set("messages", ["hi"])
        pool.set("trace_id", "forged")
        drained = pool.drain()
        assert drained == {"nodes__a__outputs": {"messages": ["hi"], "trace_id": "forged"}}
        assert set(drained) == {"nodes__a__outputs"}

    def test_set_system_only_for_cursor_writers_and_merges_sys(self) -> None:
        cursor = VarPool(_state(), writer_key="loop_1.__cursor__")
        cursor.set_system("iteration_index", 3)
        drained = cursor.drain()
        assert drained["sys"]["iteration_index"] == 3
        assert drained["sys"]["trace_id"] == "tr-1"
        with pytest.raises(WriteOutOfScopeError):
            VarPool(_state(), writer_key="a").set_system("iteration_index", 3)

    @pytest.mark.parametrize(
        "method,args",
        [
            ("set", ("x", 1)),
            ("set_meta", ("k", 1)),
            ("set_system", ("k", 1)),
            ("set_state", ("latest", "v")),
        ],
    )
    def test_read_only_pool_rejects_every_write(self, method: str, args: tuple) -> None:
        pool = VarPool(_state())
        with pytest.raises(WriteOutOfScopeError):
            getattr(pool, method)(*args)

    def test_sibling_pools_do_not_share_pending(self) -> None:
        state = _state()
        pa = VarPool(state, writer_key="a")
        pb = VarPool(state, writer_key="b")
        pa.set("x", 1)
        pb.set("y", 2)
        assert pa.drain() == {"nodes__a__outputs": {"x": 1}}
        assert pb.drain() == {"nodes__b__outputs": {"y": 2}}

    def test_scoped_pool_rebases_writer_identity(self) -> None:
        base = VarPool(_state(), writer_key="a")
        sub = base.scoped("b")
        sub.set("y", 5)
        assert sub.drain() == {"nodes__b__outputs": {"y": 5}}
        base.set("x", 1)
        assert base.drain() == {"nodes__a__outputs": {"x": 1}}

    def test_derived_views_cannot_write_state(self) -> None:
        with pytest.raises(WriteOutOfScopeError):
            VarPool(_state(), writer_key="a").scoped("b").set_state("latest", "v")
        with pytest.raises(WriteOutOfScopeError):
            VarPool(_state(), writer_key="a").iteration_overlay(0, "i").set_state("latest", "v")


class TestSetState:
    def test_add_wraps_single_element(self) -> None:
        pool = _assign_pool()
        pool.set_state("evidence", "finding-1")
        assert pool.drain() == {"state__evidence": ["finding-1"]}

    def test_add_appends_each_write_before_channel_merge(self) -> None:
        pool = _assign_pool()
        pool.set_state("evidence", "a")
        pool.set_state("evidence", "b")
        assert pool.drain() == {"state__evidence": ["a", "b"]}

    def test_last_overwrites(self) -> None:
        pool = _assign_pool()
        pool.set_state("latest", "one")
        pool.set_state("latest", "two")
        assert pool.drain() == {"state__latest": "two"}

    def test_rejects_non_assign_writer(self) -> None:
        pool = VarPool(_state(), writer_key="a", state_vars=_state_vars(), writer_kind="llm")
        with pytest.raises(WriteOutOfScopeError):
            pool.set_state("latest", "v")

    def test_rejects_undeclared_var(self) -> None:
        with pytest.raises(WriteOutOfScopeError):
            _assign_pool().set_state("undeclared", "v")

    def test_rejects_when_state_vars_missing(self) -> None:
        pool = VarPool(_state(), writer_key="assign_round", writer_kind="assign")
        with pytest.raises(WriteOutOfScopeError):
            pool.set_state("latest", "v")


def test_nested_values_are_detached_at_every_boundary() -> None:
    """Local mutations cannot cross get, set, drain or derived-view boundaries."""
    state = {"nodes__source__outputs": {"value": [{"items": [1]}]}, "sys": {}}
    pool = VarPool(state, writer_key="sink")
    value = pool.get(("nodes", "source", "outputs", "value"))
    assert type(value) is list and type(value[0]) is dict
    pool.set("value", value)
    value[0]["items"].append(2)
    first = pool.drain()
    assert state["nodes__source__outputs"]["value"] == [{"items": [1]}]
    assert first["nodes__sink__outputs"]["value"] == [{"items": [1]}]
    overlay_item = {"items": [3]}
    overlay = pool.iteration_overlay(0, overlay_item).scoped("other")
    overlay_item["items"].append(4)
    assert overlay.get(("sys", "iteration_item")) == {"items": [3]}
    pool.set("value", [{"items": [5]}])
    pool.drain()["nodes__sink__outputs"]["value"][0]["items"].append(6)
    assert first["nodes__sink__outputs"]["value"] == [{"items": [1]}]
    assert pool.drain() == {}


@pytest.mark.parametrize("method", ["get", "get_or"])
@pytest.mark.parametrize(
    "channel,path",
    [
        ("input", ("input", "value")),
        ("config", ("config", "value")),
        ("secrets", ("secrets", "value")),
        ("output", ("output", "value")),
        ("sys", ("sys", "value")),
        ("nodes__source__outputs", ("nodes", "source", "outputs", "value")),
        ("nodes__source__meta", ("nodes", "source", "meta", "value")),
        ("state__value", ("state", "value")),
    ],
)
def test_read_mutation_never_writes_state(method: str, channel: str, path: tuple[str, ...]) -> None:
    """Every readable namespace returns concrete containers detached from state."""
    nested = {"items": [1]}
    state = {channel: nested if channel == "state__value" else {"value": nested}}
    pool = VarPool(state)
    value = getattr(pool, method)(path)
    assert type(value) is dict and type(value["items"]) is list
    value["items"].append(2)
    assert nested == {"items": [1]}
    assert pool.get(path) == {"items": [1]}
    assert pool.drain() == {}


@pytest.mark.parametrize(
    "method,field,channel",
    [
        ("set", "value", "nodes__sink.__cursor____outputs"),
        ("set_meta", "value", "nodes__sink.__cursor____meta"),
        ("set_system", "value", "sys"),
        ("set_state", "last", "state__last"),
        ("set_state", "add", "state__add"),
    ],
)
def test_setters_capture_nested_values(method: str, field: str, channel: str) -> None:
    """Each setter captures its value before the caller can mutate it again."""
    pool = VarPool(
        {"sys": {}},
        writer_key="sink.__cursor__",
        writer_kind="assign",
        state_vars={"last": StateVar(type="json"), "add": StateVar(type="list", reducer="add")},
    )
    value = {"items": [1]}
    getattr(pool, method)(field, value)
    value["items"].append(2)
    first = pool.drain()[channel]
    captured = first[0] if field == "add" else first if field == "last" else first[field]
    assert captured == {"items": [1]}
    getattr(pool, method)(field, value)
    captured["items"].append(9)
    second = pool.drain()[channel]
    captured_second = second[0] if field == "add" else second if field == "last" else second[field]
    assert captured_second == {"items": [1, 2]}
    assert value == {"items": [1, 2]}
    assert pool.drain() == {}


def test_derived_views_snapshot_and_sys_merge_are_detached() -> None:
    """Overlay inputs, exports and sys updates never expose another view's values."""
    state = {"sys": {"history": [{"items": [1]}]}}
    supplied = {"iteration_item": {"items": [2]}}
    base = VarPool(state, overlay=supplied, writer_key="assigner", writer_kind="assign", state_vars=_state_vars())
    scoped = base.scoped("loop.__cursor__")
    derived = base.iteration_overlay(3, {"items": [3]})
    supplied["iteration_item"]["items"].append(9)
    assert base.get(("sys", "iteration_item")) == {"items": [2]}
    assert scoped.get(("sys", "iteration_item")) == {"items": [2]}
    for pool in (base, scoped, derived):
        pool.get(("sys", "iteration_item"))["items"].append(8)
        snapshot = pool.snapshot()
        snapshot["sys"]["history"][0]["items"].append(8)
        snapshot["sys"]["iteration_item"]["items"].append(8)
    assert derived.get(("sys", "iteration_item")) == {"items": [3]}
    scoped.set_system("iteration_index", 4)
    first = scoped.drain()
    first["sys"]["history"][0]["items"].append(7)
    first["sys"]["iteration_item"]["items"].append(7)
    scoped.set_system("iteration_index", 5)
    second = scoped.drain()
    assert second["sys"] == {"history": [{"items": [1]}], "iteration_item": {"items": [2]}, "iteration_index": 5}
    assert state == {"sys": {"history": [{"items": [1]}]}}
    for pool in (scoped, derived, derived.scoped("other")):
        with pytest.raises(WriteOutOfScopeError):
            pool.set_state("latest", "forbidden")

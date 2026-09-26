"""Unit tests for app.workflow.nodes.subworkflow_node v2 (spec-p2 §3.5, spec-p4 §3).

v2 shape: ``SubWorkflowNodeConfig`` is the spec-p4 §3 model (``workflow_id`` /
``version`` / ``inputs_mapping`` / ``timeout``) with v1's ``inherit_input`` gone
(CONTRACT §11.3 — the DSL has no such field, so this suite asserts its
exclusion). ``inputs_mapping`` values go through the unified value syntax
against the VarPool, so a dangling ref raises MissingRefError instead of being
silently skipped. The node returns the inner run's whole ``output`` dict, which
the frozen §4.7 template writes into this node's private outputs channel: the
v1 ``{node}_result`` magic key and the ``dual_write=False`` clobber guard are
both structurally unnecessary now.

Zero network / zero registry: the runner is a recording fake.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from pydantic import ValidationError

from app.workflow.dsl import FieldDef, FieldType
from app.workflow.models import (
    ConfigError,
    ContractMismatchError,
    ExecutionLog,
    MissingRefError,
    NestedWorkflowError,
    WorkflowValidationError,
)
from app.workflow.nodes.base import set_run_collector
from app.workflow.nodes.factory import list_node_types
from app.workflow.nodes.subworkflow_node import SubWorkflowNode, SubWorkflowNodeConfig
from app.workflow.ports import NodeDeps

pytestmark = pytest.mark.unit

INNER_WORKFLOW = "inner_wf"
SECRET_MAPPING_VALUE = "mapping-value-must-not-be-logged"  # noqa: S105 — dummy sentinel for S15 leak tests


class FakeCollector:
    """Duck-typed run-level log collector (V-15/H3)."""

    def __init__(self) -> None:
        """Open an empty log list."""
        self.logs: list[ExecutionLog] = []

    def add(self, log: ExecutionLog) -> None:
        """Record one execution log."""
        self.logs.append(log)


@contextmanager
def collector() -> Iterator[FakeCollector]:
    """Install a fake run collector for the duration of the block."""
    fake = FakeCollector()
    set_run_collector(fake)
    try:
        yield fake
    finally:
        set_run_collector(None)


class FakeRunner:
    """Records every call and returns the frozen three-key envelope (§4.12)."""

    def __init__(self, output: dict[str, Any] | None = None, error: Exception | None = None) -> None:
        """Remember the canned inner output (or the error to raise)."""
        self.calls: list[tuple[str, dict[str, Any], str]] = []
        self.output = {"answer": 42} if output is None else output
        self.error = error

    def __call__(self, workflow_id: str, input_data: dict[str, Any], caller_label: str) -> dict[str, Any]:
        """Record the call, then return the envelope or raise the canned error."""
        self.calls.append((workflow_id, input_data, caller_label))
        if self.error is not None:
            raise self.error
        return {"output": dict(self.output), "run_id": "inner-run-1", "inner_log_count": 2}

    @property
    def last_input(self) -> dict[str, Any]:
        """The payload of the most recent call."""
        return self.calls[-1][1]


def make_deps(runner: FakeRunner | None = None, *, with_runner: bool = True) -> tuple[NodeDeps, FakeRunner]:
    """Build a NodeDeps bundle around a recording runner."""
    fake = FakeRunner() if runner is None else runner
    return (NodeDeps(workflow_runner=fake if with_runner else None), fake)


def make_node(
    config: SubWorkflowNodeConfig | dict[str, Any] | None = None,
    inputs: dict[str, Any] | None = None,
    outputs: list[FieldDef] | None = None,
    *,
    key: str = "sub1",
    deps: NodeDeps | None = None,
    runner: FakeRunner | None = None,
) -> SubWorkflowNode:
    """Build a SubWorkflowNode wired to a recording runner unless deps are given."""
    bundle = deps if deps is not None else make_deps(runner)[0]
    return SubWorkflowNode(
        key,
        {"workflow_id": INNER_WORKFLOW, "inputs_mapping": {}} if config is None else config,
        {} if inputs is None else inputs,
        outputs,
        bundle,
    )


def _state(key: str = "sub1", /, **channels: Any) -> dict[str, Any]:
    """A v2 run state whose node channels exist for ``key`` (create_state shape)."""
    state: dict[str, Any] = {
        "sys": {"trace_id": "tr-1", "run_id": "rn-1"},
        "input": {"query": "hello"},
        "config": {},
        "secrets": {},
        "output": {},
        f"nodes__{key}__outputs": {},
        f"nodes__{key}__meta": {},
    }
    state.update(channels)
    return state


def run_node(node: SubWorkflowNode, state: dict[str, Any] | None = None) -> dict[str, Any]:
    """Invoke the frozen §4.7 runnable and return the drained channel updates."""
    return node.build_runnable().invoke(_state(node.key) if state is None else state)


def outputs_of(drained: dict[str, Any], key: str = "sub1") -> dict[str, Any]:
    """The node's own outputs channel from a drained update."""
    return dict(drained[f"nodes__{key}__outputs"])


class TestConfig:
    """SubWorkflowNodeConfig is the frozen spec-p4 §3 model with extras forbidden."""

    def test_workflow_id_is_required(self) -> None:
        """Omitting workflow_id is a validation error, not a silent default."""
        with pytest.raises(ValidationError):
            SubWorkflowNodeConfig()  # pyright: ignore[reportCallIssue]

    @pytest.mark.parametrize("blank", ["", "   ", "\n\t "])
    def test_blank_workflow_id_rejected(self, blank: str) -> None:
        """A blank id would only fail much later at run time, so it is rejected here."""
        with pytest.raises(ValidationError, match="workflow_id"):
            SubWorkflowNodeConfig(workflow_id=blank)

    def test_defaults(self) -> None:
        """Version pins nothing and timeout is 600s when mapping is explicit."""
        cfg = SubWorkflowNodeConfig(workflow_id=INNER_WORKFLOW, inputs_mapping={})
        assert cfg.version is None
        assert cfg.inputs_mapping == {}
        assert cfg.timeout == 600

    def test_inputs_mapping_is_required_even_when_empty(self) -> None:
        with pytest.raises(ValidationError, match="inputs_mapping"):
            SubWorkflowNodeConfig.model_validate({"workflow_id": INNER_WORKFLOW})

    @pytest.mark.parametrize("bad", [True, "3", 0, -1])
    def test_version_is_a_strict_positive_integer(self, bad: object) -> None:
        with pytest.raises(ValidationError):
            SubWorkflowNodeConfig.model_validate({"workflow_id": INNER_WORKFLOW, "version": bad, "inputs_mapping": {}})

    @pytest.mark.parametrize("bad", [True, "3", 0, -1])
    def test_timeout_is_a_strict_positive_integer(self, bad: object) -> None:
        with pytest.raises(ValidationError):
            SubWorkflowNodeConfig.model_validate({"workflow_id": INNER_WORKFLOW, "timeout": bad, "inputs_mapping": {}})

    def test_workflow_id_is_stripped(self) -> None:
        """Surrounding whitespace in YAML must not become part of the reference."""
        cfg = SubWorkflowNodeConfig(workflow_id="  inner_wf  ", inputs_mapping={})
        assert cfg.workflow_id == "inner_wf"

    def test_extra_field_forbidden(self) -> None:
        """Unknown config keys are rejected (§4.8 extra='forbid')."""
        with pytest.raises(ValidationError, match="bogus"):
            SubWorkflowNodeConfig.model_validate({"workflow_id": INNER_WORKFLOW, "inputs_mapping": {}, "bogus": 1})

    def test_inherit_input_is_gone(self) -> None:
        """CONTRACT §11.3: the DSL has no inherit_input, so the config must reject it."""
        with pytest.raises(ValidationError, match="inherit_input"):
            SubWorkflowNodeConfig.model_validate({"workflow_id": INNER_WORKFLOW, "inherit_input": True})

    def test_input_map_is_gone(self) -> None:
        """The v1 dot-path ``input_map`` key is replaced by value-syntax ``inputs_mapping``."""
        with pytest.raises(ValidationError, match="input_map"):
            SubWorkflowNodeConfig.model_validate({"workflow_id": INNER_WORKFLOW, "input_map": {"a": "input"}})


class TestConstruction:
    def test_node_type_and_key(self) -> None:
        """The node reports its frozen plugin type and key."""
        node = make_node(key="call_inner")
        assert node.key == "call_inner"
        assert node.node_type == "subworkflow"

    def test_no_default_outputs_contract(self) -> None:
        """Outputs come from the child contract (P4 auto-sync), so nothing is materialized here."""
        assert make_node().outputs == []

    def test_declared_outputs_are_kept(self) -> None:
        """A declared contract is stored as given, ready for the frozen outputs gate."""
        declared = [FieldDef(key="answer", type=FieldType.int)]
        assert make_node(outputs=declared).outputs == declared

    def test_config_is_stored_as_plain_dict(self) -> None:
        """BaseNode keeps config untyped for plugin friendliness (§2.2)."""
        node = make_node()
        assert node.config["workflow_id"] == INNER_WORKFLOW

    def test_accepts_config_instance(self) -> None:
        """A pre-validated config object is used as-is."""
        cfg = SubWorkflowNodeConfig(workflow_id=INNER_WORKFLOW, version=3, inputs_mapping={})
        assert make_node(cfg).config["version"] == 3


class TestValidateConfig:
    def test_valid_config_returns_none(self) -> None:
        """K4: the hook raises on problems and returns None otherwise."""
        assert make_node().validate_config() is None

    def test_inputs_are_forbidden(self) -> None:
        """§4.8: the subworkflow mapping lives in config, so node inputs must stay empty."""
        node = make_node(inputs={"query": "hello"})
        with pytest.raises(WorkflowValidationError, match="inputs_mapping"):
            node.validate_config()


class TestExecute:
    def test_inner_output_becomes_node_outputs(self) -> None:
        """The whole inner output dict is this node's outputs (§4.8 子流 outputs 契约)."""
        _, runner = make_deps(FakeRunner(output={"answer": 42, "label": "x"}))
        drained = run_node(make_node(runner=runner))
        assert outputs_of(drained) == {"answer": 42, "label": "x"}

    def test_writes_only_private_channels(self) -> None:
        """drain() hands out this node's outputs/meta channels and nothing else."""
        drained = run_node(make_node())
        assert sorted(drained) == ["nodes__sub1__meta", "nodes__sub1__outputs"]
        assert "finished_at" in drained["nodes__sub1__meta"]

    def test_inner_key_named_input_cannot_clobber_outer_channel(self) -> None:
        """The v1 dual_write=False hazard is gone structurally: writes are channel-scoped."""
        _, runner = make_deps(FakeRunner(output={"input": "inner-default"}))
        state = _state("sub1")
        drained = run_node(make_node(runner=runner), state)
        assert "input" not in drained
        assert outputs_of(drained) == {"input": "inner-default"}
        assert state["input"] == {"query": "hello"}

    def test_no_v1_result_key(self) -> None:
        """The `{node}_result` magic key is retired (§11.1)."""
        drained = run_node(make_node())
        assert "sub1_result" not in drained
        assert "sub1_result" not in outputs_of(drained)

    def test_envelope_meta_keys_do_not_leak(self) -> None:
        """run_id / inner_log_count exist for the audit summary only (S24)."""
        outputs = outputs_of(run_node(make_node()))
        assert "run_id" not in outputs
        assert "inner_log_count" not in outputs
        assert "output" not in outputs

    def test_mapping_literals_pass_through(self) -> None:
        """A YAML literal mapping value reaches the inner payload unchanged."""
        _, runner = make_deps()
        run_node(
            make_node({"workflow_id": INNER_WORKFLOW, "inputs_mapping": {"depth": 3, "flag": True}}, runner=runner)
        )
        assert runner.last_input == {"depth": 3, "flag": True}

    def test_mapping_ref_is_type_faithful(self) -> None:
        """A {ref} leaf keeps its type, so a list is not stringified (§3.2)."""
        _, runner = make_deps()
        config = {
            "workflow_id": INNER_WORKFLOW,
            "inputs_mapping": {"items": {"ref": ["input", "query"]}},
        }
        run_node(make_node(config, runner=runner), _state("sub1", **{"input": {"query": ["a", "b"]}}))
        assert runner.last_input == {"items": ["a", "b"]}

    def test_mapping_template_is_interpolated(self) -> None:
        """A string mapping value is a template, so ${} interpolates (§3.2)."""
        _, runner = make_deps()
        config = {
            "workflow_id": INNER_WORKFLOW,
            "inputs_mapping": {"greeting": "q=${input.query}"},
        }
        run_node(make_node(config, runner=runner))
        assert runner.last_input == {"greeting": "q=hello"}

    def test_mapping_ref_to_upstream_node_outputs(self) -> None:
        """The mapping reads sibling node outputs through the private channel."""
        _, runner = make_deps()
        config = {
            "workflow_id": INNER_WORKFLOW,
            "inputs_mapping": {"token": {"ref": ["nodes", "extract", "outputs", "access_token"]}},
        }
        state = _state("sub1", **{"nodes__extract__outputs": {"access_token": "tk-1"}})
        run_node(make_node(config, runner=runner), state)
        assert runner.last_input == {"token": "tk-1"}

    def test_missing_ref_raises_instead_of_skipping(self) -> None:
        """§11.1: the v1 skip-on-dangling-path silence is retired."""
        config = {
            "workflow_id": INNER_WORKFLOW,
            "inputs_mapping": {"nope": {"ref": ["input", "absent"]}},
        }
        with pytest.raises(MissingRefError, match="input.absent"):
            run_node(make_node(config))

    def test_empty_mapping_sends_empty_payload(self) -> None:
        """Without a mapping the inner workflow starts from its own defaults."""
        _, runner = make_deps()
        run_node(make_node(runner=runner))
        assert runner.last_input == {}

    def test_runner_receives_workflow_id_and_node_key_as_caller_label(self) -> None:
        """The caller label is the node key, which is what S24 audits against."""
        deps, runner = make_deps()
        run_node(make_node(key="call_inner", deps=deps), _state("call_inner"))
        workflow_id, _, caller_label = runner.calls[0]
        assert workflow_id == INNER_WORKFLOW
        assert caller_label == "call_inner"

    def test_outer_state_is_not_mutated(self) -> None:
        """R3/S5: building the inner payload never writes into the outer state."""
        state = _state("sub1")
        before = {key: value for key, value in state.items()}
        config = {"workflow_id": INNER_WORKFLOW, "inputs_mapping": {"q": {"ref": ["input", "query"]}}}
        run_node(make_node(config), state)
        assert state == before

    def test_declared_outputs_contract_is_enforced(self) -> None:
        """The frozen §4.7 gate applies to the inner output once P4 syncs the contract."""
        _, runner = make_deps(FakeRunner(output={"answer": "not-an-int"}))
        declared = [FieldDef(key="answer", type=FieldType.int)]
        with pytest.raises(ContractMismatchError, match="answer"):
            run_node(make_node(outputs=declared, runner=runner))

    def test_runner_failure_propagates(self) -> None:
        """H2/R6: a nested failure is logged then re-raised unchanged, never swallowed."""
        _, runner = make_deps(FakeRunner(error=NestedWorkflowError("cycle detected: a -> b -> a")))
        with pytest.raises(NestedWorkflowError, match="a -> b -> a"):
            run_node(make_node(runner=runner))

    def test_missing_runner_raises_config_error(self) -> None:
        """The runner is injected by the registry, so its absence is an assembly error."""
        deps, _ = make_deps(with_runner=False)
        with pytest.raises(ConfigError, match="workflow_runner"):
            run_node(make_node(deps=deps))

    def test_missing_deps_raises_config_error_naming_the_node(self) -> None:
        """The message identifies which node is mis-assembled."""
        node = SubWorkflowNode("call_inner", {"workflow_id": INNER_WORKFLOW, "inputs_mapping": {}}, {})
        with pytest.raises(ConfigError, match="call_inner"):
            run_node(node, _state("call_inner"))


class TestLogging:
    def test_log_is_summary_only(self) -> None:
        """S24: the summary carries shapes and counts, never the inner payload."""
        _, runner = make_deps(FakeRunner(output={"answer": 42, "label": "x"}))
        with collector() as fake:
            run_node(make_node(runner=runner))
        log = fake.logs[0]
        assert log.node_name == "sub1"
        assert log.node_type == "subworkflow"
        assert log.error is None
        assert sorted(log.input_data) == ["mapped_keys", "timeout", "version", "workflow_id"]
        assert log.input_data["workflow_id"] == INNER_WORKFLOW
        assert sorted(log.output_data) == ["inner_log_count", "output_keys", "run_id"]
        assert log.output_data["output_keys"] == ["answer", "label"]
        assert log.output_data["run_id"] == "inner-run-1"
        assert log.output_data["inner_log_count"] == 2
        assert {"answer": 42, "label": "x"} not in log.output_data.values()

    def test_mapped_values_never_reach_the_log(self) -> None:
        """S15/H6: only the mapping keys are logged, not the resolved values."""
        config = {
            "workflow_id": INNER_WORKFLOW,
            "inputs_mapping": {"token": SECRET_MAPPING_VALUE},
        }
        with collector() as fake:
            run_node(make_node(config))
        assert SECRET_MAPPING_VALUE not in fake.logs[0].model_dump_json()
        assert fake.logs[0].input_data["mapped_keys"] == ["token"]

    def test_failure_is_logged_then_raised(self) -> None:
        """The error branch records the message and re-raises (H2)."""
        _, runner = make_deps(FakeRunner(error=NestedWorkflowError("depth exceeded")))
        with collector() as fake:
            with pytest.raises(NestedWorkflowError):
                run_node(make_node(runner=runner))
        assert fake.logs[0].error is not None
        assert "depth exceeded" in str(fake.logs[0].error)

    def test_no_collector_is_not_an_error(self) -> None:
        """V-15: logs go to the run collector only; running without one is fine."""
        assert run_node(make_node())["nodes__sub1__outputs"] == {"answer": 42}


class TestRegistration:
    def test_self_registered_for_visibility(self) -> None:
        """Module-bottom self-registration keeps the plugin type discoverable (K5)."""
        assert "subworkflow" in list_node_types()

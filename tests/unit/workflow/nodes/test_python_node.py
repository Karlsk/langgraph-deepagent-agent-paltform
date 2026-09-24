"""Unit tests for app.workflow.nodes.python_node (spec-p2 TC-P2-07, CONTRACT §4.8).

Save-time AST contract: ``def main`` missing -> ``PYTHON_MAIN_MISSING``, params
vs inputs keys mismatch -> ``PYTHON_PARAMS_MISMATCH``, literal ``return`` keys
outside the declared outputs -> ``PYTHON_RETURN_KEYS`` (statically visible part),
all as ValidationIssues from ``validation.check_contracts``. Runtime contract:
``main(**inputs)`` receives value-syntax-resolved parameters and the returned key
set / types are gated by the frozen §4.7 template (ContractMismatchError lists
missing/unexpected keys). The v1 entry module loader, state dot-path inputs and
the state_keys write channel are gone.
"""

from typing import Any

import pytest
from pydantic import ValidationError

from app.workflow.dsl import Edge, FieldDef, FieldType, Node, WorkflowDefinition
from app.workflow.models import ContractMismatchError, PythonNodeError, WorkflowValidationError
from app.workflow.nodes.python_node import PythonConfig, PythonNode
from app.workflow.validation import ValidationContext, validate_definition

pytestmark = pytest.mark.unit


class FakeCollector:
    """Duck-typed run-level collector recording added logs."""

    def __init__(self) -> None:
        """Open an empty log list."""
        self.logs: list[Any] = []

    def add(self, log: Any) -> None:
        self.logs.append(log)


def make_node(
    code: str = "def main():\n    return {'result': 'ok'}\n",
    inputs: dict[str, Any] | None = None,
    outputs: list[FieldDef] | None = None,
    *,
    config: dict[str, Any] | None = None,
    key: str = "py1",
) -> PythonNode:
    """Build a PythonNode with explicit outputs unless the caller overrides them."""
    contract = outputs if outputs is not None else [FieldDef(key="result", type=FieldType.str)]
    cfg = {"code": code, **(config or {})}
    return PythonNode(key=key, config=cfg, inputs=inputs or {}, outputs=contract)


def _state(key: str = "py1", **channels: Any) -> dict[str, Any]:
    state = {
        "sys": {"trace_id": "tr-1", "run_id": "rn-1"},
        "input": {},
        "config": {},
        "secrets": {},
        "output": {},
        "nodes__" + key + "__outputs": {},
        "nodes__" + key + "__meta": {},
    }
    state.update(channels)
    return state


def run_node(node: PythonNode, state: dict[str, Any] | None = None) -> dict[str, Any]:
    """Invoke the frozen build_runnable template against a channel-map state."""
    return node.build_runnable().invoke(state if state is not None else _state(node.key))


def py_definition(
    code: str,
    *,
    node_inputs: dict[str, Any] | None = None,
    node_outputs: list[FieldDef] | None = None,
) -> WorkflowDefinition:
    """One-node python workflow whose workflow outputs mirror the node contract."""
    outputs = node_outputs if node_outputs is not None else [FieldDef(key="result", type=FieldType.str)]
    return WorkflowDefinition(
        workflow_id="wf_py",
        entry_point="py1",
        inputs=[FieldDef(key="payload", type=FieldType.str, required=False)],
        outputs=[FieldDef(key="result", type=FieldType.str)],
        nodes=[
            Node(
                key="py1",
                type="python",
                inputs=node_inputs or {},
                config={"code": code},
                outputs=outputs,
            )
        ],
        edges=[Edge(source="py1", target="END")],
    )


def contract_issues(defn: WorkflowDefinition) -> list[Any]:
    """Run the save-time chain and keep only the python contract issues."""
    report = validate_definition(defn, ValidationContext())
    return [issue for issue in report.issues if issue.code.startswith("PYTHON_")]


class TestConfig:
    def test_extra_forbid_rejects_v1_fields(self) -> None:
        for legacy in ({"entry": "m:f"}, {"state_keys": ["a"]}, {"inputs": {"a": "b"}}):
            with pytest.raises(ValidationError):
                PythonConfig(code="def main():\n    return {}\n", **legacy)  # type: ignore[call-arg]

    def test_code_is_required(self) -> None:
        with pytest.raises(ValidationError):
            PythonConfig.model_validate({})

    def test_syntax_error_rejected(self) -> None:
        with pytest.raises(ValidationError):
            PythonConfig(code="def main(:")

    def test_sandboxed_defaults_false(self) -> None:
        assert PythonConfig(code="def main():\n    return {}\n").sandboxed is False


class TestSaveTimeAst:
    def test_missing_main_flagged(self) -> None:
        issues = contract_issues(py_definition("x = 1\n"))
        codes = [issue.code for issue in issues]
        assert "PYTHON_MAIN_MISSING" in codes
        issue = next(i for i in issues if i.code == "PYTHON_MAIN_MISSING")
        assert "py1" in issue.message
        assert "nodes/0/config/code" in issue.message

    def test_param_not_in_inputs_flagged(self) -> None:
        defn = py_definition(
            "def main(a, b):\n    return {'result': a}\n",
            node_inputs={"a": {"ref": ["input", "payload"]}},
        )
        issues = contract_issues(defn)
        assert [issue.code for issue in issues] == ["PYTHON_PARAMS_MISMATCH"]
        assert "b" in issues[0].message
        assert "py1" in issues[0].message

    def test_inputs_key_without_param_flagged(self) -> None:
        defn = py_definition(
            "def main(a):\n    return {'result': a}\n",
            node_inputs={"a": 1, "b": 2},
        )
        issues = contract_issues(defn)
        assert [issue.code for issue in issues] == ["PYTHON_PARAMS_MISMATCH"]
        assert "b" in issues[0].message

    def test_return_literal_key_outside_outputs_flagged(self) -> None:
        defn = py_definition("def main():\n    return {'stray': 1, 'result': 'ok'}\n")
        issues = contract_issues(defn)
        assert [issue.code for issue in issues] == ["PYTHON_RETURN_KEYS"]
        assert "stray" in issues[0].message
        assert "result" not in issues[0].message or "stray" in issues[0].message

    def test_dynamic_return_not_flagged(self) -> None:
        defn = py_definition("def main():\n    return compute()\n")
        assert contract_issues(defn) == []

    def test_valid_code_reports_no_contract_issues(self) -> None:
        defn = py_definition(
            "def main(a):\n    return {'result': str(a)}\n",
            node_inputs={"a": {"ref": ["input", "payload"]}},
        )
        assert contract_issues(defn) == []


class TestValidateConfig:
    def test_outputs_declaration_required(self) -> None:
        node = make_node(outputs=[])
        with pytest.raises(WorkflowValidationError, match="outputs"):
            node.validate_config()

    def test_valid_config_returns_none(self) -> None:
        assert make_node().validate_config() is None


class TestRuntime:
    def test_trusted_python_mutation_keeps_upstream_and_repeated_run_inputs_unchanged(self) -> None:
        node = make_node(
            "def main(value):\n    value[0]['items'].append(2)\n    return {'result': value}\n",
            inputs={"value": {"ref": ["nodes", "source", "outputs", "value"]}},
            outputs=[FieldDef(key="result", type=FieldType.list)],
            config={"sandboxed": False},
        )
        state = _state(nodes__source__outputs={"value": [{"items": [1]}]})
        for _ in range(2):
            result = run_node(node, state)
            assert result["nodes__py1__outputs"] == {"result": [{"items": [1, 2]}]}
            assert state["nodes__source__outputs"] == {"value": [{"items": [1]}]}

    def test_main_receives_resolved_inputs(self) -> None:
        node = make_node(
            "def main(a, b):\n    return {'result': f'{a}-{b}'}\n",
            inputs={"a": {"ref": ["input", "x"]}, "b": "v-${input.y}"},
        )
        result = run_node(node, _state(input={"x": 7, "y": "eight"}))
        assert result["nodes__py1__outputs"]["result"] == "7-v-eight"

    def test_contract_error_lists_missing_and_extra_keys(self) -> None:
        node = make_node("def main():\n    return {'result': 1, 'stray': 2}\n")
        with pytest.raises(ContractMismatchError) as excinfo:
            run_node(node)
        message = str(excinfo.value)
        assert "stray" in message
        assert "unexpected keys" in message

    def test_missing_required_key_raises(self) -> None:
        outputs = [
            FieldDef(key="result", type=FieldType.str),
            FieldDef(key="extra", type=FieldType.str),
        ]
        node = make_node("def main():\n    return {'result': 'ok'}\n", outputs=outputs)
        with pytest.raises(ContractMismatchError) as excinfo:
            run_node(node)
        message = str(excinfo.value)
        assert "extra" in message
        assert "missing keys" in message

    def test_optional_key_may_be_absent(self) -> None:
        outputs = [
            FieldDef(key="result", type=FieldType.str),
            FieldDef(key="maybe", type=FieldType.str, required=False),
        ]
        node = make_node("def main():\n    return {'result': 'ok'}\n", outputs=outputs)
        result = run_node(node)
        assert result["nodes__py1__outputs"] == {"result": "ok"}

    def test_type_mismatch_raises(self) -> None:
        outputs = [FieldDef(key="count", type=FieldType.int)]
        node = make_node("def main():\n    return {'count': 'x'}\n", outputs=outputs)
        with pytest.raises(ContractMismatchError, match="expects int"):
            run_node(node)

    def test_non_dict_return_raises(self) -> None:
        node = make_node("def main():\n    return 42\n")
        with pytest.raises(PythonNodeError, match="dict"):
            run_node(node)

    def test_none_return_raises(self) -> None:
        node = make_node("def main():\n    return None\n")
        with pytest.raises(PythonNodeError):
            run_node(node)

    def test_sandboxed_routes_through_sandbox(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured: dict[str, Any] = {}

        def fake_sandbox(code: str, state: dict[str, Any], *, inputs: dict[str, Any] | None = None) -> dict[str, Any]:
            captured["code"] = code
            captured["state"] = state
            captured["inputs"] = inputs
            return {"result": "sandboxed"}

        monkeypatch.setattr("app.workflow.nodes.python_node.run_sandboxed", fake_sandbox)
        node = make_node(
            "def main(a):\n    return {'result': str(a)}\n",
            inputs={"a": {"ref": ["input", "x"]}},
            config={"sandboxed": True},
        )
        result = run_node(node, _state(input={"x": 3}))
        assert result["nodes__py1__outputs"]["result"] == "sandboxed"
        assert captured["inputs"] == {"a": 3}

    def test_user_code_error_recorded_and_reraised(self) -> None:
        from app.workflow.nodes.base import set_run_collector

        collector = FakeCollector()
        set_run_collector(collector)
        try:
            node = make_node("def main():\n    raise ValueError('boom')\n")
            with pytest.raises(ValueError, match="boom"):
                run_node(node)
        finally:
            set_run_collector(None)
        assert len(collector.logs) == 1
        assert collector.logs[0].error is not None

    def test_logs_are_summary_only(self) -> None:
        from app.workflow.nodes.base import set_run_collector

        sentinel = "SENTINEL_CODE_BODY_MARKER"
        code = f"def main():\n    x = '{sentinel}'\n    return {{'result': x}}\n"
        collector = FakeCollector()
        set_run_collector(collector)
        try:
            node = make_node(code, outputs=[FieldDef(key="result", type=FieldType.str)])
            result = run_node(node)
        finally:
            set_run_collector(None)
        assert result["nodes__py1__outputs"]["result"] == sentinel
        assert len(collector.logs) == 1
        log = collector.logs[0]
        assert log.input_data == {
            "mode": "code",
            "code_chars": len(code),
            "sandboxed": False,
        }
        assert log.output_data == {"output_keys": ["result"]}
        serialized = log.model_dump_json()
        assert sentinel not in serialized

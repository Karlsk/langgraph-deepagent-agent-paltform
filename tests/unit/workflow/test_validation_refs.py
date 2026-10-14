"""Save-time reference rules (spec-p2 §4 / TC-P2-04, CONTRACT v2 §4.5).

The eight §4 rules, each with a passing and a violating case; V-23 output
projection (CONTRACT v2.2.1) judged on the **effective** outputs contract
(a non-empty declared list wins, an empty one falls back to the type's
DEFAULT_OUTPUTS — mirroring factory's ``node.outputs or None``); and
NODE_INPUTS_UNKNOWN_KEY scoped to llm/http/react only (clarified 2026-09-23).

Rule-8 codes follow CONTRACT V-22 (intra-cycle → REF_DOWNSTREAM judged by the
single-round expansion order; outside-cycle non-exit members →
CYCLE_MEMBER_INVISIBLE), which supersedes the older spec-p2 §4 docstring
wording. Zero network / zero LLM / zero external services.
"""

from __future__ import annotations

from typing import Any

import pytest

from app.workflow.dsl import (
    ConditionTree,
    Edge,
    FieldDef,
    FieldType,
    Node,
    SecretRef,
    StateVar,
    WorkflowDefinition,
)
from app.workflow.nodes.http_node import DEFAULT_OUTPUTS as HTTP_DEFAULT_OUTPUTS
from app.workflow.nodes.llm_node import DEFAULT_OUTPUTS as LLM_DEFAULT_OUTPUTS
from app.workflow.nodes.react_node import DEFAULT_OUTPUTS as REACT_DEFAULT_OUTPUTS
from app.workflow.validation import (
    DEFAULT_NODE_OUTPUTS,
    INPUT_PARAM_TYPES,
    ValidationContext,
    ValidationIssue,
    _ref_type_compatible,
    check_contracts,
    check_refs,
    effective_outputs,
    validate_definition,
)

from tests.unit.workflow.p4_fixtures import bind_result, mapping_child
from tests.unit.workflow.test_subworkflow_validation import facts

from tests.unit.workflow.semantic_plugins import register_semantic_plugins

pytestmark = pytest.mark.unit

_CTX = ValidationContext()

_MAIN_NO_ARG = 'def main():\n    return {"step": 1}'
_MAIN_ARG = 'def main(arg):\n    return {"step": arg}'


def _llm(key: str, inputs: dict[str, Any] | None = None, outputs: list[FieldDef] | None = None) -> Node:
    return Node(key=key, type="llm", inputs={"user_prompt": "fixture prompt", **(inputs or {})}, outputs=outputs or [])


def _http(key: str, inputs: dict[str, Any] | None = None, outputs: list[FieldDef] | None = None) -> Node:
    merged = {"url": "https://example.com/api"}
    merged.update(inputs or {})
    return Node(key=key, type="http", inputs=merged, outputs=outputs or [])


def _py(
    key: str,
    inputs: dict[str, Any] | None = None,
    outputs: list[FieldDef] | None = None,
    code: str = _MAIN_NO_ARG,
) -> Node:
    return Node(key=key, type="python", inputs=inputs or {}, config={"code": code}, outputs=outputs or [])


def _edge(source: str, target: str, condition: ConditionTree | None = None, label: str | None = None) -> Edge:
    return Edge(source=source, target=target, condition=condition, label=label)


def _cond(left: Any, right: Any = "OK") -> ConditionTree:
    return ConditionTree(op="eq", left=left, right=right)


def _defn(
    nodes: list[Node],
    edges: list[Edge],
    *,
    kind: str = "task",
    inputs: list[FieldDef] | None = None,
    outputs: list[FieldDef] | None = None,
    config: dict[str, Any] | None = None,
    secrets: dict[str, SecretRef] | None = None,
    state: dict[str, StateVar] | None = None,
    entry_point: str | None = None,
) -> WorkflowDefinition:
    return WorkflowDefinition(
        workflow_id="wf_refs",
        kind=kind,  # type: ignore[arg-type]
        entry_point=entry_point or nodes[0].key,
        inputs=[FieldDef(key="query", type=FieldType.str)] if inputs is None else inputs,
        outputs=[FieldDef(key="response", type=FieldType.str)] if outputs is None else outputs,
        config=config or {},
        secrets=secrets or {},
        state=state or {},
        nodes=nodes,
        edges=edges,
    )


def _codes(issues: list[ValidationIssue]) -> list[str]:
    return [issue.code for issue in issues]


def _first(issues: list[ValidationIssue], code: str) -> ValidationIssue:
    matching = [issue for issue in issues if issue.code == code]
    assert matching, f"expected {code}, got {_codes(issues)}"
    return matching[0]


# ---------------------------------------------------------------- 规则 1 存在性


class TestRule1Existence:
    def test_green_refs_across_namespaces(self) -> None:
        defn = _defn(
            nodes=[
                _llm(
                    "ask",
                    inputs={
                        "user_prompt": "${input.query} · ${config.api_version} · ${secrets.token} · ${state.cursor}"
                    },
                )
            ],
            edges=[_edge("ask", "END")],
            config={"api_version": "v2"},
            secrets={"token": SecretRef(env="WF_TOKEN")},
            state={"cursor": StateVar(type=FieldType.str, default="init")},
        )
        assert check_refs(defn, _CTX) == []

    def test_unknown_input_key(self) -> None:
        defn = _defn(
            nodes=[_llm("ask", inputs={"user_prompt": "${input.missing}"})],
            edges=[_edge("ask", "END")],
        )
        issues = check_refs(defn, _CTX)
        assert _codes(issues) == ["REF_NOT_FOUND"]
        issue = issues[0]
        assert issue.path == ("nodes", "0", "inputs", "user_prompt")
        assert "ask" in issue.message
        assert "input.missing" in issue.message
        assert "规则1" in issue.message

    def test_unknown_node_key(self) -> None:
        defn = _defn(
            nodes=[_llm("ask", inputs={"user_prompt": {"ref": ["nodes", "ghost", "outputs", "response"]}})],
            edges=[_edge("ask", "END")],
        )
        issues = check_refs(defn, _CTX)
        assert _codes(issues) == ["REF_NOT_FOUND"]
        assert "nodes.ghost.outputs.response" in issues[0].message

    def test_unknown_output_field(self) -> None:
        defn = _defn(
            nodes=[_llm("ask", inputs={"user_prompt": "${nodes.ask.outputs.nope}"})],
            edges=[_edge("ask", "END")],
        )
        issues = check_refs(defn, _CTX)
        assert _codes(issues) == ["REF_NOT_FOUND"]
        assert "nodes.ask.outputs.nope" in issues[0].message

    def test_sys_bootstrap_keys_green(self) -> None:
        defn = _defn(
            nodes=[_llm("ask", inputs={"user_prompt": "run ${sys.run_id} / ${sys.trace_id} / ${sys.started_at}"})],
            edges=[_edge("ask", "END")],
        )
        assert check_refs(defn, _CTX) == []

    def test_sys_unknown_key_rejected(self) -> None:
        defn = _defn(
            nodes=[_llm("ask", inputs={"user_prompt": "${sys.unknown_key}"})],
            edges=[_edge("ask", "END")],
        )
        assert _codes(check_refs(defn, _CTX)) == ["REF_NOT_FOUND"]

    def test_sys_history_chat_only(self) -> None:
        chat = _defn(
            nodes=[_llm("greet", inputs={"user_prompt": "${sys.history} ${sys.history_text}"})],
            edges=[_edge("greet", "END")],
            kind="chat",
            inputs=[],
            outputs=[],
        )
        assert check_refs(chat, _CTX) == []

        task = _defn(
            nodes=[_llm("ask", inputs={"user_prompt": "${sys.history}"})],
            edges=[_edge("ask", "END")],
        )
        assert _codes(check_refs(task, _CTX)) == ["REF_NOT_FOUND"]

    def test_undeclared_state_config_secret_rejected(self) -> None:
        defn = _defn(
            nodes=[
                _llm(
                    "ask",
                    inputs={"user_prompt": "${state.undeclared}"},
                )
            ],
            edges=[_edge("ask", "END")],
        )
        assert _codes(check_refs(defn, _CTX)) == ["REF_NOT_FOUND"]

        config_miss = _defn(
            nodes=[_llm("ask", inputs={"user_prompt": "${config.nope}"})],
            edges=[_edge("ask", "END")],
        )
        assert _codes(check_refs(config_miss, _CTX)) == ["REF_NOT_FOUND"]

        secret_miss = _defn(
            nodes=[_llm("ask", inputs={"user_prompt": "${secrets.nope}"})],
            edges=[_edge("ask", "END")],
        )
        assert _codes(check_refs(secret_miss, _CTX)) == ["REF_NOT_FOUND"]


# ---------------------------------------------------------------------- 规则 2/5 深度与黑盒


class TestRule2DepthAndRule5Blackbox:
    @staticmethod
    def _two_node_defn(reader_inputs: dict[str, Any]) -> WorkflowDefinition:
        return _defn(
            nodes=[
                _llm("ask", inputs={"user_prompt": "${input.query}"}),
                _py(
                    "read",
                    inputs=reader_inputs,
                    outputs=[FieldDef(key="step", type=FieldType.int)],
                    code='def main(tok):\n    return {"step": tok}',
                ),
            ],
            edges=[_edge("ask", "read"), _edge("read", "END")],
            outputs=[FieldDef(key="step", type=FieldType.int)],
        )

    def test_green_ref_at_declared_depth(self) -> None:
        # llm 默认契约 tokens: object{in,out,total:int} — 引用第 2 层合法
        defn = self._two_node_defn({"tok": {"ref": ["nodes", "ask", "outputs", "tokens", "in"]}})
        assert check_refs(defn, _CTX) == []

    def test_depth_beyond_declared_tree_rejected(self) -> None:
        defn = self._two_node_defn({"tok": {"ref": ["nodes", "ask", "outputs", "tokens", "in", "extra"]}})
        issues = check_refs(defn, _CTX)
        assert _codes(issues) == ["REF_DEPTH_EXCEEDED"]
        issue = issues[0]
        assert issue.path == ("nodes", "1", "inputs", "tok")
        assert "nodes.ask.outputs.tokens.in.extra" in issue.message
        assert "规则1" in issue.message  # §3.4 硬规则 1 = §4 规则 1 的深度半边

    def test_depth_beyond_leaf_field_rejected(self) -> None:
        defn = self._two_node_defn({"tok": {"ref": ["nodes", "ask", "outputs", "response", "extra"]}})
        assert _codes(check_refs(defn, _CTX)) == ["REF_DEPTH_EXCEEDED"]

    def test_wrong_key_within_declared_depth_is_existence(self) -> None:
        defn = self._two_node_defn({"tok": {"ref": ["nodes", "ask", "outputs", "tokens", "wrong"]}})
        assert _codes(check_refs(defn, _CTX)) == ["REF_NOT_FOUND"]

    def test_json_blackbox_subpath_rejected_for_ref_and_template(self) -> None:
        via_ref = _defn(
            nodes=[
                _http("fetch", inputs={"method": "POST"}),
                _py(
                    "read",
                    inputs={"data": {"ref": ["nodes", "fetch", "outputs", "response", "data"]}},
                    outputs=[FieldDef(key="step", type=FieldType.int)],
                    code='def main(data):\n    return {"step": 1}',
                ),
            ],
            edges=[_edge("fetch", "read"), _edge("read", "END")],
            outputs=[FieldDef(key="step", type=FieldType.int)],
        )
        issues = check_refs(via_ref, _CTX)
        assert _codes(issues) == ["JSON_BLACKBOX_PATH"]
        assert "nodes.fetch.outputs.response.data" in issues[0].message
        assert "规则5" in issues[0].message

        via_template = _defn(
            nodes=[
                _http("fetch", inputs={"method": "POST"}),
                _py(
                    "read",
                    inputs={"data": "${nodes.fetch.outputs.response.data}"},
                    outputs=[FieldDef(key="step", type=FieldType.int)],
                    code='def main(data):\n    return {"step": 1}',
                ),
            ],
            edges=[_edge("fetch", "read"), _edge("read", "END")],
            outputs=[FieldDef(key="step", type=FieldType.int)],
        )
        assert _codes(check_refs(via_template, _CTX)) == ["JSON_BLACKBOX_PATH"]

    def test_declared_object_fields_referenceable(self) -> None:
        declared = [
            FieldDef(key="payload", type=FieldType.object, fields=[FieldDef(key="data", type=FieldType.list)]),
        ]
        defn = _defn(
            nodes=[
                _py("extract", outputs=declared, code='def main():\n    return {"payload": {"data": []}}'),
                _py(
                    "read",
                    inputs={"items": {"ref": ["nodes", "extract", "outputs", "payload", "data"]}},
                    outputs=[FieldDef(key="step", type=FieldType.int)],
                    code='def main(items):\n    return {"step": len(items)}',
                ),
            ],
            edges=[_edge("extract", "read"), _edge("read", "END")],
            outputs=[FieldDef(key="step", type=FieldType.int)],
        )
        assert check_refs(defn, _CTX) == []


# ---------------------------------------------------------------------- 规则 3 类型矩阵


class TestRule3TypeMatrix:
    def test_matrix_shape_frozen(self) -> None:
        assert set(INPUT_PARAM_TYPES) == {"llm", "http", "react"}
        assert INPUT_PARAM_TYPES["llm"]["system_prompt"] == frozenset({FieldType.str})
        assert INPUT_PARAM_TYPES["llm"]["user_prompt"] == frozenset({FieldType.str})
        assert INPUT_PARAM_TYPES["llm"]["messages"] == frozenset({FieldType.list, FieldType.json})
        assert INPUT_PARAM_TYPES["http"]["url"] == frozenset({FieldType.str})
        assert INPUT_PARAM_TYPES["http"]["method"] == frozenset({FieldType.str})
        assert INPUT_PARAM_TYPES["http"]["headers"] == frozenset({FieldType.object, FieldType.json})
        assert INPUT_PARAM_TYPES["http"]["params"] == frozenset({FieldType.object, FieldType.json})
        assert INPUT_PARAM_TYPES["http"]["query"] == frozenset({FieldType.object, FieldType.json})
        assert INPUT_PARAM_TYPES["react"]["tools"] == frozenset({FieldType.list, FieldType.json})

    def test_int_widens_to_float_only(self) -> None:
        floats = frozenset({FieldType.float})
        assert _ref_type_compatible(floats, FieldType.int) is True
        assert _ref_type_compatible(floats, FieldType.float) is True
        assert _ref_type_compatible(floats, FieldType.str) is False
        assert _ref_type_compatible(frozenset({FieldType.str}), FieldType.json) is False
        assert _ref_type_compatible(frozenset({FieldType.str}), FieldType.str) is True
        assert _ref_type_compatible(frozenset({FieldType.object, FieldType.json}), FieldType.json) is True

    @staticmethod
    def _chain_defn(downstream: Node) -> WorkflowDefinition:
        return _defn(
            nodes=[_llm("ask", inputs={"user_prompt": "${input.query}"}), downstream],
            edges=[_edge("ask", downstream.key), _edge(downstream.key, "END")],
        )

    def test_str_ref_into_str_param_green(self) -> None:
        downstream = _llm("b", inputs={"user_prompt": {"ref": ["nodes", "ask", "outputs", "model"]}})
        assert check_refs(self._chain_defn(downstream), _CTX) == []

    def test_json_ref_into_str_param_rejected_with_template_hint(self) -> None:
        defn = _defn(
            nodes=[
                _llm("ask", inputs={"user_prompt": "${input.query}"}),
                _http("fetch", inputs={"method": "POST"}),
                _llm("b", inputs={"user_prompt": {"ref": ["nodes", "fetch", "outputs", "response"]}}),
            ],
            edges=[_edge("ask", "fetch"), _edge("fetch", "b"), _edge("b", "END")],
        )
        issues = check_refs(defn, _CTX)
        assert _codes(issues) == ["REF_TYPE_INCOMPATIBLE"]
        issue = issues[0]
        assert issue.path == ("nodes", "2", "inputs", "user_prompt")
        assert "b" in issue.message
        assert "规则2" in issue.message
        assert "${" in issue.message  # 提示改用模板 str 化

    def test_object_ref_into_params_green_and_str_rejected(self) -> None:
        obj_node = _py(
            "shape",
            outputs=[
                FieldDef(key="o", type=FieldType.object, fields=[FieldDef(key="a", type=FieldType.str)]),
            ],
            code='def main():\n    return {"o": {"a": "x"}}',
        )
        defn = _defn(
            nodes=[
                obj_node,
                _http("call", inputs={"method": "POST", "params": {"ref": ["nodes", "shape", "outputs", "o"]}}),
            ],
            edges=[_edge("shape", "call"), _edge("call", "END")],
        )
        assert check_refs(defn, _CTX) == []

        bad = _defn(
            nodes=[
                _llm("ask", inputs={"user_prompt": "${input.query}"}),
                _http("call", inputs={"method": "POST", "params": {"ref": ["nodes", "ask", "outputs", "model"]}}),
            ],
            edges=[_edge("ask", "call"), _edge("call", "END")],
        )
        assert _codes(check_refs(bad, _CTX)) == ["REF_TYPE_INCOMPATIBLE"]

    def test_list_ref_into_messages_green_and_str_rejected(self) -> None:
        react_upstream = Node(
            key="r1",
            type="react",
            inputs={"user_prompt": "hi", "tools": ["search_tool"]},
        )
        defn = _defn(
            nodes=[
                react_upstream,
                _llm("b", inputs={"messages": {"ref": ["nodes", "r1", "outputs", "messages"]}}),
            ],
            edges=[_edge("r1", "b"), _edge("b", "END")],
        )
        assert check_refs(defn, _CTX) == []

        bad = _defn(
            nodes=[
                _llm("ask", inputs={"user_prompt": "${input.query}"}),
                _llm("b", inputs={"messages": {"ref": ["nodes", "ask", "outputs", "model"]}}),
            ],
            edges=[_edge("ask", "b"), _edge("b", "END")],
        )
        assert _codes(check_refs(bad, _CTX)) == ["REF_TYPE_INCOMPATIBLE"]

    def test_int_ref_into_method_rejected(self) -> None:
        counter = _py(
            "count",
            outputs=[FieldDef(key="count", type=FieldType.int)],
            code='def main():\n    return {"count": 1}',
        )
        defn = _defn(
            nodes=[
                counter,
                _http("call", inputs={"method": {"ref": ["nodes", "count", "outputs", "count"]}}),
            ],
            edges=[_edge("count", "call"), _edge("call", "END")],
        )
        assert _codes(check_refs(defn, _CTX)) == ["REF_TYPE_INCOMPATIBLE"]

    def test_template_interpolation_is_never_type_checked(self) -> None:
        # 模板一律 str 化（§4.3），json 源经 ${} 插值进 user_prompt 合法
        defn = _defn(
            nodes=[
                _llm("ask", inputs={"user_prompt": "${input.query}"}),
                _http("fetch", inputs={"method": "POST"}),
                _llm("b", inputs={"user_prompt": "摘要：${nodes.fetch.outputs.response}"}),
            ],
            edges=[_edge("ask", "fetch"), _edge("fetch", "b"), _edge("b", "END")],
        )
        assert check_refs(defn, _CTX) == []

    def test_python_and_plugin_types_skip_param_type_checks(self) -> None:
        defn = _defn(
            nodes=[
                _http("fetch", inputs={"method": "POST"}),
                _py(
                    "read",
                    inputs={"raw": {"ref": ["nodes", "fetch", "outputs", "response"]}},
                    outputs=[FieldDef(key="step", type=FieldType.int)],
                    code='def main(raw):\n    return {"step": 1}',
                ),
                Node(
                    key="custom",
                    type="custom_tool",
                    inputs={"anything": {"ref": ["nodes", "fetch", "outputs", "response"]}},
                ),
            ],
            edges=[_edge("fetch", "read"), _edge("read", "custom"), _edge("custom", "END")],
            outputs=[FieldDef(key="step", type=FieldType.int)],
        )
        assert check_refs(defn, _CTX) == []


# ---------------------------------------------------------------------- 规则 4 拓扑


class TestRule4Topology:
    def test_upstream_ref_green(self) -> None:
        defn = _defn(
            nodes=[
                _llm("ask", inputs={"user_prompt": "${input.query}"}),
                _llm("polish", inputs={"user_prompt": {"ref": ["nodes", "ask", "outputs", "response"]}}),
            ],
            edges=[_edge("ask", "polish"), _edge("polish", "END")],
        )
        assert check_refs(defn, _CTX) == []

    def test_self_ref_requires_state_for_cross_round_accumulation(self) -> None:
        defn = _defn(
            nodes=[_llm("ask", inputs={"user_prompt": "${nodes.ask.outputs.response}"})],
            edges=[_edge("ask", "END")],
        )
        assert _codes(check_refs(defn, _CTX)) == ["REF_NOT_GUARANTEED"]

    def test_downstream_ref_rejected(self) -> None:
        defn = _defn(
            nodes=[
                _llm("ask", inputs={"user_prompt": {"ref": ["nodes", "polish", "outputs", "response"]}}),
                _llm("polish", inputs={"user_prompt": "${input.query}"}),
            ],
            edges=[_edge("ask", "polish"), _edge("polish", "END")],
        )
        issues = check_refs(defn, _CTX)
        assert _codes(issues) == ["REF_DOWNSTREAM"]
        issue = issues[0]
        assert issue.path == ("nodes", "0", "inputs", "user_prompt")
        assert "ask" in issue.message
        assert "nodes.polish.outputs.response" in issue.message
        assert "规则3" in issue.message

    def test_sibling_ref_rejected(self) -> None:
        defn = _defn(
            nodes=[
                _llm("fan", inputs={"user_prompt": "${input.query}"}),
                _llm("left", inputs={"user_prompt": "left"}),
                _llm("right", inputs={"user_prompt": {"ref": ["nodes", "left", "outputs", "response"]}}),
            ],
            edges=[_edge("fan", "left"), _edge("fan", "right"), _edge("left", "END"), _edge("right", "END")],
        )
        issues = check_refs(defn, _CTX)
        assert _codes(issues) == ["REF_SIBLING_INVISIBLE"]
        assert "right" in issues[0].message
        assert "nodes.left.outputs.response" in issues[0].message

    def test_condition_refs_follow_same_rules(self) -> None:
        green = _defn(
            nodes=[
                _llm("check", inputs={"user_prompt": "${input.query}"}),
                _llm("then", inputs={"user_prompt": "ok"}),
            ],
            edges=[
                _edge("check", "then", condition=_cond({"ref": ["nodes", "check", "outputs", "response"]})),
                _edge("then", "END"),
            ],
        )
        assert check_refs(green, _CTX) == []

        bad = _defn(
            nodes=[
                _llm("check", inputs={"user_prompt": "${input.query}"}),
                _llm("then", inputs={"user_prompt": "ok"}),
            ],
            edges=[
                _edge("check", "then", condition=_cond({"ref": ["nodes", "then", "outputs", "response"]})),
                _edge("then", "END"),
            ],
        )
        issues = check_refs(bad, _CTX)
        assert _codes(issues) == ["REF_DOWNSTREAM"]
        assert issues[0].path == ("edges", "0", "condition", "left")


# ------------------------------------------------- 规则 4(loop 作用域)/规则 6(while)


def _loop_defn(
    *,
    loop_config: dict[str, Any],
    body_inputs: dict[str, Any] | None = None,
    after_inputs: dict[str, Any] | None = None,
) -> WorkflowDefinition:
    return _defn(
        nodes=[
            _llm("fetch_items", inputs={"user_prompt": "${input.query}"}),
            Node(
                key="loop_alerts",
                type="loop",
                config=loop_config,
                outputs=[FieldDef(key="collected", type=FieldType.list)],
            ),
            _py(
                "m",
                inputs=body_inputs or {},
                outputs=[FieldDef(key="out", type=FieldType.str)],
                code='def main(arg):\n    return {"out": arg}',
            ),
            _py(
                "proj",
                inputs=after_inputs or {"collected": {"ref": ["nodes", "loop_alerts", "outputs", "collected"]}},
                outputs=[FieldDef(key="report", type=FieldType.json)],
                code='def main(collected):\n    return {"report": collected}',
            ),
        ],
        edges=[_edge("fetch_items", "loop_alerts"), _edge("loop_alerts", "proj"), _edge("proj", "END")],
        outputs=[FieldDef(key="report", type=FieldType.json)],
    )


class TestLoopScopeAndWhile:
    def test_body_refs_entry_and_iteration_sys_green(self) -> None:
        defn = _loop_defn(
            loop_config={"items": ["a", "b"], "body": ["m"]},
            body_inputs={
                "arg": {"ref": ["sys", "iteration_item"]},
            },
        )
        assert check_refs(defn, _CTX) == []

    def test_body_output_referenced_outside_rejected(self) -> None:
        defn = _loop_defn(
            loop_config={"items": ["a", "b"], "body": ["m"]},
            after_inputs={"collected": {"ref": ["nodes", "m", "outputs", "out"]}},
        )
        issues = check_refs(defn, _CTX)
        assert _codes(issues) == ["REF_LOOP_SCOPE"]
        issue = issues[0]
        assert "nodes.m.outputs.out" in issue.message
        assert "规则4" in issue.message
        assert issue.path == ("nodes", "3", "inputs", "collected")

    def test_iteration_sys_keys_scoped_to_body(self) -> None:
        defn = _loop_defn(
            loop_config={"items": ["a", "b"], "body": ["m"]},
            after_inputs={"collected": {"ref": ["sys", "iteration_item"]}},
        )
        assert _codes(check_refs(defn, _CTX)) == ["REF_LOOP_SCOPE"]

    def test_collected_visible_after_loop_green(self) -> None:
        defn = _loop_defn(loop_config={"items": ["a", "b"], "body": ["m"]})
        assert check_refs(defn, _CTX) == []

    def test_while_requires_max_iterations(self) -> None:
        while_cond = {"op": "eq", "left": {"ref": ["nodes", "m", "outputs", "out"]}, "right": "stop"}
        missing = _loop_defn(loop_config={"while": while_cond, "body": ["m"]})
        issues = check_refs(missing, _CTX)
        assert _codes(issues) == ["WHILE_MAX_ITERATIONS_REQUIRED"]
        assert "loop_alerts" in issues[0].message
        assert "规则6" in issues[0].message

        configured = _loop_defn(loop_config={"while": while_cond, "body": ["m"], "max_iterations": 5})
        assert check_refs(configured, _CTX) == []

    def test_foreach_without_max_iterations_green(self) -> None:
        defn = _loop_defn(loop_config={"items": [1, 2, 3], "body": ["m"]})
        assert check_refs(defn, _CTX) == []

    def test_loop_items_value_syntax_checked(self) -> None:
        declared = [
            FieldDef(key="payload", type=FieldType.object, fields=[FieldDef(key="data", type=FieldType.list)]),
        ]
        green = _defn(
            nodes=[
                _py("get", outputs=declared, code='def main():\n    return {"payload": {"data": [1, 2]}}'),
                Node(
                    key="loop_alerts",
                    type="loop",
                    config={"items": {"ref": ["nodes", "get", "outputs", "payload", "data"]}, "body": ["body_step"]},
                    outputs=[FieldDef(key="collected", type=FieldType.list)],
                ),
            ],
            edges=[_edge("get", "loop_alerts"), _edge("loop_alerts", "END")],
            outputs=[FieldDef(key="collected", type=FieldType.list)],
        )
        green.nodes.append(_py("body_step"))
        assert check_refs(green, _CTX) == []

        blackbox = _defn(
            nodes=[
                _http("fetch", inputs={"method": "POST"}),
                Node(
                    key="loop_alerts",
                    type="loop",
                    config={
                        "items": {"ref": ["nodes", "fetch", "outputs", "response", "data"]},
                        "body": ["body_step"],
                    },
                    outputs=[FieldDef(key="collected", type=FieldType.list)],
                ),
            ],
            edges=[_edge("fetch", "loop_alerts"), _edge("loop_alerts", "END")],
            outputs=[FieldDef(key="collected", type=FieldType.list)],
        )
        blackbox.nodes.append(_py("body_step"))
        issues = check_refs(blackbox, _CTX)
        assert _codes(issues) == ["JSON_BLACKBOX_PATH"]
        assert issues[0].path == ("nodes", "1", "config", "items")


# ------------------------------------------------- check_before_first 作用域（V-09）


class TestCheckBeforeFirstScope:
    """§5.3: with ``check_before_first`` the pre-body evaluation sees no body products."""

    def test_exit_when_referencing_a_body_output_rejected(self) -> None:
        defn = _loop_defn(
            loop_config={
                "items": ["a"],
                "body": ["m"],
                "check_before_first": True,
                "exit_when": {"op": "eq", "left": {"ref": ["nodes", "m", "outputs", "out"]}, "right": "stop"},
            },
        )
        issues = check_refs(defn, _CTX)
        assert _codes(issues) == ["CHECK_BEFORE_FIRST_SCOPE"]
        assert "规则4" in issues[0].message
        assert issues[0].path == ("nodes", "1", "config", "exit_when", "left")

    def test_while_referencing_a_body_output_rejected(self) -> None:
        defn = _loop_defn(
            loop_config={
                "while": {"op": "eq", "left": {"ref": ["nodes", "m", "outputs", "out"]}, "right": "go"},
                "body": ["m"],
                "max_iterations": 3,
                "check_before_first": True,
            },
        )
        issues = check_refs(defn, _CTX)
        assert _codes(issues) == ["CHECK_BEFORE_FIRST_SCOPE"]
        assert _first(issues, "CHECK_BEFORE_FIRST_SCOPE").path == ("nodes", "1", "config", "while", "left")

    def test_iteration_sys_keys_rejected_before_the_first_round(self) -> None:
        defn = _loop_defn(
            loop_config={
                "items": ["a"],
                "body": ["m"],
                "check_before_first": True,
                "exit_when": {"op": "gt", "left": {"ref": ["sys", "iteration_index"]}, "right": 3},
            },
        )
        issues = check_refs(defn, _CTX)
        assert _codes(issues) == ["CHECK_BEFORE_FIRST_SCOPE"]

    def test_refs_outside_the_body_stay_green(self) -> None:
        defn = _loop_defn(
            loop_config={
                "items": ["a"],
                "body": ["m"],
                "check_before_first": True,
                "exit_when": {"op": "eq", "left": {"ref": ["input", "query"]}, "right": "stop"},
            },
        )
        assert check_refs(defn, _CTX) == []

    def test_body_inputs_keep_the_iteration_sys_keys(self) -> None:
        """The restriction is on the loop's own pre-body condition, not on body members."""
        defn = _loop_defn(
            loop_config={
                "items": ["a"],
                "body": ["m"],
                "check_before_first": True,
                "exit_when": {"op": "eq", "left": {"ref": ["input", "query"]}, "right": "stop"},
            },
            body_inputs={"arg": {"ref": ["sys", "iteration_item"]}},
        )
        assert check_refs(defn, _CTX) == []

    def test_without_check_before_first_the_do_while_allowance_holds(self) -> None:
        defn = _loop_defn(
            loop_config={
                "items": ["a"],
                "body": ["m"],
                "exit_when": {"op": "eq", "left": {"ref": ["nodes", "m", "outputs", "out"]}, "right": "stop"},
            },
        )
        assert check_refs(defn, _CTX) == []


# ---------------------------------------------------------------------- 规则 7 同一管线


class TestRule7SharedPipeline:
    def test_escaped_placeholder_is_not_a_ref(self) -> None:
        defn = _defn(
            nodes=[_llm("ask", inputs={"user_prompt": "literal $${input.missing} stays"})],
            edges=[_edge("ask", "END")],
        )
        assert check_refs(defn, _CTX) == []

    def test_template_miss_reports_ref_not_found(self) -> None:
        defn = _defn(
            nodes=[_llm("ask", inputs={"system_prompt": "sys", "user_prompt": "${nodes.ghost.outputs.response}"})],
            edges=[_edge("ask", "END")],
        )
        issues = check_refs(defn, _CTX)
        assert _codes(issues) == ["REF_NOT_FOUND"]
        assert issues[0].path == ("nodes", "0", "inputs", "user_prompt")


# ---------------------------------------------------------------------- 规则 8 dispatch 环


def _cycle_defn(*, w1_inputs: dict[str, Any], fin_inputs: dict[str, Any]) -> WorkflowDefinition:
    return _defn(
        nodes=[
            _llm("prep", inputs={"user_prompt": "${input.query}"}),
            _py("w1", inputs=w1_inputs, outputs=[FieldDef(key="step", type=FieldType.str)], code=_MAIN_ARG),
            _py(
                "w2",
                inputs={"arg": {"ref": ["nodes", "w1", "outputs", "step"]}},
                outputs=[FieldDef(key="step", type=FieldType.str)],
                code=_MAIN_ARG,
            ),
            _py(
                "fin",
                inputs=fin_inputs,
                outputs=[FieldDef(key="report", type=FieldType.str)],
                code='def main(arg):\n    return {"report": arg}',
            ),
        ],
        edges=[
            _edge("prep", "w1"),
            _edge("w1", "w2"),
            _edge("w2", "w1", condition=_cond({"ref": ["state", "cursor"]}, "loop"), label="again"),
            _edge("w2", "fin", condition=_cond({"ref": ["state", "cursor"]}, "done"), label="exit"),
            _edge("fin", "END"),
        ],
        outputs=[FieldDef(key="report", type=FieldType.str)],
        state={"cursor": StateVar(type=FieldType.str, default="loop")},
    )


class TestRule8DispatchCycle:
    def test_same_round_upstream_and_state_refs_green(self) -> None:
        defn = _cycle_defn(w1_inputs={}, fin_inputs={"arg": {"ref": ["nodes", "w2", "outputs", "step"]}})
        assert check_refs(defn, _CTX) == []

    def test_intra_cycle_later_member_rejected_as_downstream(self) -> None:
        # CONTRACT V-22 ①：环内引用单轮展开序在后的成员 → REF_DOWNSTREAM
        defn = _cycle_defn(
            w1_inputs={"arg": {"ref": ["nodes", "w2", "outputs", "step"]}},
            fin_inputs={"arg": {"ref": ["nodes", "w2", "outputs", "step"]}},
        )
        issues = check_refs(defn, _CTX)
        assert _codes(issues) == ["REF_DOWNSTREAM"]
        issue = issues[0]
        assert "w1" in issue.message
        assert "nodes.w2.outputs.step" in issue.message
        assert "规则8" in issue.message

    def test_outside_cycle_non_exit_member_invisible(self) -> None:
        defn = _cycle_defn(w1_inputs={}, fin_inputs={"arg": {"ref": ["nodes", "w1", "outputs", "step"]}})
        issues = check_refs(defn, _CTX)
        assert _codes(issues) == ["CYCLE_MEMBER_INVISIBLE"]
        issue = issues[0]
        assert "nodes.w1.outputs.step" in issue.message
        assert "规则8" in issue.message


# ---------------------------------------------------------------- V-23 同名投影 + 未知 inputs 键


class TestEffectiveOutputs:
    def test_empty_declared_falls_back_to_defaults(self) -> None:
        llm = _llm("ask")
        assert [f.key for f in effective_outputs(llm)] == ["response", "model", "tokens"]

        http = _http("fetch")
        assert [f.key for f in effective_outputs(http)] == ["status_code", "url", "response"]

    def test_non_empty_declared_replaces_defaults(self) -> None:
        llm = _llm("ask", outputs=[FieldDef(key="summary", type=FieldType.str)])
        assert [f.key for f in effective_outputs(llm)] == ["summary"]

    def test_unknown_plugin_type_has_no_default(self) -> None:
        plugin = Node(key="custom", type="custom_tool")
        assert effective_outputs(plugin) == []

    def test_default_table_does_not_drift_from_node_modules(self) -> None:
        """Default contracts live in two copies because validation must not import nodes/*.

        CONTRACT §3 的依赖图没有 validation → nodes/* 这条边，所以本用例是那两份
        副本的唯一防漂移闸门：任一侧改了默认 outputs 契约而另一侧没跟上，保存期
        校验就会与运行期真实写入的通道不一致。
        """
        for node_type, module_defaults in (
            ("llm", LLM_DEFAULT_OUTPUTS),
            ("http", HTTP_DEFAULT_OUTPUTS),
            ("react", REACT_DEFAULT_OUTPUTS),
        ):
            assert [field.model_dump() for field in DEFAULT_NODE_OUTPUTS[node_type]] == [
                field.model_dump() for field in module_defaults
            ], node_type


class TestChatOutputProjection:
    @staticmethod
    def _run(defn: WorkflowDefinition) -> list[ValidationIssue]:
        return [
            i
            for i in check_contracts(defn.model_copy(update={"kind": "chat"}), _CTX)
            if i.code == "OUTPUT_KEY_UNPROJECTED"
        ]

    def test_unique_hit_via_default_contract_green(self) -> None:
        defn = _defn(
            nodes=[_llm("greet", inputs={"user_prompt": "${input.query}"})],
            edges=[_edge("greet", "END")],
        )
        assert self._run(defn) == []

    def test_zero_hit_rejected(self) -> None:
        defn = _defn(
            nodes=[_llm("greet", inputs={"user_prompt": "${input.query}"})],
            edges=[_edge("greet", "END")],
            outputs=[FieldDef(key="answer", type=FieldType.str)],
        )
        issues = self._run(defn)
        assert len(issues) == 1
        assert "answer" in issues[0].message
        assert "greet" in issues[0].message
        assert issues[0].path == ("outputs", "0")

    def test_multi_hit_rejected(self) -> None:
        # condition_branch 旧形态：notify/http 与 summarize/llm 两个终节点的
        # 默认契约同名 response → 多命中
        defn = _defn(
            nodes=[
                _llm("check", inputs={"user_prompt": "${input.query}"}),
                _http("notify", inputs={"method": "POST"}),
                _llm("summarize", inputs={"user_prompt": "${input.query}"}),
            ],
            edges=[
                _edge(
                    "check", "notify", condition=_cond({"ref": ["nodes", "check", "outputs", "response"]}), label="ok"
                ),
                _edge(
                    "check",
                    "summarize",
                    condition=_cond({"ref": ["nodes", "check", "outputs", "response"]}, "NEED_REVIEW"),
                    label="review",
                ),
                _edge("notify", "END"),
                _edge("summarize", "END"),
            ],
            outputs=[FieldDef(key="response", type=FieldType.json, required=False)],
        )
        issues = self._run(defn)
        assert len(issues) == 1
        message = issues[0].message
        assert "response" in message
        assert "notify" in message
        assert "summarize" in message

    def test_declared_outputs_replace_defaults_in_projection(self) -> None:
        defn = _defn(
            nodes=[
                _llm(
                    "greet",
                    inputs={"user_prompt": "${input.query}"},
                    outputs=[FieldDef(key="summary", type=FieldType.str)],
                )
            ],
            edges=[_edge("greet", "END")],
            outputs=[FieldDef(key="response", type=FieldType.str)],
        )
        issues = self._run(defn)
        assert len(issues) == 1
        assert "response" in issues[0].message

    def test_node_with_out_edge_is_not_terminal(self) -> None:
        defn = _defn(
            nodes=[
                _llm("ask", inputs={"user_prompt": "${input.query}"}),
                _llm("polish", inputs={"user_prompt": {"ref": ["nodes", "ask", "outputs", "response"]}}),
            ],
            edges=[_edge("ask", "polish"), _edge("polish", "END")],
        )
        # response 只可能命中终节点 polish（ask 有出边），唯一命中
        assert self._run(defn) == []


class TestNodeInputsUnknownKey:
    @staticmethod
    def _run(defn: WorkflowDefinition) -> list[ValidationIssue]:
        return [i for i in check_contracts(defn, _CTX) if i.code == "NODE_INPUTS_UNKNOWN_KEY"]

    def test_llm_known_keys_green_unknown_rejected(self) -> None:
        green = _defn(
            nodes=[
                _llm(
                    "ask",
                    inputs={"system_prompt": "s", "user_prompt": "u", "messages": [{"role": "user", "content": "hi"}]},
                ),
            ],
            edges=[_edge("ask", "END")],
        )
        assert self._run(green) == []

        bad = _defn(
            nodes=[_llm("ask", inputs={"user_prompt": "u", "oops": "x"})],
            edges=[_edge("ask", "END")],
        )
        issues = self._run(bad)
        assert len(issues) == 1
        assert issues[0].path == ("nodes", "0", "inputs", "oops")
        assert "ask" in issues[0].message

    def test_http_known_keys_green_unknown_rejected(self) -> None:
        green = _defn(
            nodes=[
                _http(
                    "call",
                    inputs={
                        "url": "https://example.com",
                        "method": "POST",
                        "headers": {"x-a": "1"},
                        "body": {"k": "v"},
                        "params": {"p": "1"},
                        "query": {"q": "2"},
                    },
                ),
            ],
            edges=[_edge("call", "END")],
        )
        assert self._run(green) == []

        bad = _defn(
            nodes=[_http("call", inputs={"method": "POST", "oops": 1})],
            edges=[_edge("call", "END")],
        )
        assert len(self._run(bad)) == 1

    def test_react_llm_set_plus_tools(self) -> None:
        green = _defn(
            nodes=[
                Node(
                    key="r1",
                    type="react",
                    inputs={
                        "system_prompt": "s",
                        "user_prompt": "u",
                        "messages": [{"role": "user", "content": "hi"}],
                        "tools": ["search_tool"],
                    },
                ),
            ],
            edges=[_edge("r1", "END")],
        )
        assert self._run(green) == []

        bad = _defn(
            nodes=[Node(key="r1", type="react", inputs={"user_prompt": "u", "tools": ["t"], "oops": 1})],
            edges=[_edge("r1", "END")],
        )
        assert len(self._run(bad)) == 1

    def test_open_inputs_and_subworkflow_mapping_admission_use_current_descriptors(self) -> None:
        defn = _defn(
            nodes=[
                _py(
                    "free",
                    inputs={"anything": "x", "more": {"ref": ["nodes", "free", "outputs", "step"]}},
                    outputs=[FieldDef(key="step", type=FieldType.int)],
                    code='def main(anything, more):\n    return {"step": 1}',
                ),
                Node(key="loopy", type="loop", inputs={"whatever": 1}, config={"items": [1], "body": ["loopy"]}),
                Node(key="sub", type="subworkflow", inputs={"mapping": "x"}),
                Node(key="custom", type="custom_tool", inputs={"whatever": "y"}),
            ],
            edges=[_edge("free", "loopy"), _edge("loopy", "sub"), _edge("sub", "custom"), _edge("custom", "END")],
            outputs=[FieldDef(key="step", type=FieldType.int)],
        )
        assert [
            (i.code, i.path) for i in check_contracts(defn, ValidationContext()) if i.code == "NODE_INPUTS_UNKNOWN_KEY"
        ] == [("NODE_INPUTS_UNKNOWN_KEY", ("nodes", "2", "inputs", "mapping"))]


# ------------------------------------------------- 畸形引用形状（规则1 边界）


class TestMalformedRefShapes:
    """Short / unknown-root paths are reported as REF_* rather than crashing.

    运行期 InvalidRefError 只兜真正非法的 ``{ref}`` 形状（§4.3）；这些形状是
    合法的 list[str]，保存期必须给出可定位的报错，否则错误会推迟到执行期。
    """

    @staticmethod
    def _one(value: Any) -> ValidationIssue:
        defn = _defn(
            nodes=[_llm("ask", inputs={"user_prompt": value})],
            edges=[_edge("ask", "END")],
        )
        issues = check_refs(defn, _CTX)
        assert len(issues) == 1, _codes(issues)
        return issues[0]

    def test_unknown_root_rejected(self) -> None:
        issue = self._one("${nope.value}")
        assert issue.code == "REF_NOT_FOUND"
        assert "引用根非法" in issue.message

    def test_bare_input_root_needs_a_key(self) -> None:
        issue = self._one("${input}")
        assert issue.code == "REF_NOT_FOUND"
        assert "路径不完整" in issue.message

    def test_state_ref_is_exactly_one_level(self) -> None:
        issue = self._one({"ref": ["state", "cursor", "page"]})
        assert issue.code == "REF_DEPTH_EXCEEDED"
        assert "state.<var>" in issue.message

    def test_sys_ref_is_exactly_one_level(self) -> None:
        issue = self._one({"ref": ["sys", "trace_id", "raw"]})
        assert issue.code == "REF_DEPTH_EXCEEDED"
        assert issue.path == ("nodes", "0", "inputs", "user_prompt")

    def test_nodes_ref_needs_key_and_channel(self) -> None:
        issue = self._one({"ref": ["nodes", "ask"]})
        assert issue.code == "REF_NOT_FOUND"
        assert "路径不完整" in issue.message

    def test_nodes_third_segment_must_be_outputs_or_meta(self) -> None:
        issue = self._one({"ref": ["nodes", "ask", "result", "x"]})
        assert issue.code == "REF_NOT_FOUND"
        assert "outputs|meta" in issue.message

    def test_meta_subpath_is_not_existence_checked(self) -> None:
        """Meta is a node-private free-form dict (VarPool.set_meta accepts any key)."""
        defn = _defn(
            nodes=[
                _llm("ask", inputs={"user_prompt": "${input.query}"}),
                _llm("tail", inputs={"user_prompt": {"ref": ["nodes", "ask", "meta", "whatever", "deep"]}}),
            ],
            edges=[_edge("ask", "tail"), _edge("tail", "END")],
        )
        assert check_refs(defn, _CTX) == []


def test_fix01_exclusive_merge_rejects_optional_predecessor_output() -> None:
    """Optional branch values become readable only after a proven AND join."""
    defn = _defn(
        [_py("choose"), _py("left"), _py("right"), _py("finish", {"arg": {"ref": ["nodes", "left", "outputs"]}})],
        [
            _edge("choose", "left", _cond(True)),
            _edge("choose", "right", _cond(False)),
            _edge("left", "finish"),
            _edge("right", "finish"),
        ],
    )
    issues = check_refs(defn, _CTX)
    assert [(issue.code, issue.path) for issue in issues] == [("REF_NOT_GUARANTEED", ("nodes", "3", "inputs", "arg"))]
    defn.edges[:2] = [_edge("choose", "left"), _edge("choose", "right")]
    assert check_refs(defn, _CTX) == []


def test_fix01_cycle_refs_follow_entry_point_not_node_order() -> None:
    """Same-round visibility follows the semantic entry when declarations move."""
    defn = _defn(
        [_py("b", {"arg": {"ref": ["nodes", "a", "outputs"]}}), _py("a")],
        [_edge("a", "b"), _edge("b", "a", _cond(True)), _edge("b", "END", _cond(False))],
        entry_point="a",
    )
    assert check_refs(defn, _CTX) == []
    defn.nodes[1].inputs = {"arg": {"ref": ["nodes", "b", "outputs"]}}
    assert [issue.code for issue in check_refs(defn, _CTX)] == ["REF_DOWNSTREAM"]


def test_fix01_parallel_siblings_inside_cycle_remain_invisible() -> None:
    """A deterministic round does not order two concurrently activated arms."""
    defn = _defn(
        [_py("a"), _py("left"), _py("right", {"arg": {"ref": ["nodes", "left", "outputs"]}}), _py("join")],
        [
            _edge("a", "left"),
            _edge("a", "right"),
            _edge("left", "join"),
            _edge("right", "join"),
            _edge("join", "a", _cond(True)),
            _edge("join", "END", _cond(False)),
        ],
    )
    assert [issue.code for issue in check_refs(defn, _CTX)] == ["REF_SIBLING_INVISIBLE"]


def test_fix01_an_exit_role_does_not_guarantee_that_exit_executed() -> None:
    """A different selected cycle exit cannot make an unexecuted exit readable."""
    defn = _defn(
        [_py("a"), _py("left"), _py("right"), _py("finish", {"arg": {"ref": ["nodes", "left", "outputs"]}})],
        [
            _edge("a", "left", _cond(True)),
            _edge("a", "right", _cond(False)),
            _edge("left", "a", _cond(True)),
            _edge("left", "finish", _cond(False)),
            _edge("right", "a", _cond(True)),
            _edge("right", "finish", _cond(False)),
        ],
    )
    assert [issue.code for issue in check_refs(defn, _CTX)] == ["REF_NOT_GUARANTEED"]


def test_fix01_unactivated_split_cannot_make_its_sibling_output_readable() -> None:
    """Entering one arm does not produce outputs from its unreachable sibling."""
    defn = _defn(
        [_py("a"), _py("left"), _py("right"), _py("join", {"arg": {"ref": ["nodes", "right", "outputs"]}})],
        [_edge("a", "left"), _edge("a", "right"), _edge("left", "join"), _edge("right", "join")],
        entry_point="left",
    )
    issues = check_refs(defn, _CTX)
    assert [(issue.code, issue.path) for issue in issues] == [("REF_NOT_GUARANTEED", ("nodes", "3", "inputs", "arg"))]


# Fix-01 Task 10: location-preserving syntax and evaluation-phase contracts.
_BAD_REFS = [
    {"ref": []},
    {"ref": "input.query"},
    {"ref": ["input", ""]},
    {"ref": ["input", 1]},
    "secret-marker ${input..query}",
]
_VALUE_SITES = [
    ("input", ("nodes", "0", "inputs", "value")),
    ("body", ("nodes", "0", "inputs", "body", "payload", "0", "value")),
    ("prompt", ("nodes", "0", "inputs", "user_prompt")),
    ("messages", ("nodes", "0", "inputs", "messages", "0", "content")),
    ("left", ("edges", "0", "condition", "left")),
    ("right", ("edges", "0", "condition", "right")),
    ("items", ("nodes", "0", "config", "items")),
    ("while", ("nodes", "0", "config", "while", "left")),
    ("exit_when", ("nodes", "0", "config", "exit_when", "right")),
    ("mapping", ("nodes", "0", "config", "inputs_mapping", "payload", "0")),
]


def _value_site_definition(site: str, value: Any) -> WorkflowDefinition:
    register_semantic_plugins("unknown_plugin")
    node = Node(key="a", type="unknown_plugin", outputs=[FieldDef(key="response")])
    end = _llm("end")
    edges = [_edge("a", "end")]
    nodes = [node, end]
    if site == "input":
        node.inputs = {"value": value}
    elif site == "body":
        node.type = "http"
        node.inputs = {"url": "https://example.test", "body": {"payload": [{"value": value}]}}
    elif site in {"prompt", "messages"}:
        node.type = "llm"
        node.outputs = []
        node.inputs = (
            {"user_prompt": value} if site == "prompt" else {"messages": [{"role": "user", "content": value}]}
        )
    elif site in {"left", "right"}:
        edges = [_edge("a", "end", _cond(value, "x") if site == "left" else _cond("x", value))]
    elif site == "mapping":
        node.type = "subworkflow"
        node.config = {"workflow_id": "child", "version": 1, "inputs_mapping": {"payload": [value]}}
    else:
        node.type = "loop"
        node.config = {"body": ["body"], "max_iterations": 2}
        nodes.append(_llm("body"))
        if site == "items":
            node.config["items"] = value
        elif site == "while":
            node.config["while"] = {"op": "eq", "left": value, "right": "x"}
        else:
            node.config.update(items=[1], exit_when={"op": "eq", "left": "x", "right": value})
    definition = _defn(nodes, edges)
    bind_result(definition, source="end", bindings={"response": {"ref": ["nodes", "end", "outputs", "response"]}})
    return definition


@pytest.mark.parametrize(("site", "path"), _VALUE_SITES)
@pytest.mark.parametrize("bad", _BAD_REFS)
def test_fix01_invalid_ref_reports_exact_value_site(site: str, path: tuple[str, ...], bad: Any) -> None:
    """Aggregate malformed references at their actual leaves without leaking input values."""
    register_semantic_plugins("unknown_plugin")
    from_report = validate_definition(
        _value_site_definition(site, bad), facts(mapping_child()) if site == "mapping" else _CTX
    )
    issues = [item for item in from_report.issues if item.code == "REF_INVALID"]
    assert len(issues) == 1
    assert issues[0].path == path
    assert "a" in issues[0].message and "规则" in issues[0].message
    assert "/".join(path) in issues[0].message
    assert "secret-marker" not in str(from_report.to_http_422())


@pytest.mark.parametrize(("site", "path"), _VALUE_SITES)
@pytest.mark.parametrize("value", [{"ref": "literal", "other": 1}, "$${input..query}", {"ref": ["input", "query"]}])
def test_fix01_valid_value_site_counterparts(site: str, path: tuple[str, ...], value: Any) -> None:
    """Preserve reference and escaped/business literal semantics at the same locations."""
    assert check_refs(_value_site_definition(site, value), facts(mapping_child()) if site == "mapping" else _CTX) == []


def test_fix01_invalid_siblings_aggregate_without_losing_valid_missing_ref() -> None:
    """Continue checking siblings after each malformed reference."""
    defn = _value_site_definition("input", [{"ref": []}, {"ref": "secret-marker"}, "${input.missing}"])
    issues = check_refs(defn, _CTX)
    assert [(i.code, i.path) for i in issues] == [
        ("REF_INVALID", ("nodes", "0", "inputs", "value", "0")),
        ("REF_INVALID", ("nodes", "0", "inputs", "value", "1")),
        ("REF_NOT_FOUND", ("nodes", "0", "inputs", "value", "2")),
    ]
    assert "secret-marker" not in str(issues)


@pytest.mark.parametrize("section", ["outputs", "meta"])
@pytest.mark.parametrize("cycle", [False, True])
def test_fix01_self_reference_depends_on_evaluation_phase(section: str, cycle: bool) -> None:
    """Allow current outputs only after execution, including within ordinary cycles."""
    ref = {"ref": ["nodes", "a", section, "response"]}
    a, b = _llm("a"), _llm("b")
    edges = [_edge("a", "b", _cond(ref))]
    if cycle:
        edges += [_edge("b", "a", _cond(True)), _edge("b", "END", _cond(False))]
    defn = _defn([a, b], edges)
    assert check_refs(defn, _CTX) == []
    a.inputs["user_prompt"] = ref
    issues = check_refs(defn, _CTX)
    assert _codes(issues) == ["REF_NOT_GUARANTEED"]
    assert issues[0].path == ("nodes", "0", "inputs", "user_prompt")


def _phase_loop() -> WorkflowDefinition:
    loop = Node(key="loop", type="loop", config={"items": [1], "body": ["finish", "left", "choose", "right"]})
    return _defn(
        [_llm("before"), loop, _llm("choose"), _llm("left"), _llm("right"), _llm("finish"), _llm("end")],
        [
            _edge("before", "loop"),
            _edge("loop", "end"),
            _edge("choose", "left", _cond(True)),
            _edge("choose", "right", _cond(False)),
            _edge("left", "finish"),
            _edge("right", "finish"),
        ],
    )


@pytest.mark.parametrize("target", ["choose", "finish", "before", "left", "right", "loop", "index", "item"])
@pytest.mark.parametrize("precheck", [False, True])
@pytest.mark.parametrize("condition_key", ["exit_when", "while"])
def test_fix01_loop_boundary_only_reads_guaranteed_current_products(
    target: str,
    precheck: bool,
    condition_key: str,
) -> None:
    """Distinguish external precheck scope from guaranteed completed-body products."""
    defn = _phase_loop()
    cursor = target in {"index", "item"}
    ref = (
        ["sys", f"iteration_{target}"]
        if cursor
        else ["nodes", target, "outputs", "collected" if target == "loop" else "response"]
    )
    config = defn.nodes[1].config
    config.update(check_before_first=precheck, max_iterations=2)
    config[condition_key] = {"op": "truthy", "left": {"ref": ref}}
    if condition_key == "while":
        del config["items"]
    issues = check_refs(defn, _CTX)
    expected = []
    if precheck and (cursor or target in {"choose", "finish", "left", "right"}):
        expected = ["CHECK_BEFORE_FIRST_SCOPE"]
    elif target in {"left", "right", "loop"}:
        expected = ["REF_NOT_GUARANTEED"]
    assert _codes(issues) == expected


def test_fix01_body_cannot_read_owning_loop_completed_output() -> None:
    """Keep unfinished loop collected outputs unavailable to its body."""
    defn = _phase_loop()
    defn.nodes[2].inputs["user_prompt"] = "${nodes.loop.outputs.collected}"
    assert _codes(check_refs(defn, _CTX)) == ["REF_NOT_GUARANTEED"]


def test_fix01_nested_ref_type_applies_to_leaf_not_container_parameter() -> None:
    """Avoid comparing nested leaf types against the enclosing HTTP body parameter."""
    defn = _defn([_http("a", {"body": {"message": {"ref": ["input", "query"]}}})], [])
    assert check_refs(defn, _CTX) == []

"""Unit tests for app/workflow/conditions.py (spec-p2 TC-P2-05, CONTRACT §4.4).

Covers every ConditionTree operator with resolved operands, the frozen
comparison rules (float coercion / contains typing / in-list rule), the
dual-layer unary guard (pydantic at parse time, InvalidRefError at runtime)
and save-time constant folding. Zero network / zero LLM / zero external
services.
"""

import pytest
from pydantic import ValidationError

from app.workflow.conditions import evaluate_condition, evaluate_condition_static
from app.workflow.dsl import ConditionOp, ConditionTree
from app.workflow.models import InvalidRefError, MissingRefError
from app.workflow.var_pool import VarPool

pytestmark = pytest.mark.unit


def _pool() -> VarPool:
    return VarPool(
        {
            "sys": {"run_id": "rn-1"},
            "input": {
                "status": "OK",
                "number_text": "42",
                "count": 3,
                "text": "hello world",
                "tags": ["a", "b"],
                "obj": {"k": "v"},
                "empty": "",
                "none": None,
                "blank_list": [],
                "flag": True,
                "zero": 0,
            },
        }
    )


def _cond(op: str, left: object, right: object = None) -> ConditionTree:
    return ConditionTree.model_validate({"op": op, "left": left, "right": right})


class TestBinaryOperators:
    def test_eq_and_ne_compare_directly(self) -> None:
        pool = _pool()
        ref = {"ref": ["input", "status"]}
        assert evaluate_condition(_cond("eq", ref, "OK"), pool) is True
        assert evaluate_condition(_cond("ne", ref, "OK"), pool) is False
        assert evaluate_condition(_cond("ne", ref, "KO"), pool) is True

    def test_eq_does_not_coerce_types(self) -> None:
        assert (
            evaluate_condition(_cond("eq", {"ref": ["input", "number_text"]}, 42), _pool())
            is False
        )

    @pytest.mark.parametrize(
        ("op", "expected"),
        [("gt", False), ("ge", False), ("lt", True), ("le", True)],
    )
    def test_ordering_ops_coerce_both_sides_to_float(
        self, op: str, expected: bool
    ) -> None:
        result = evaluate_condition(
            _cond(op, {"ref": ["input", "count"]}, "5"), _pool()
        )
        assert result is expected

    def test_ordering_coercion_failure_raises_invalid_ref(self) -> None:
        with pytest.raises(InvalidRefError):
            evaluate_condition(
                _cond("gt", {"ref": ["input", "status"]}, 1), _pool()
            )

    def test_contains_on_string_needs_string_right(self) -> None:
        pool = _pool()
        left = {"ref": ["input", "text"]}
        assert evaluate_condition(_cond("contains", left, "hello"), pool) is True
        assert evaluate_condition(_cond("not_contains", left, "hello"), pool) is False
        with pytest.raises(InvalidRefError):
            evaluate_condition(_cond("contains", left, 1), pool)

    def test_contains_on_list_and_dict_is_membership(self) -> None:
        pool = _pool()
        assert (
            evaluate_condition(_cond("contains", {"ref": ["input", "tags"]}, "a"), pool)
            is True
        )
        assert (
            evaluate_condition(_cond("contains", {"ref": ["input", "tags"]}, "z"), pool)
            is False
        )
        assert (
            evaluate_condition(_cond("contains", {"ref": ["input", "obj"]}, "k"), pool)
            is True
        )

    def test_contains_on_scalar_left_raises_invalid_ref(self) -> None:
        with pytest.raises(InvalidRefError):
            evaluate_condition(
                _cond("contains", {"ref": ["input", "count"]}, 1), _pool()
            )

    def test_in_ops_need_list_right(self) -> None:
        pool = _pool()
        right = {"ref": ["input", "tags"]}
        assert evaluate_condition(_cond("in", "a", right), pool) is True
        assert evaluate_condition(_cond("in", "z", right), pool) is False
        assert evaluate_condition(_cond("not_in", "z", right), pool) is True
        with pytest.raises(InvalidRefError):
            evaluate_condition(
                _cond("in", "a", {"ref": ["input", "text"]}), pool
            )


class TestUnaryOperators:
    @pytest.mark.parametrize(
        ("path", "expected"),
        [
            (("input", "empty"), True),
            (("input", "none"), True),
            (("input", "blank_list"), True),
            (("input", "text"), False),
            (("input", "zero"), False),
            (("input", "flag"), False),
        ],
    )
    def test_is_empty_covers_none_and_zero_length_only(
        self, path: tuple[str, ...], expected: bool
    ) -> None:
        cond = _cond("is_empty", {"ref": list(path)})
        assert evaluate_condition(cond, _pool()) is expected

    def test_not_empty_negates_is_empty(self) -> None:
        pool = _pool()
        assert (
            evaluate_condition(_cond("not_empty", {"ref": ["input", "empty"]}), pool)
            is False
        )
        assert (
            evaluate_condition(_cond("not_empty", {"ref": ["input", "text"]}), pool)
            is True
        )

    @pytest.mark.parametrize(
        ("path", "expected"),
        [
            (("input", "flag"), True),
            (("input", "text"), True),
            (("input", "zero"), False),
            (("input", "blank_list"), False),
            (("input", "none"), False),
        ],
    )
    def test_truthy_uses_python_truthiness(
        self, path: tuple[str, ...], expected: bool
    ) -> None:
        cond = _cond("truthy", {"ref": list(path)})
        assert evaluate_condition(cond, _pool()) is expected

    def test_unary_with_right_fails_at_model_layer(self) -> None:
        with pytest.raises(ValidationError):
            ConditionTree.model_validate(
                {"op": "truthy", "left": 1, "right": 2}
            )

    def test_unary_with_right_raises_invalid_ref_at_runtime(self) -> None:
        cond = ConditionTree.model_construct(
            op=ConditionOp.truthy, left=1, right=2
        )
        with pytest.raises(InvalidRefError):
            evaluate_condition(cond, _pool())


class TestOperandResolution:
    def test_left_and_right_go_through_resolve_value(self) -> None:
        pool = _pool()
        assert evaluate_condition(
            _cond("eq", {"ref": ["input", "status"]}, "${input.status}"), pool
        ) is True
        assert evaluate_condition(
            _cond("eq", "st-${input.status}", "st-OK"), pool
        ) is True

    @pytest.mark.parametrize(
        "cond",
        [
            _cond("eq", {"ref": ["input", "absent"]}, "OK"),
            _cond("eq", "OK", {"ref": ["input", "absent"]}),
            _cond("truthy", "${input.absent}"),
        ],
    )
    def test_missing_refs_raise_missing_ref(self, cond: ConditionTree) -> None:
        with pytest.raises(MissingRefError):
            evaluate_condition(cond, _pool())

    def test_condition_tree_comes_from_plain_dsl_mapping(self) -> None:
        cond = ConditionTree.model_validate(
            {
                "op": "eq",
                "left": {"ref": ["nodes", "check_result", "outputs", "response"]},
                "right": "OK",
            }
        )
        assert cond.op is ConditionOp.eq


class TestStaticFolding:
    @pytest.mark.parametrize(
        ("op", "left", "right", "expected"),
        [
            ("eq", "OK", "OK", True),
            ("ne", "OK", "KO", True),
            ("gt", 5, 3, True),
            ("le", 5, 3, False),
            ("contains", "hello", "ell", True),
            ("in", "a", ["a", "b"], True),
            ("is_empty", "", None, True),
            ("truthy", 0, None, False),
        ],
    )
    def test_folds_constant_conditions(
        self, op: str, left: object, right: object, expected: bool
    ) -> None:
        assert evaluate_condition_static(_cond(op, left, right)) is expected

    def test_ref_operand_is_rejected(self) -> None:
        with pytest.raises(InvalidRefError):
            evaluate_condition_static(_cond("eq", {"ref": ["input", "status"]}, "OK"))

    def test_template_operand_is_rejected(self) -> None:
        with pytest.raises(InvalidRefError):
            evaluate_condition_static(_cond("eq", "${input.status}", "OK"))

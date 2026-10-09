"""ConditionTree evaluation with the frozen comparison rules (CONTRACT §4.4).

Runtime evaluation resolves both operands through the unified value syntax and
never swallows a miss (MissingRefError propagates). Save time folds constant
conditions and rejects any operand that still carries a reference.
"""

from typing import Any

from app.workflow.dsl import UNARY_OPS, ConditionOp, ConditionTree
from app.workflow.models import InvalidRefError
from app.workflow.value_resolver import REF_KEY, TEMPLATE_RE, resolve_value
from app.workflow.var_pool import VarPool

__all__ = ["evaluate_condition", "evaluate_condition_static"]

_EMPTYABLE = (str, bytes, list, dict, set, tuple)


def evaluate_condition(cond: ConditionTree, pool: VarPool) -> bool:
    """Evaluate a condition against the pool; operand misses raise MissingRefError.

    Frozen rules: eq/ne compare directly; gt/ge/lt/le coerce both sides to
    float (failure -> InvalidRefError); contains/not_contains take a substring
    on str lefts (right must be str) and membership on list/dict lefts;
    in_/not_in require a list right. Unary ops (UNARY_OPS) reject a right
    operand with InvalidRefError.
    """
    if cond.op.value in UNARY_OPS:
        _reject_unary_right(cond)
        return _unary(cond.op, resolve_value(cond.left, pool))
    left = resolve_value(cond.left, pool)
    right = resolve_value(cond.right, pool)
    return _binary(cond.op, left, right)


def evaluate_condition_static(cond: ConditionTree) -> bool:
    """Fold a constant condition at save time; any ref/template operand raises InvalidRefError."""
    if cond.op.value in UNARY_OPS:
        _reject_unary_right(cond)
        return _unary(cond.op, _resolve_static(cond.left))
    return _binary(cond.op, _resolve_static(cond.left), _resolve_static(cond.right))


def _reject_unary_right(cond: ConditionTree) -> None:
    """Runtime guard mirroring the dsl model validator (dual-layer, v2.2.1)."""
    if cond.right is not None:
        raise InvalidRefError(f"unary op {cond.op.value} must not have a right operand")


def _unary(op: ConditionOp, value: Any) -> bool:
    """is_empty = None or zero-length; scalars are never empty (frozen default)."""
    if op is ConditionOp.is_empty:
        return _is_empty(value)
    if op is ConditionOp.not_empty:
        return not _is_empty(value)
    return bool(value)


def _is_empty(value: Any) -> bool:
    """None or a zero-length collection/string is empty; scalars never are."""
    return value is None or (isinstance(value, _EMPTYABLE) and len(value) == 0)


def _binary(op: ConditionOp, left: Any, right: Any) -> bool:
    """Apply the frozen comparison rules for a binary operator."""
    if op is ConditionOp.eq:
        return bool(left == right)
    if op is ConditionOp.ne:
        return bool(left != right)
    if op in (ConditionOp.gt, ConditionOp.ge, ConditionOp.lt, ConditionOp.le):
        return _order(op, left, right)
    if op in (ConditionOp.contains, ConditionOp.not_contains):
        found = _contains(op, left, right)
        return not found if op is ConditionOp.not_contains else found
    if not isinstance(right, list):
        raise InvalidRefError(
            f"op {op.value} requires a list right operand, got {type(right).__name__}"
        )
    found = left in right
    return not found if op is ConditionOp.not_in else found


def _order(op: ConditionOp, left: Any, right: Any) -> bool:
    """gt/ge/lt/le coerce both sides to float (failure -> InvalidRefError)."""
    try:
        left_f = float(left)
        right_f = float(right)
    except (TypeError, ValueError) as exc:
        raise InvalidRefError(
            f"op {op.value} needs numeric operands, got {left!r} and {right!r}"
        ) from exc
    if op is ConditionOp.gt:
        return left_f > right_f
    if op is ConditionOp.ge:
        return left_f >= right_f
    if op is ConditionOp.lt:
        return left_f < right_f
    return left_f <= right_f


def _contains(op: ConditionOp, left: Any, right: Any) -> bool:
    """contains/not_contains: substring on str lefts, membership on list/dict lefts."""
    if isinstance(left, str):
        if not isinstance(right, str):
            raise InvalidRefError(
                f"op {op.value} on a string left requires a string right, "
                f"got {type(right).__name__}"
            )
        return right in left
    if isinstance(left, (list, dict, set, tuple)):
        return right in left
    raise InvalidRefError(
        f"op {op.value} needs a string or collection left, got {type(left).__name__}"
    )


def _resolve_static(value: Any) -> Any:
    """Resolve a literal operand at save time; refs and templates raise InvalidRefError."""
    if isinstance(value, dict) and set(value) == {REF_KEY}:
        raise InvalidRefError(f"static condition cannot fold a ref operand: {value!r}")
    if isinstance(value, str):
        for match in TEMPLATE_RE.finditer(value):
            if not match.group(1):
                raise InvalidRefError(
                    f"static condition cannot fold a template operand: {value!r}"
                )
        return value
    if isinstance(value, list):
        return [_resolve_static(item) for item in value]
    if isinstance(value, dict):
        return {key: _resolve_static(item) for key, item in value.items()}
    return value

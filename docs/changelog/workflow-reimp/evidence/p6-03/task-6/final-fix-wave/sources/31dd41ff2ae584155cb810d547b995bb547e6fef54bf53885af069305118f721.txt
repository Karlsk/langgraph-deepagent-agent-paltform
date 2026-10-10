"""Bounded JSON display projection, independent of the debug executor.

Only exact JSON builtins are traversed. Paths describe container positions, not
untrusted mapping keys. Huge text is omitted before credential regex scanning;
within the scan bound the formal audit text rule is applied without alteration.
"""

import json
import math
from typing import Any, Literal, cast

from pydantic import JsonValue

from app.schemas.workflow_debug import DebugProjectionIssue
from app.services.workflow._audit_redaction import _REDACTED, _SECRET_KEY_RE, _mask_text
from app.workflow.logging_conf import redact


class _ProjectionLimit(Exception):
    def __init__(self, kind: Literal["payload_omitted", "non_json_value"]) -> None:
        self.kind: Literal["payload_omitted", "non_json_value"] = kind


def _json_bytes(value: Any) -> int:
    """Encode only a previously bounded, finite JSON value."""
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8"))


def _project_debug_payload(
    value: Any, *, max_text: int, max_bytes: int
) -> tuple[JsonValue | None, list[DebugProjectionIssue], bool]:
    """Return an isolated value and issues within one compact UTF-8 budget.

    Accounting includes the JSON value and issue array. If even null plus an
    omission marker cannot fit, return no retained payload/markers; the caller
    must propagate the omitted flag outside its optional display payload.
    """
    remaining = max_bytes - 2  # Empty issue array.
    issues: list[DebugProjectionIssue] = []
    active: set[int] = set()
    scan_limit = max(max_bytes, max_text * 4 + 256)

    def charge(size: int) -> None:
        nonlocal remaining
        remaining -= size
        if remaining < 0:
            raise _ProjectionLimit("payload_omitted")

    def text(raw: str, path: list[str]) -> str:
        if len(raw) > scan_limit:
            raise _ProjectionLimit("payload_omitted")
        masked = _mask_text(raw)
        result = redact(masked, max_len=max_text)
        if len(masked) > max_text:
            issue = DebugProjectionIssue(kind="text_truncated", path=path)
            charge(_json_bytes(issue.model_dump()) + bool(issues))
            issues.append(issue)
        return result

    def visit(item: Any, path: list[str]) -> JsonValue:
        kind = type(item)
        if len(path) > 64:
            raise _ProjectionLimit("non_json_value")
        if kind is str:
            result = text(item, path)
            charge(_json_bytes(result))
            return result
        if item is None or kind in (bool, int, float):
            if kind is float and not math.isfinite(cast(float, item)):
                raise _ProjectionLimit("non_json_value")
            if kind is int and cast(int, item).bit_length() > max(remaining, 0) * 4:
                raise _ProjectionLimit("payload_omitted")
            charge(_json_bytes(item))
            return item
        if kind not in (dict, list) or id(item) in active:
            raise _ProjectionLimit("non_json_value")
        # Every member requires at least a one-byte value and a separator.
        # Reject broad containers before iterating or creating a second copy.
        if len(item) > max(remaining, 0):
            raise _ProjectionLimit("payload_omitted")
        charge(2 + max(0, len(item) - 1))
        active.add(id(item))
        try:
            if kind is list:
                return [visit(child, [*path, str(index)]) for index, child in enumerate(item)]
            result_dict: dict[str, JsonValue] = {}
            for key, child in item.items():
                if type(key) is not str:
                    raise _ProjectionLimit("non_json_value")
                if len(key) > min(scan_limit, max_text):
                    raise _ProjectionLimit("payload_omitted")
                safe_key = _mask_text(key)
                if safe_key in result_dict:
                    raise _ProjectionLimit("payload_omitted")
                charge(_json_bytes(safe_key) + 1)
                if _SECRET_KEY_RE.search(key):
                    charge(_json_bytes(_REDACTED))
                    result_dict[safe_key] = _REDACTED
                else:
                    result_dict[safe_key] = visit(child, [*path, "<value>"])
            return result_dict
        finally:
            active.remove(id(item))

    try:
        return visit(value, []), issues, False
    except (_ProjectionLimit, UnicodeError, ValueError, RuntimeError) as exc:
        issue_kind: Literal["payload_omitted", "non_json_value"] = (
            exc.kind if isinstance(exc, _ProjectionLimit) else "non_json_value"
        )
        # Aggregate rather than retain all paths from a rejected projection.
        issue = DebugProjectionIssue(kind=issue_kind, path=[])
        retained = [issue] if 4 + 2 + _json_bytes(issue.model_dump()) <= max_bytes else []
        return None, retained, True

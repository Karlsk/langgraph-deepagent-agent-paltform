"""Bounded projection rejects unsafe values before traversal or formatting."""

import json
from typing import Any

import pytest

from app.services.workflow.debug_projection import _project_debug_payload

pytestmark = pytest.mark.unit


class _Hostile:
    def __str__(self) -> str:
        raise AssertionError("must not format objects")

    def __repr__(self) -> str:
        raise AssertionError("must not inspect objects")

    def __getattribute__(self, name: str) -> Any:
        raise AssertionError("must not inspect attributes")


class _HostileDict(dict):
    def items(self):
        raise AssertionError("must not traverse subclasses")


def _size(value: Any, issues: list) -> int:
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()) + len(
        json.dumps([issue.model_dump() for issue in issues], ensure_ascii=False, separators=(",", ":")).encode()
    )


def test_result_budget_uses_utf8_bytes() -> None:
    """Result budget uses utf8 bytes."""
    projected, issues, omitted = _project_debug_payload(["界"] * 1_000, max_text=10_000, max_bytes=128)
    assert omitted is True
    assert projected is None
    assert any(issue.kind == "payload_omitted" for issue in issues)
    assert _size(projected, issues) <= 128


@pytest.mark.parametrize("offset,omitted", [(-1, True), (0, False), (1, False)])
def test_exact_compact_utf8_threshold(offset: int, omitted: bool) -> None:
    # JSON string is 5 UTF-8 bytes; empty issues array costs 2.
    """Exact compact utf8 threshold."""
    value, issues, actual = _project_debug_payload("界", max_text=500, max_bytes=7 + offset)
    assert actual is omitted
    if not omitted:
        assert value == "界"
        assert issues == []


@pytest.mark.parametrize("max_text", [500, 10_000])
def test_formal_text_and_secret_key_rules_and_isolation(max_text: int) -> None:
    """Formal text and secret key rules and isolation."""
    original = {
        "message": "x" * (max_text + 1),
        "nested": [{"Authorization": "Bearer hidden"}],
        "error": "password: 'hidden value' api_key=hidden token: Bearer hidden",
    }
    value, issues, omitted = _project_debug_payload(original, max_text=max_text, max_bytes=100_000)
    assert not omitted
    assert value == {
        "message": "x" * max_text + "...(truncated)",
        "nested": [{"Authorization": "***REDACTED***"}],
        "error": "password: *** api_key=*** token: ***",
    }
    assert any(issue.kind == "text_truncated" for issue in issues)
    assert original["nested"] == [{"Authorization": "Bearer hidden"}]


@pytest.mark.parametrize(
    "factory",
    [
        lambda: float("nan"),
        lambda: float("inf"),
        _Hostile,
        lambda: _HostileDict(a=1),
        lambda: {1: 2},
        lambda: "\ud800",
    ],
)
def test_non_json_never_formats_unknown_objects(factory: Any) -> None:
    """Non json never formats unknown objects."""
    value = factory()
    projected, issues, omitted = _project_debug_payload(value, max_text=500, max_bytes=512)
    assert omitted and projected is None
    assert any(issue.kind == "non_json_value" for issue in issues)


def test_cyclic_and_extremely_deep_values_are_explicitly_omitted() -> None:
    """Cyclic and extremely deep values are explicitly omitted."""
    cyclic: list = []
    cyclic.append(cyclic)
    deep: list = []
    for _ in range(2_000):
        deep = [deep]
    for value in (cyclic, deep):
        projected, issues, omitted = _project_debug_payload(value, max_text=500, max_bytes=100_000)
        assert omitted and projected is None
        assert any(issue.kind == "non_json_value" for issue in issues)


def test_huge_container_or_string_does_not_reach_unsafe_tail() -> None:
    """Huge container or string does not reach unsafe tail."""
    original = [0] * 100_000 + [_Hostile()]
    for value in (original, {str(i): i for i in range(100_000)}, "password='" + "x" * 1_000_000):
        projected, issues, omitted = _project_debug_payload(value, max_text=500, max_bytes=128)
        assert omitted and projected is None
        assert _size(projected, issues) <= 128


def test_issues_and_dynamic_keys_cannot_be_a_size_or_secret_bypass() -> None:
    """Issues and dynamic keys cannot be a size or secret bypass."""
    value = {"password=do-not-leak": "x" * 501, "safe": ["x" * 501] * 100}
    projected, issues, omitted = _project_debug_payload(value, max_text=500, max_bytes=128)
    assert omitted and projected is None
    assert "do-not-leak" not in json.dumps([issue.model_dump() for issue in issues])
    assert _size(projected, issues) <= 128


@pytest.mark.parametrize("budget", [1, 2, 3, 4, 8, 32])
def test_tiny_budget_retains_no_payload_or_unbounded_markers(budget: int) -> None:
    """Tiny budget retains no payload or unbounded markers."""
    value, issues, omitted = _project_debug_payload(["x"] * 1000, max_text=500, max_bytes=budget)
    assert omitted and value is None
    assert issues == []


def test_shared_container_is_not_a_cycle_and_primitive_types_stay_json() -> None:
    """Shared container is not a cycle and primitive types stay json."""
    shared = {"ok": [None, True, 1, 1.5]}
    value, issues, omitted = _project_debug_payload([shared, shared], max_text=500, max_bytes=1000)
    assert not omitted and not issues
    assert value == [shared, shared]
    assert isinstance(value, list)
    value[0]["ok"].append(False)
    assert shared == {"ok": [None, True, 1, 1.5]}

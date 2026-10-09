"""Original paths redirect once while literal and escaped bytes stay isolated."""

import pytest

from app.workflow.models import InvalidRefError
from app.workflow.value_resolver import _rewrite_snippet_value, rewrite_ref_paths

pytestmark = pytest.mark.unit


def test_binding_target_is_not_renamed_twice() -> None:
    """An internal key collision cannot rename an external binding target."""
    value = [{"ref": ["nodes", "fetch", "outputs", "response"]}, {"ref": ["input", "fetch"]}]
    mapping = {
        ("nodes", "fetch", "outputs", "response"): ("nodes", "fetch_copy", "outputs", "response"),
        ("input", "fetch"): ("nodes", "fetch", "outputs", "response"),
    }
    assert _rewrite_snippet_value(value, mapping) == [
        {"ref": ["nodes", "fetch_copy", "outputs", "response"]},
        {"ref": ["nodes", "fetch", "outputs", "response"]},
    ]


def test_namespace_escape_static_and_nested_values() -> None:
    """Exact-path mapping does not guess namespaces or alter escaped tokens."""
    value = {
        "nested": [None, 0, False, {"ref": ["input", "fetch"]}],
        "text": "${nodes.fetch.outputs.x}/${input.fetch}/$${nodes.fetch.outputs.x}",
        "unmapped": "${config.fetch} ${state.fetch} ${secrets.fetch}",
        "literal": "nodes.fetch.outputs.x",
    }
    result = _rewrite_snippet_value(
        value, {("nodes", "fetch", "outputs", "x"): ("nodes", "fetch_copy", "outputs", "x")}
    )
    assert result == {
        "nested": [None, 0, False, {"ref": ["input", "fetch"]}],
        "text": "${nodes.fetch_copy.outputs.x}/${input.fetch}/$${nodes.fetch.outputs.x}",
        "unmapped": "${config.fetch} ${state.fetch} ${secrets.fetch}",
        "literal": "nodes.fetch.outputs.x",
    }
    result["nested"].append("changed")
    assert value["nested"] == [None, 0, False, {"ref": ["input", "fetch"]}]


@pytest.mark.parametrize("value", [{"ref": []}, {"ref": [True]}, "${input..bad}"])
def test_invalid_ref_reuses_formal_error(value: object) -> None:
    """Private conversion cannot quietly accept malformed formal references."""
    with pytest.raises(InvalidRefError):
        _rewrite_snippet_value(value, {})


def test_legacy_generic_namespace_and_escape_stay_unchanged() -> None:
    """Old public helper callers retain generic rename and escape behavior."""
    assert (
        rewrite_ref_paths("${input.fetch} $${nodes.fetch.outputs.x}", {"fetch": "new"})
        == "${input.new} ${nodes.fetch.outputs.x}"
    )

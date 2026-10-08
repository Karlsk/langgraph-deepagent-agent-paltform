"""Unit tests for app/workflow/value_resolver.py (spec-p2 TC-P2-02, CONTRACT §4.3).

Covers the three value leaves, recursive descent, template interpolation with
``$${`` escaping, frozen stringification, ref-shape guards, save-time path
collection and key-rename rewriting (P6 snippet copy). Zero network / zero LLM
/ zero external services.
"""

import json

import pytest

from app.workflow.models import InvalidRefError, MissingRefError
from app.workflow.value_resolver import (
    REF_KEY,
    TEMPLATE_RE,
    extract_ref_paths,
    parse_ref_string,
    render_template,
    resolve_value,
    rewrite_ref_paths,
)
from app.workflow.var_pool import VarPool

pytestmark = pytest.mark.unit


def _pool() -> VarPool:
    return VarPool(
        {
            "sys": {"run_id": "rn-1"},
            "input": {"question": "q", "tags": ["a", "b"], "n": 3, "flag": True},
            "config": {"region": "cn"},
            "secrets": {"sdn_password": "pw"},
            "output": {},
            "nodes__a__outputs": {"x": [1, 2], "obj": {"k": "v"}, "none": None},
            "nodes__a__meta": {"finished_at": "t1"},
        }
    )


class TestResolveValueLeaves:
    def test_ref_leaf_is_type_faithful(self) -> None:
        assert resolve_value({"ref": ["input", "tags"]}, _pool()) == ["a", "b"]
        assert resolve_value({"ref": ["nodes", "a", "outputs", "x"]}, _pool()) == [1, 2]
        assert resolve_value({"ref": ["input", "n"]}, _pool()) == 3
        assert resolve_value({"ref": ["nodes", "a", "outputs", "obj"]}, _pool()) == {
            "k": "v"
        }

    def test_plain_string_without_placeholder_is_literal(self) -> None:
        assert resolve_value("plain text", _pool()) == "plain text"

    def test_literal_scalars_pass_through(self) -> None:
        assert resolve_value(10, _pool()) == 10
        assert resolve_value(True, _pool()) is True
        assert resolve_value(None, _pool()) is None

    def test_nested_structures_resolve_recursively(self) -> None:
        value = {
            "head": "hi ${input.question}",
            "body": [{"ref": ["input", "n"]}, "id=${sys.run_id}"],
            "keep": {"ref": ["nodes", "a", "outputs", "x"]},
        }
        assert resolve_value(value, _pool()) == {
            "head": "hi q",
            "body": [3, "id=rn-1"],
            "keep": [1, 2],
        }

    def test_multi_key_dict_with_ref_key_is_not_a_ref_leaf(self) -> None:
        value = {"ref": ["input", "question"], "extra": 1}
        assert resolve_value(value, _pool()) == {"ref": ["input", "question"], "extra": 1}


class TestRefLeafShape:
    def test_non_list_ref_raises_invalid_ref(self) -> None:
        with pytest.raises(InvalidRefError):
            resolve_value({"ref": "input.question"}, _pool())

    def test_non_str_segment_raises_invalid_ref(self) -> None:
        with pytest.raises(InvalidRefError):
            resolve_value({"ref": ["input", 1]}, _pool())

    def test_empty_segment_raises_invalid_ref(self) -> None:
        with pytest.raises(InvalidRefError):
            resolve_value({"ref": ["input", ""]}, _pool())

    def test_empty_ref_path_raises_invalid_ref(self) -> None:
        with pytest.raises(InvalidRefError):
            resolve_value({REF_KEY: []}, _pool())

    def test_missing_ref_raises_missing_ref_with_dotted_path(self) -> None:
        with pytest.raises(MissingRefError, match=r"input\.absent"):
            resolve_value({"ref": ["input", "absent"]}, _pool())


class TestRenderTemplate:
    def test_interpolates_dotted_path(self) -> None:
        assert render_template("Q=${input.question}", _pool()) == "Q=q"

    def test_dollar_dollar_escape_yields_literal_placeholder(self) -> None:
        assert render_template("cost $${input.n}", _pool()) == "cost ${input.n}"

    def test_miss_raises_missing_ref_not_blank(self) -> None:
        with pytest.raises(MissingRefError, match=r"input\.absent"):
            render_template("x=${input.absent}", _pool())

    def test_empty_placeholder_raises_invalid_ref(self) -> None:
        with pytest.raises(InvalidRefError):
            render_template("x=${}", _pool())

    @pytest.mark.parametrize(
        ("path", "expected"),
        [
            ("input.question", "q"),
            ("input.n", "3"),
            ("input.flag", "True"),
            ("nodes.a.outputs.obj", json.dumps({"k": "v"}, ensure_ascii=False)),
            ("nodes.a.outputs.x", json.dumps([1, 2], ensure_ascii=False)),
        ],
    )
    def test_stringification_rules_are_frozen(self, path: str, expected: str) -> None:
        assert render_template(f"v=${{{path}}}", _pool()) == f"v={expected}"

    def test_non_ascii_dict_keeps_readable_form(self) -> None:
        pool = VarPool({"nodes__b__outputs": {"t": {"城市": "北京"}}})
        assert render_template("${nodes.b.outputs.t}", pool) == '{"城市": "北京"}'


class TestTemplateRe:
    def test_pattern_is_frozen(self) -> None:
        match = TEMPLATE_RE.search("a $${x} b ${y.z} c")
        assert match is not None
        assert match.group(0) == "$${x}"
        assert match.group(1) == "$"
        assert match.group(2) == "x"


class TestParseRefString:
    def test_splits_dotted_segments(self) -> None:
        assert parse_ref_string("nodes.a.outputs.x") == ("nodes", "a", "outputs", "x")

    def test_single_segment(self) -> None:
        assert parse_ref_string("config") == ("config",)

    @pytest.mark.parametrize("text", ["", "nodes..x", ".nodes", "nodes."])
    def test_empty_segment_raises_invalid_ref(self, text: str) -> None:
        with pytest.raises(InvalidRefError):
            parse_ref_string(text)


class TestExtractRefPaths:
    def test_collects_refs_and_template_paths_dedup_ordered(self) -> None:
        value = {
            "a": {"ref": ["nodes", "a", "outputs", "x"]},
            "b": "t=${nodes.a.outputs.x} u=${sys.run_id}",
            "c": [{"ref": ["sys", "run_id"]}, {"ref": ["nodes", "a", "outputs", "x"]}],
        }
        assert extract_ref_paths(value) == [
            ("nodes", "a", "outputs", "x"),
            ("sys", "run_id"),
        ]

    def test_escaped_placeholder_is_not_collected(self) -> None:
        assert extract_ref_paths("literal $${nodes.a.outputs.x}") == []

    def test_literal_without_placeholder_collects_nothing(self) -> None:
        assert extract_ref_paths({"k": [1, "two", None]}) == []

    def test_malformed_ref_leaf_raises_invalid_ref(self) -> None:
        with pytest.raises(InvalidRefError):
            extract_ref_paths({"ref": ["input", ""]})


class TestRewriteRefPaths:
    def test_rewrites_ref_leaf_and_template_key(self) -> None:
        value = {
            "a": {"ref": ["nodes", "old", "outputs", "x"]},
            "b": "v=${nodes.old.outputs.x} w=${state.evidence}",
            "keep": {"ref": ["input", "question"]},
        }
        mapping = {"old": "old_copy", "evidence": "evidence2"}
        assert rewrite_ref_paths(value, mapping) == {
            "a": {"ref": ["nodes", "old_copy", "outputs", "x"]},
            "b": "v=${nodes.old_copy.outputs.x} w=${state.evidence2}",
            "keep": {"ref": ["input", "question"]},
        }

    def test_escaped_placeholder_is_left_alone(self) -> None:
        assert rewrite_ref_paths("lit $${nodes.old.outputs.x}", {"old": "new"}) == (
            "lit ${nodes.old.outputs.x}"
        )

    def test_unmapped_structure_is_returned_equivalent(self) -> None:
        value = [1, {"ref": ["input", "question"]}, "s"]
        assert rewrite_ref_paths(value, {}) == value

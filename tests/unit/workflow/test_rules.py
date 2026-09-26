"""Pure P4 nesting and mapping rules at their public boundary."""

from typing import Any

import pytest
from pydantic import ValidationError

from app.workflow.dsl import FieldDef, FieldType
from app.workflow.models import WorkflowRuleError
from app.workflow.nodes.subworkflow_node import SubWorkflowNodeConfig as ExportedSubWorkflowNodeConfig
from app.workflow import rules
from app.workflow.rules import _version_paths, check_cycle, check_depth, check_nesting_kind, validate_inputs_mapping
from tests.unit.workflow.p4_fixtures import caller, leaf

pytestmark = pytest.mark.unit


def test_config_export_is_shared_with_pure_rules() -> None:
    """Saving can validate config without importing the execution node."""
    assert rules.SubWorkflowNodeConfig is ExportedSubWorkflowNodeConfig


@pytest.mark.parametrize("workflow_id", ["../child", "inner child", "a" * 65])
def test_public_config_rejects_invalid_workflow_id(workflow_id: str) -> None:
    """The shared config must reject IDs that cannot be saved."""
    with pytest.raises(ValidationError, match="workflow_id"):
        ExportedSubWorkflowNodeConfig(workflow_id=workflow_id, version=1, inputs_mapping={})


def test_public_config_keeps_normalized_legal_workflow_id() -> None:
    """Surrounding whitespace is normalized before checking the legal ID."""
    config = ExportedSubWorkflowNodeConfig(workflow_id="  child_1-  ", version=1, inputs_mapping={})
    assert config.workflow_id == "child_1-"


@pytest.mark.parametrize("parent_kind", ["chat", "task"])
def test_chat_is_never_a_child(parent_kind: str) -> None:
    """Reject chat children regardless of the parent's kind."""
    with pytest.raises(WorkflowRuleError, match="task"):
        check_nesting_kind(parent_kind, "chat")


def test_task_can_be_a_child_of_either_kind() -> None:
    """Allow task children under chat and task parents."""
    assert check_nesting_kind("chat", "task") is None
    assert check_nesting_kind("task", "task") is None


def test_root_counts_as_one_and_overdepth_is_reported() -> None:
    """Report the fourth workflow when the root occupies depth one."""
    assert check_depth({"a": {"b"}, "b": {"c"}}, 3) == []
    assert check_depth({"a": {"b"}, "b": {"c"}, "c": {"d"}}, 3) == ["d"]


def test_cycles_return_members_in_stable_order() -> None:
    """Expose both mutual and self reference cycles."""
    assert check_cycle({"a": {"b"}, "b": {"a"}}) == ["a", "b"]
    assert check_cycle({"self": {"self"}}) == ["self"]


def test_cycle_members_are_complete_when_dfs_paths_rejoin() -> None:
    """A descendant that rejoins a completed branch still belongs to a cycle."""
    assert check_cycle({"a": {"b", "c"}, "b": {"a"}, "c": {"b"}}) == ["a", "b", "c"]


def test_acyclic_branches_and_reused_child_are_not_cycles() -> None:
    """A shared descendant across separate paths remains acyclic."""
    graph = {"root": {"left", "right"}, "left": {"shared"}, "right": {"shared"}}
    assert check_cycle(graph) == []
    assert check_depth(graph, 3) == []


def test_cycle_does_not_make_depth_walk_unbounded() -> None:
    """Depth checking terminates when given a cyclic graph."""
    assert check_depth({"a": {"b"}, "b": {"a"}}, 3) == []


def test_depth_still_reports_an_independent_deep_branch_beside_a_cycle() -> None:
    """A cycle in one component must not hide depth errors in another."""
    graph = {"a": {"b"}, "b": {"a"}, "root": {"x"}, "x": {"y"}, "y": {"z"}}
    assert check_depth(graph, 3) == ["z"]


def test_mapping_requires_declared_required_fields_and_rejects_extra_keys() -> None:
    """Check required keys, optional defaults, and unexpected keys."""
    inputs = [FieldDef(key="name"), FieldDef(key="optional", required=False, default="fallback")]
    assert validate_inputs_mapping({}, inputs) == ["name is missing"]
    assert validate_inputs_mapping({"name": "Ada", "surplus": 1}, inputs) == ["surplus is unexpected"]


@pytest.mark.parametrize(
    ("value", "field_type", "is_valid"),
    [
        ("hello ${input.name}", FieldType.str, True),
        ("hello ${input.name}", FieldType.list, False),
        (["x"], FieldType.list, True),
        (["x"], FieldType.str, False),
        (True, FieldType.int, False),
        (3, FieldType.float, True),
        ({"ref": ["input", "value"]}, FieldType.list, True),
    ],
)
def test_mapping_checks_only_static_type(value: Any, field_type: FieldType, is_valid: bool) -> None:
    """Check literal shape while leaving direct ref source typing to check_refs."""
    issues = validate_inputs_mapping({"value": value}, [FieldDef(key="value", type=field_type)])
    assert (issues == []) is is_valid


def test_version_paths_follow_only_pins_and_preserve_repeat_evidence() -> None:
    """Ignore unrelated versions but preserve a repeated ID on the chosen path."""
    root = caller("a", child_id="b", version=2)
    b1 = leaf("b", version=1)
    b2 = caller("b", child_id="a", version=2)
    versions = {"b": {1: b1, 2: b2}}
    assert _version_paths(root, versions, 3) == [(("a", 2), ("b", 1))]

    versions["b"][1] = caller("b", child_id="a", version=1)
    assert _version_paths(root, versions, 3) == [(("a", 2), ("b", 1), ("a", 1))]


def test_version_paths_stop_at_missing_and_overdepth_boundaries() -> None:
    """Keep the terminal edge that proves a missing version or excess depth."""
    root = caller("a", child_id="b")
    b = caller("b", child_id="c")
    assert _version_paths(root, {"b": {1: b}}, 3) == [(("a", 1), ("b", 1), ("c", 1))]
    assert _version_paths(root, {"b": {1: b}, "c": {1: leaf("c")}}, 2) == [(("a", 1), ("b", 1), ("c", 1))]


def test_version_paths_keep_independent_branches() -> None:
    """Walk both child calls even when they live in the same parent definition."""
    root = caller("a", child_id="b")
    root.nodes.append(caller("other", child_id="c").nodes[0].model_copy(update={"key": "call_other"}))
    assert _version_paths(root, {"b": {1: leaf("b")}, "c": {1: leaf("c")}}, 3) == [
        (("a", 1), ("b", 1)),
        (("a", 1), ("c", 1)),
    ]

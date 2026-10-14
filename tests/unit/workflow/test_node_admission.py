"""New submissions tighten admission while immutable v2 snapshots retain their range."""

import pytest

from app.workflow.dsl import Node, WorkflowDefinition
from app.workflow.node_types import check_node_static
from app.workflow.validation import ValidationContext, check_contracts

pytestmark = pytest.mark.unit


def test_unregistered_type_rejected_only_on_submission() -> None:
    """Unregistered type rejected only on submission."""
    node = Node(key="step", type="never_registered_spec01")
    assert [issue.code for issue in check_node_static(node, mode="submission")] == ["NODE_TYPE_UNKNOWN"]
    assert check_node_static(node, mode="snapshot") == []


@pytest.mark.parametrize(
    "config,path,code",
    [
        ({"top_p": 2}, ("config", "top_p"), "NODE_PARAMETER_UNSUPPORTED"),
        ({"extra_params": {"temperature": 0}}, ("config", "extra_params", "temperature"), "NODE_PARAMETER_CONFLICT"),
        (
            {"extra_params": {"api_key": "sentinel-secret"}},
            ("config", "extra_params", "api_key"),
            "NODE_PARAMETER_UNSUPPORTED",
        ),
    ],
)
def test_precise_parameter_issues_without_values_and_no_snapshot_tightening(
    config: dict, path: tuple[str, ...], code: str
) -> None:
    """Precise parameter issues without values and no snapshot tightening."""
    node = Node(key="step", type="llm", inputs={"user_prompt": "hi"}, config=config)
    issues = check_node_static(node, mode="submission")
    assert any(issue.code == code and issue.path == path for issue in issues)
    assert "sentinel-secret" not in str(issues)
    snapshot_issues = check_node_static(node, mode="snapshot")
    if "top_p" in config:
        assert any(issue.code == "NODE_CONFIG_INVALID" and issue.path == path for issue in snapshot_issues)
    else:
        assert snapshot_issues == []


def test_original_model_validation_and_required_input_are_shared() -> None:
    """Original model validation and required input are shared."""
    node = Node(key="step", type="llm", config={"temperature": 9})
    issues = check_node_static(node, mode="submission")
    assert any(issue.code == "NODE_CONFIG_INVALID" and issue.path == ("config", "temperature") for issue in issues)
    assert any(issue.code == "NODE_INPUT_REQUIRED" and issue.path == ("inputs", "user_prompt") for issue in issues)
    definition = WorkflowDefinition(workflow_id="test", entry_point="step", nodes=[node])
    projected = check_contracts(definition, ValidationContext())
    assert any(
        issue.code == "NODE_CONFIG_INVALID" and issue.path == ("nodes", "0", "config", "temperature")
        for issue in projected
    )


def test_snapshot_context_does_not_apply_new_required_input_rule() -> None:
    """Snapshot context does not apply new required input rule."""
    definition = WorkflowDefinition(workflow_id="test", entry_point="step", nodes=[Node(key="step", type="llm")])
    assert any(issue.code == "NODE_INPUT_REQUIRED" for issue in check_contracts(definition, ValidationContext()))
    assert not any(
        issue.code.startswith("NODE_")
        for issue in check_contracts(definition, ValidationContext(node_admission="snapshot"))
    )

@pytest.mark.parametrize('node,path', [
    (Node(key='step', type='llm', inputs={'messages': [{'role': 'invalid_role'}]}), ('inputs', 'messages', '0', 'role')),
    (Node(key='step', type='react', inputs={'user_prompt': 'hello', 'tools': 42}), ('inputs', 'tools')),
    (Node(key='step', type='http', inputs={'url': 'https://example.test', 'method': 'PATCH'}), ('inputs', 'method')),
    (Node(key='step', type='http', inputs={'url': 'https://example.test'}, config={'mock_enabled': True}), ('config', 'mock_responses')),
    (Node(key='step', type='python', config={'code': 'def main():\n    return {}'}), ('outputs',)),
])
def test_submission_checks_original_constructor_static_requirements(node: Node, path: tuple[str, ...]) -> None:
    """A saved submitted node cannot defer deterministic failure to construction."""
    assert any(issue.path == path for issue in check_node_static(node, mode='submission'))

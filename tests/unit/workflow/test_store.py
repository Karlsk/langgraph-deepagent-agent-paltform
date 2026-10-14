"""Unit tests for app.workflow.store (spec-17: YAML persistence; DSL v2 store).

Tests use tmp_path + monkeypatch/patch to isolate from the real filesystem.
Zero network, zero real LLM calls. The v1 disk writer retired with the v1
models: the schema-2 surface under test is ``save_definition`` /
``load_dsl_from_yaml``, ``delete_definition_yaml`` and the ``build_registry``
directory scan (which eagerly registers + compiles each DSL definition).
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal
from unittest.mock import patch

import pytest
import yaml

from app.workflow import dsl, store
from app.workflow.dsl import WorkflowDefinition, load_dsl_from_yaml
from app.workflow.validation import ISSUE_CODES, Severity
from tests.unit.workflow.p4_fixtures import bind_result
from tests.unit.workflow.test_graph_builder import ProbeNode  # noqa: F401 — registers the probe node type

pytestmark = pytest.mark.unit

_EXAMPLE_YAML = """
schema_version: "2"
workflow_id: example_wf
kind: task
name: example
description: "example workflow"
entry_point: n1
outputs:
  - key: result
    type: str
nodes:
  - key: n1
    type: probe
    inputs:
      result: ok
    outputs:
      - key: result
        type: str
  - key: published
    type: output
    inputs:
      result: {ref: [nodes, n1, outputs, result]}
edges:
  - source: n1
    target: published
  - source: published
    target: END
"""


def _make_definition(workflow_id: str = "test_wf", kind: Literal["chat", "task"] = "task") -> WorkflowDefinition:
    definition = WorkflowDefinition(
        schema_version="2",
        workflow_id=workflow_id,
        kind=kind,
        name="test workflow",
        description="store round-trip fixture",
        entry_point="step_one",
        outputs=[dsl.FieldDef(key="result", type=dsl.FieldType.str)],
        nodes=[
            dsl.Node(
                key="step_one",
                type="probe",
                inputs={"result": "one"},
                outputs=[dsl.FieldDef(key="result", type=dsl.FieldType.str)],
            ),
            dsl.Node(
                key="step_two",
                type="probe",
                inputs={"result": "two"},
                outputs=[dsl.FieldDef(key="result", type=dsl.FieldType.str)],
            ),
        ],
        edges=[
            dsl.Edge(source="step_one", target="step_two"),
            dsl.Edge(source="step_two", target="END"),
        ],
    )

    if kind == "task":
        bind_result(
            definition, source="step_two", bindings={"result": {"ref": ["nodes", "step_two", "outputs", "result"]}}
        )
    return definition


class TestUserWorkflowDir:
    def test_returns_path_ending_in_config_user(self) -> None:
        from app.workflow.store import user_workflow_dir

        result = user_workflow_dir()
        assert result.name == "user"
        assert result.parent.name == "config"


class TestSaveDefinition:
    def test_save_creates_yaml_file(self, tmp_path: Path) -> None:
        from app.workflow.store import save_definition

        with patch("app.workflow.store.user_workflow_dir", return_value=tmp_path):
            result_path = save_definition(_make_definition())

        assert result_path == tmp_path / "test_wf.yaml"
        assert result_path.exists()

        content = yaml.safe_load(result_path.read_text(encoding="utf-8"))
        assert content["schema_version"] == "2"
        assert content["workflow_id"] == "test_wf"
        assert content["entry_point"] == "step_one"
        assert len(content["nodes"]) == 3

    def test_roundtrip_save_then_load(self, tmp_path: Path) -> None:
        from app.workflow.store import save_definition

        with patch("app.workflow.store.user_workflow_dir", return_value=tmp_path):
            definition = _make_definition()
            save_definition(definition)

            loaded = load_dsl_from_yaml(tmp_path / "test_wf.yaml")

        assert loaded.workflow_id == definition.workflow_id
        assert loaded.entry_point == definition.entry_point
        assert len(loaded.nodes) == len(definition.nodes)
        assert len(loaded.edges) == len(definition.edges)

    def test_roundtrip_preserves_ui_layout(self, tmp_path: Path) -> None:
        """D4: ui_layout survives save → load round-trip."""
        from app.workflow.store import save_definition

        definition = _make_definition().model_copy(
            update={"ui_layout": {"nodes": {"step_one": {"x": 10, "y": 20}, "step_two": {"x": 200, "y": 20}}}}
        )

        with patch("app.workflow.store.user_workflow_dir", return_value=tmp_path):
            save_definition(definition)
            loaded = load_dsl_from_yaml(tmp_path / "test_wf.yaml")

        assert loaded.ui_layout is not None
        assert loaded.ui_layout["nodes"]["step_one"] == {"x": 10, "y": 20}
        assert loaded.ui_layout["nodes"]["step_two"] == {"x": 200, "y": 20}

    @pytest.mark.parametrize(
        "bad_id",
        [
            "has/slash",
            "has..dotdot",
            "has space",
            "x" * 65,
            "",
        ],
    )
    def test_invalid_workflow_id_rejected(self, tmp_path: Path, bad_id: str) -> None:
        from app.workflow.store import save_definition

        definition = _make_definition(workflow_id=bad_id)
        with patch("app.workflow.store.user_workflow_dir", return_value=tmp_path):
            with pytest.raises(ValueError, match="invalid workflow_id"):
                save_definition(definition)

        yaml_files = list(tmp_path.glob("*.yaml"))
        assert not yaml_files

    def test_atomic_write_no_partial_file(self, tmp_path: Path) -> None:
        from app.workflow.store import save_definition

        with patch("app.workflow.store.user_workflow_dir", return_value=tmp_path):
            save_definition(_make_definition())

        tmp_files = list(tmp_path.glob("*.tmp"))
        assert not tmp_files

        yaml_files = list(tmp_path.glob("*.yaml"))
        assert len(yaml_files) == 1


class TestDeleteDefinitionYaml:
    def test_delete_existing_returns_true(self, tmp_path: Path) -> None:
        from app.workflow.store import delete_definition_yaml, save_definition

        with patch("app.workflow.store.user_workflow_dir", return_value=tmp_path):
            save_definition(_make_definition())
            assert (tmp_path / "test_wf.yaml").exists()

            result = delete_definition_yaml("test_wf")

        assert result is True
        assert not (tmp_path / "test_wf.yaml").exists()

    def test_delete_nonexistent_returns_false(self, tmp_path: Path) -> None:
        from app.workflow.store import delete_definition_yaml

        with patch("app.workflow.store.user_workflow_dir", return_value=tmp_path):
            result = delete_definition_yaml("nonexistent")

        assert result is False

    def test_delete_invalid_workflow_id_rejected(self, tmp_path: Path) -> None:
        from app.workflow.store import delete_definition_yaml

        with patch("app.workflow.store.user_workflow_dir", return_value=tmp_path):
            with pytest.raises(ValueError, match="invalid workflow_id"):
                delete_definition_yaml("has/slash")


class TestBuildRegistryScansBothDirs:
    def test_build_registry_scans_examples_and_user(self, tmp_path: Path) -> None:
        from app.workflow.cli import build_registry

        examples_dir = tmp_path / "examples"
        user_dir = tmp_path / "user"
        examples_dir.mkdir()
        user_dir.mkdir()

        user_yaml = _EXAMPLE_YAML.replace("example_wf", "user_wf").replace("example workflow", "user workflow")
        (examples_dir / "example.yaml").write_text(_EXAMPLE_YAML.lstrip(), encoding="utf-8")
        (user_dir / "user.yaml").write_text(user_yaml.lstrip(), encoding="utf-8")

        registry = build_registry(examples_dir, user_dir=user_dir)
        assert registry.has_workflow("example_wf")
        assert registry.has_workflow("user_wf")

    def test_build_registry_empty_user_dir_ok(self, tmp_path: Path) -> None:
        from app.workflow.cli import build_registry

        examples_dir = tmp_path / "examples"
        user_dir = tmp_path / "user"
        examples_dir.mkdir()
        user_dir.mkdir()

        (examples_dir / "example.yaml").write_text(
            _EXAMPLE_YAML.replace("example_wf", "only_example").lstrip(), encoding="utf-8"
        )

        registry = build_registry(examples_dir, user_dir=user_dir)
        assert registry.has_workflow("only_example")
        assert not registry.has_workflow("nonexistent")

    def test_build_registry_corrupted_yaml_fails_fast(self, tmp_path: Path) -> None:
        """S16: corrupted YAML in user_dir triggers fail-fast ValueError."""
        from app.workflow.cli import build_registry

        examples_dir = tmp_path / "examples"
        user_dir = tmp_path / "user"
        examples_dir.mkdir()
        user_dir.mkdir()

        (examples_dir / "example.yaml").write_text(_EXAMPLE_YAML.lstrip(), encoding="utf-8")

        corrupted_yaml = _EXAMPLE_YAML.replace("example_wf", "corrupted") + "invalid_yaml_content: [unclosed\n"
        (user_dir / "corrupted.yaml").write_text(corrupted_yaml.lstrip(), encoding="utf-8")

        with pytest.raises(ValueError, match=r"failed to load workflow definition from .*corrupted\.yaml"):
            build_registry(examples_dir, user_dir=user_dir)


class TestStoreUsesOnlySafeYaml:
    def test_no_unsafe_yaml_calls(self) -> None:
        import inspect
        import re

        from app.workflow import store

        source = inspect.getsource(store)
        assert "safe_dump" in source

        unsafe_dump = re.findall(r"yaml\.dump\s*\(", source)
        assert not unsafe_dump, "Found unsafe yaml.dump() calls in store.py"
        unsafe_load = re.findall(r"yaml\.load\s*\(", source)
        assert not unsafe_load, "Found unsafe yaml.load() calls in store.py"


def test_offline_save_propagates_mirror_failure(tmp_path: Path) -> None:
    """The no-DB port must not claim success for a failed disk write."""
    with (
        patch.object(store, "user_workflow_dir", return_value=tmp_path),
        patch.object(store, "_atomic_write", side_effect=OSError("disk full")),
        pytest.raises(OSError, match="disk full"),
    ):
        store.save_definition(_make_definition())


class TestKindImmutability:
    """A stored kind never changes; deleting the row is the only way to re-choose it."""

    def test_absent_row_allows_any_kind(self) -> None:
        assert store._kind_immutability_issue(None, _make_definition(kind="chat")) is None

    def test_matching_kind_is_accepted(self) -> None:
        assert store._kind_immutability_issue("task", _make_definition(kind="task")) is None

    @pytest.mark.parametrize(("stored", "submitted"), [("task", "chat"), ("chat", "task")])
    def test_kind_change_is_located_on_the_kind_field(self, stored: str, submitted: str) -> None:
        issue = store._kind_immutability_issue(stored, _make_definition(kind=submitted))
        assert issue is not None
        assert (issue.code, issue.path, issue.severity) == ("KIND_IMMUTABLE", ("kind",), Severity.error)
        assert stored in issue.message and submitted in issue.message

    def test_code_is_registered(self) -> None:
        assert "KIND_IMMUTABLE" in ISSUE_CODES

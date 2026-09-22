"""Shipped example YAMLs must be schema-2 DSL documents (spec-p1 §6 DoD).

The migrator was deleted by adjudication, so every tracked sample under
``app/workflow/config/examples`` is hand-written in the new DSL and must pass
save-phase validation with zero error-severity issues. These tests also lock the
samples' identity (workflow_id / kind / entry_point) and the R5 red line (no
plaintext credentials in a committed sample).

``config/user/*.yaml`` is gitignored runtime state (designer saves), so it is
deliberately not asserted on here.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.workflow.cli import build_registry
from app.workflow.dsl import WorkflowDefinition, load_dsl_from_yaml
from app.workflow.validation import (
    Phase,
    ValidationContext,
    check_structure,
    validate_definition,
)

pytestmark = pytest.mark.unit

EXAMPLES_DIR = (
    Path(__file__).resolve().parents[3] / "app" / "workflow" / "config" / "examples"
)

# workflow_id -> (kind, entry_point)；样例身份冻结，改名须同步本表。
EXPECTED_SHAPES: dict[str, tuple[str, str]] = {
    "demo_minimal": ("task", "greet"),
    "demo_http": ("task", "fetch"),
    "condition_branch_demo": ("task", "check"),
}

_PLAINTEXT_CREDENTIAL_RE = re.compile(
    r"^\s*(api_key|password|passwd|secret|token|access_key)\s*:", re.MULTILINE
)


def _sample_paths() -> list[Path]:
    return sorted(EXAMPLES_DIR.glob("*.yaml"))


def _load(path: Path) -> WorkflowDefinition:
    return load_dsl_from_yaml(path)


def test_sample_set_is_complete() -> None:
    """Guard against a glob typo silently emptying the parametrized cases."""
    assert [path.name for path in _sample_paths()] == [
        "condition_branch.yaml",
        "http_demo.yaml",
        "minimal.yaml",
    ]


@pytest.mark.parametrize("path", _sample_paths(), ids=lambda p: p.name)
def test_sample_loads_as_dsl(path: Path) -> None:
    """Every sample declares schema_version "2" and parses into the DSL model."""
    definition = _load(path)
    assert definition.schema_version == "2"
    assert definition.workflow_id


@pytest.mark.parametrize("path", _sample_paths(), ids=lambda p: p.name)
def test_sample_passes_save_phase_validation(path: Path) -> None:
    """Zero error-severity issues from the save-phase validation chain."""
    definition = _load(path)
    ctx = ValidationContext(phase=Phase.save)
    assert check_structure(definition, ctx) == []
    report = validate_definition(definition, ctx)
    assert report.ok, [(issue.code, issue.message) for issue in report.issues]


@pytest.mark.parametrize("path", _sample_paths(), ids=lambda p: p.name)
def test_sample_shape_is_frozen(path: Path) -> None:
    """Samples keep their documented identity: workflow_id / kind / entry_point."""
    definition = _load(path)
    assert definition.workflow_id in EXPECTED_SHAPES
    expected = EXPECTED_SHAPES[definition.workflow_id]
    assert (definition.kind, definition.entry_point) == expected
    assert definition.outputs, "kind=task requires a typed output contract"


@pytest.mark.parametrize("path", _sample_paths(), ids=lambda p: p.name)
def test_sample_declares_no_plaintext_credentials(path: Path) -> None:
    """R5: committed samples reference credentials via env/provider only."""
    text = path.read_text(encoding="utf-8")
    assert not _PLAINTEXT_CREDENTIAL_RE.search(text)
    for name, secret in _load(path).secrets.items():
        assert (secret.env is None) != (secret.provider is None), name


def test_samples_register_as_uncompiled() -> None:
    """Schema-2 samples land in the registry uncompiled set, never as v1 graphs."""
    registry = build_registry(EXAMPLES_DIR, user_dir=EXAMPLES_DIR / "absent")

    assert registry.list_workflows() == []
    assert set(registry.list_uncompiled()) == set(EXPECTED_SHAPES)
    for workflow_id in EXPECTED_SHAPES:
        assert registry.has_workflow(workflow_id) is False
        assert registry.get_uncompiled(workflow_id) is not None

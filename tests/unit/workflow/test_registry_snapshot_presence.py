"""Run audit snapshots preserve declared optional defaults without rewriting documents."""

import pytest
import yaml

from app.workflow.dsl import FieldDef, FieldType
from app.workflow.ports import RunContext
from app.workflow.registry import WorkflowRegistry
from tests.unit.workflow.p4_fixtures import leaf

pytestmark = pytest.mark.unit


def test_run_snapshot_preserves_omitted_null_zero_false_and_opaque_mapping_defaults() -> None:
    """The complete audit body keeps authored defaults and opaque JSON distinct."""
    definition = leaf()
    definition.inputs = [
        FieldDef(key="omitted"),
        FieldDef(key="explicit_null", default=None),
        FieldDef(key="zero", type=FieldType.int, default=0),
        FieldDef(key="false", type=FieldType.bool, default=False),
        FieldDef(key="nested", type=FieldType.object, fields=[FieldDef(key="inner")]),
    ]
    definition.config = {"opaque": {"default": None}}
    before = [field.model_fields_set.copy() for field in definition.inputs]
    ctx = WorkflowRegistry._build_run_context(
        definition, "presence-run", RunContext(run_id="presence-run", workflow_id="child")
    )
    snapshot = yaml.safe_load(ctx.definition_snapshot)
    fields = {field["key"]: field for field in snapshot["inputs"]}
    assert "default" not in fields["omitted"]
    assert fields["explicit_null"]["default"] is None
    assert fields["zero"]["default"] == 0
    assert fields["false"]["default"] is False
    assert "default" not in fields["nested"]["fields"][0]
    assert "default" not in snapshot["nodes"][0]["outputs"][0]
    assert snapshot["config"]["opaque"] == {"default": None}
    assert [field.model_fields_set for field in definition.inputs] == before

"""Store round-trip tests for the 5-table DSL persistence layer (TC-P1-04/06).

Exercises ``save_definition`` / ``load_definition`` / ``save_version_snapshot``
against an in-memory SQLite database (zero external services, R7): full-field
round-trip through the three definition tables, snapshot versioning, and the
immutable snapshot table's UNIQUE constraint.
"""

from collections.abc import Generator
import hashlib
from pathlib import Path

import pytest
import yaml
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.models.workflow_definition import (
    WorkflowDefinitionAsset,
    WorkflowEdgeAsset,
    WorkflowNodeAsset,
    WorkflowReferenceAsset,
    WorkflowVersionAsset,
)
from app.workflow.dsl import (
    ConditionOp,
    ConditionTree,
    Edge,
    FeaturesConfig,
    FieldDef,
    FieldType,
    MemoryConfig,
    Node,
    SecretRef,
    StateVar,
    WorkflowDefinition,
    load_dsl_from_yaml,
)
from app.workflow.snippet_models import _snippet_wire
from app.workflow.node_types import builtin_node_descriptor
from app.workflow.store import (
    backfill_workflows_from_disk,
    load_definition,
    save_definition,
    save_version_snapshot,
)

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("isolated_user_workflow_dir")]

_WORKFLOW_TABLES = [
    WorkflowDefinitionAsset.__table__,
    WorkflowNodeAsset.__table__,
    WorkflowEdgeAsset.__table__,
    WorkflowVersionAsset.__table__,
    WorkflowReferenceAsset.__table__,
]


@pytest.fixture()
def session() -> Generator[Session, None, None]:
    """Fresh in-memory SQLite session with only the workflow tables created."""
    engine = create_engine(
        "sqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(engine, tables=_WORKFLOW_TABLES)
    with Session(engine) as sess:
        yield sess
    engine.dispose()


def _sample_definition() -> WorkflowDefinition:
    """Definition exercising every persisted DSL field (kind=chat for memory)."""
    return WorkflowDefinition(
        workflow_id="rt_sample",
        kind="chat",
        name="Roundtrip Sample",
        description="full-field roundtrip",
        entry_point="classify",
        outputs=[
            FieldDef(
                key="answer",
                type=FieldType.str,
            ),
        ],
        features=FeaturesConfig(
            memory=MemoryConfig(enabled=True, strategy="window", window=10),
            streaming=True,
            timeout=120,
            allow_private_networks=False,
        ),
        config={"retries": 2},
        secrets={"api_key": SecretRef(env="API_KEY")},
        state={"accumulated": StateVar(type=FieldType.list, reducer="add")},
        max_cycles=7,
        ui_layout={"positions": {"classify": {"x": 1, "y": 2}}},
        nodes=[
            Node(
                key="classify",
                type="llm",
                name="Classify Intent",
                is_answer=True,
                inputs={"system_prompt": "you are a classifier", "user_prompt": "offline"},
                outputs=builtin_node_descriptor("llm").default_outputs,
            ),
            Node(
                key="fetch",
                type="http",
                config={"timeout": 5},
                inputs={"url": "https://offline.invalid", "method": "GET"},
                outputs=[
                    FieldDef(key="response", type=FieldType.object, fields=[FieldDef(key="label")]),
                    FieldDef(key="url"),
                    FieldDef(key="status_code", type=FieldType.int),
                ],
            ),
            Node(
                key="reply",
                type="python",
                inputs={"label": {"ref": ["nodes", "fetch", "outputs", "response", "label"]}},
                config={"code": "def main(label): return {'answer': label}"},
                outputs=[FieldDef(key="answer")],
            ),
        ],
        edges=[
            Edge(source="classify", target="fetch"),
            Edge(
                source="fetch",
                target="reply",
                condition=ConditionTree(
                    op=ConditionOp.eq,
                    left={"ref": ["state", "accumulated"]},
                    right="done",
                ),
                label="done_branch",
            ),
            Edge(source="reply", target="END"),
        ],
    )


def test_save_load_roundtrip_preserves_all_fields(session: Session) -> None:
    """Save -> load reconstructs an equal definition, every DSL field intact."""
    defn = _sample_definition()
    save_definition(defn, session=session)

    loaded = load_definition(session, defn.workflow_id)

    assert loaded == defn


def test_save_writes_three_tables_and_snapshot(session: Session) -> None:
    """Save persists the full parent row, node/edge child rows, and a v1 snapshot."""
    defn = _sample_definition()
    save_definition(defn, session=session)

    asset = session.get(WorkflowDefinitionAsset, defn.workflow_id)
    assert asset is not None
    assert asset.schema_version == "2"
    assert asset.kind == "chat"
    assert asset.name == "Roundtrip Sample"
    assert asset.status == "draft"
    assert asset.entry_point == "classify"
    assert asset.version == 1
    assert asset.inputs == []
    assert asset.outputs == [
        {
            "key": "answer",
            "type": "str",
            "required": True,
            "description": "",
            "fields": None,
        },
    ]
    assert asset.features["memory"] == {"enabled": True, "strategy": "window", "window": 10}
    assert asset.config == {"retries": 2}
    assert asset.secrets == {"api_key": {"env": "API_KEY", "provider": None}}
    assert asset.state == {"accumulated": {"type": "list", "default": None, "reducer": "add"}}
    assert asset.ui_layout == {"positions": {"classify": {"x": 1, "y": 2}}}
    assert asset.max_cycles == 7
    assert asset.body is not None
    assert asset.content_hash != ""

    nodes = list(session.exec(select(WorkflowNodeAsset)).all())
    assert len(nodes) == 3
    by_key = {n.name: n for n in nodes}
    classify = by_key["classify"]
    assert classify.label == "Classify Intent"
    assert classify.type == "llm"
    assert classify.inputs == {"system_prompt": "you are a classifier", "user_prompt": "offline"}
    assert classify.config == {}
    assert classify.outputs == [
        _snippet_wire(field) for field in builtin_node_descriptor("llm").default_outputs
    ]
    assert classify.is_answer is True
    fetch = by_key["fetch"]
    assert fetch.type == "http"
    assert fetch.config == {"timeout": 5}
    assert fetch.is_answer is False

    edges = list(session.exec(select(WorkflowEdgeAsset)).all())
    assert len(edges) == 3
    cond_edge = next(e for e in edges if e.target == "reply")
    assert cond_edge.source == "fetch"
    assert cond_edge.label == "done_branch"
    assert cond_edge.condition == {
        "op": "eq",
        "left": {"ref": ["state", "accumulated"]},
        "right": "done",
    }

    snapshots = list(session.exec(select(WorkflowVersionAsset)).all())
    assert len(snapshots) == 1
    assert snapshots[0].version == 1
    assert snapshots[0].body == asset.body
    assert snapshots[0].body_hash == asset.content_hash


def test_save_writes_disk_mirror_loadable_as_dsl(session: Session, isolated_user_workflow_dir: Path) -> None:
    """The YAML disk mirror round-trips through load_dsl_from_yaml."""
    defn = _sample_definition()
    target = save_definition(defn, session=session)

    assert target == isolated_user_workflow_dir / "rt_sample.yaml"
    assert load_dsl_from_yaml(target) == defn


def test_second_save_bumps_version_and_snapshots(session: Session) -> None:
    """Each save increments the parent version and inserts a snapshot row."""
    save_definition(_sample_definition(), session=session)
    defn2 = _sample_definition()
    defn2.name = "Roundtrip v2"
    save_definition(defn2, session=session)

    asset = session.get(WorkflowDefinitionAsset, defn2.workflow_id)
    assert asset is not None
    assert asset.version == 2

    snapshots = list(session.exec(select(WorkflowVersionAsset)).all())
    assert sorted(s.version for s in snapshots) == [1, 2]
    v2_snapshot = next(s for s in snapshots if s.version == 2)
    assert v2_snapshot.body == asset.body
    assert v2_snapshot.body_hash == asset.content_hash


def test_save_version_snapshot_inserts_next_version(session: Session) -> None:
    """save_version_snapshot computes max(version)+1 and updates the parent."""
    save_definition(_sample_definition(), session=session)

    snapshot = save_version_snapshot(
        session,
        "rt_sample",
        yaml.safe_dump(_sample_definition().model_dump(mode="json")),
        created_by="alice",
        comment="manual snapshot",
    )

    assert snapshot.version == 2
    assert yaml.safe_load(snapshot.body)["version"] == 2
    assert snapshot.created_by == "alice"
    assert snapshot.comment == "manual snapshot"

    asset = session.get(WorkflowDefinitionAsset, "rt_sample")
    assert asset is not None
    assert asset.version == 2  # redundant parent version update

    expected_hash = hashlib.sha256(snapshot.body.encode("utf-8")).hexdigest()
    assert snapshot.body_hash == expected_hash

    # Insert-only: another call produces version 3, never an update
    snapshot3 = save_version_snapshot(session, "rt_sample", snapshot.body)
    assert snapshot3.version == 3


def test_workflow_version_unique_constraint(session: Session) -> None:
    """UNIQUE(workflow_id, version) rejects duplicate snapshot rows."""
    save_definition(_sample_definition(), session=session)

    with pytest.raises(IntegrityError):
        session.add(
            WorkflowVersionAsset(
                workflow_id="rt_sample",
                version=1,
                body_hash="dup",
                body="duplicate",
            )
        )
        session.commit()
    session.rollback()


def test_load_missing_definition_raises_value_error(session: Session) -> None:
    """Loading an unknown workflow_id fails fast with ValueError."""
    with pytest.raises(ValueError, match="rt_missing"):
        load_definition(session, "rt_missing")


def test_load_corrupted_definition_raises_value_error(session: Session) -> None:
    """A parent row with no node rows fails fast instead of returning junk."""
    save_definition(_sample_definition(), session=session)

    for node in session.exec(select(WorkflowNodeAsset)).all():
        session.delete(node)
    session.commit()

    with pytest.raises(ValueError):
        load_definition(session, "rt_sample")


# ---------------------------------------------------------------------------
# Startup backfill: disk -> DB dispatch on schema_version
# ---------------------------------------------------------------------------

_DSL_YAML = """
schema_version: "2"
workflow_id: disk_dsl
kind: chat
name: Disk DSL
entry_point: ask
nodes:
  - key: ask
    type: llm
    is_answer: true
    inputs:
      user_prompt: "${sys.history_text}"
edges:
  - source: ask
    target: END
"""

_LEGACY_YAML = """
workflow_id: disk_legacy
entry_point: greet
nodes:
  - name: greet
    type: echo
    config:
      output: hello
edges:
  - source: greet
    target: END
state_schema:
  input:
    type: str
    description: user input
"""


def test_backfill_dispatches_dsl_file_to_three_tables(session: Session, isolated_user_workflow_dir: Path) -> None:
    """A schema-2 file on disk is imported through the DSL writer (columns + snapshot)."""
    (isolated_user_workflow_dir / "disk_dsl.yaml").write_text(_DSL_YAML, encoding="utf-8")

    assert backfill_workflows_from_disk(session) == 1

    asset = session.get(WorkflowDefinitionAsset, "disk_dsl")
    assert asset is not None
    assert asset.schema_version == "2"
    assert asset.kind == "chat"
    assert asset.name == "Disk DSL"

    nodes = list(session.exec(select(WorkflowNodeAsset)).all())
    assert [(n.name, n.type, n.inputs) for n in nodes] == [("ask", "llm", {"user_prompt": "${sys.history_text}"})]

    snapshots = list(session.exec(select(WorkflowVersionAsset)).all())
    assert [s.version for s in snapshots] == [1]

    assert load_definition(session, "disk_dsl") == load_dsl_from_yaml(isolated_user_workflow_dir / "disk_dsl.yaml")


def test_backfill_is_idempotent_across_restarts(session: Session, isolated_user_workflow_dir: Path) -> None:
    """A second startup imports nothing: orphans only, no version bump on unchanged content."""
    (isolated_user_workflow_dir / "disk_dsl.yaml").write_text(_DSL_YAML, encoding="utf-8")

    assert backfill_workflows_from_disk(session) == 1

    session.expire_all()
    assert backfill_workflows_from_disk(session) == 0

    asset = session.get(WorkflowDefinitionAsset, "disk_dsl")
    assert asset is not None
    assert asset.version == 1
    snapshots = list(session.exec(select(WorkflowVersionAsset)).all())
    assert [s.version for s in snapshots] == [1]


def test_backfill_skips_legacy_file(session: Session, isolated_user_workflow_dir: Path) -> None:
    """A non-schema-2 orphan file cannot be represented in the DSL store: skipped, not imported."""
    (isolated_user_workflow_dir / "disk_legacy.yaml").write_text(_LEGACY_YAML, encoding="utf-8")

    assert backfill_workflows_from_disk(session) == 0

    assert session.get(WorkflowDefinitionAsset, "disk_legacy") is None
    assert list(session.exec(select(WorkflowNodeAsset)).all()) == []
    assert list(session.exec(select(WorkflowVersionAsset)).all()) == []
    # The file itself stays untouched on disk for manual inspection
    assert (isolated_user_workflow_dir / "disk_legacy.yaml").exists()

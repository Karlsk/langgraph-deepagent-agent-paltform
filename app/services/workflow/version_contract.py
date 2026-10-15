"""Read the exact committed immutable I/O contract without acquiring runtime capabilities."""

import json

from collections.abc import Iterator
from contextlib import contextmanager

from pydantic_core import PydanticSerializationError
from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlmodel import Session, select

from app.models.workflow_definition import WorkflowVersionAsset
from app.schemas.workflow_editor import WorkflowVersionContract
from app.workflow.node_types import list_node_descriptors
from app.workflow.store import _load_version_definition, _VersionSnapshotInvalid


@contextmanager
def _contract_fact_reader(caller: Session) -> Iterator[Session]:
    """Own one read-only snapshot, leaving caller-local data and transactions untouched."""
    bind = caller.get_bind()
    engine = bind.engine if isinstance(bind, Connection) else bind
    with caller.no_autoflush:
        with engine.connect() as connection:
            if connection.dialect.name == "postgresql":
                connection = connection.execution_options(isolation_level="REPEATABLE READ")
            with connection.begin():
                if connection.dialect.name == "postgresql":
                    connection.execute(text("SET TRANSACTION READ ONLY"))
                with Session(connection, autoflush=False, join_transaction_mode="rollback_only") as reader:
                    try:
                        yield reader
                    finally:
                        reader.rollback()


def read_version_contract(session: Session, workflow_id: str, version: int) -> WorkflowVersionContract:
    """Validate hash/identity/schema with the shared loader and project only exact I/O."""
    with _contract_fact_reader(session) as reader:
        definition = _load_version_definition(reader, workflow_id, version)
        snapshot = reader.exec(
            select(WorkflowVersionAsset).where(
                WorkflowVersionAsset.workflow_id == workflow_id, WorkflowVersionAsset.version == version
            )
        ).one()
        try:
            contract = WorkflowVersionContract(
                workflow_id=definition.workflow_id,
                version=definition.version,
                schema_version=definition.schema_version,
                kind=definition.kind,
                status=definition.status,
                body_hash=snapshot.body_hash,
                inputs=definition.inputs,
                outputs=definition.outputs,
                descriptor_revision=list_node_descriptors().revision,
            )

            json.dumps(contract.model_dump(mode="python"), allow_nan=False)
        except (PydanticSerializationError, ValueError, TypeError, RecursionError):
            raise _VersionSnapshotInvalid("invalid workflow version contract") from None
        return contract

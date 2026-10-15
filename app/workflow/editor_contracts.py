"""Pure editor contracts. No HTTP, persistence or runtime dependencies (§4.21)."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.workflow.dsl import FieldType

_Segment = Annotated[str, Field(min_length=1)]


class VariableConsumer(BaseModel):
    """An explicit binding mode at an actual DSL value consumption site."""

    model_config = ConfigDict(extra="forbid")

    node_key: str = Field(min_length=1)
    field_path: list[_Segment] = Field(min_length=1)
    phase: Literal["input", "edge-condition", "loop-condition-initial", "loop-condition-late"]
    binding_mode: Literal["ref", "template"]


class VariableCandidate(BaseModel):
    """One declared path, with availability proved for a particular consumer."""

    model_config = ConfigDict(extra="forbid")

    path: list[str]
    label: str
    source: Literal["input", "node", "sys", "config", "meta", "state"]
    type: FieldType
    available: bool
    reason: str | None
    declaration_path: list[str]


class VariableCandidates(BaseModel):
    """A content-addressed projection, never a sample of runtime values."""

    model_config = ConfigDict(extra="forbid")

    revision: str
    entries: list[VariableCandidate]

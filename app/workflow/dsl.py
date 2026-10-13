"""Workflow DSL data model (spec-p1, CONTRACT v2 §4.1).

Pure data-contract layer: imports ONLY pydantic, stdlib, and yaml. This module
must not import any other module of this package (CONTRACT §3). Condition
evaluation lives in conditions.py / value_resolver.py (P2); structural checks
live in validation.py.
"""

from __future__ import annotations

import re
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

# Field keys (inputs/outputs/state) stay in the user-named slug namespace.
FIELD_KEY_RE: re.Pattern[str] = re.compile(r"^[a-z][a-z0-9_]*$")
# Node keys accept both the legacy slug form and lowercase uuid4; the frontend
# generates uuid keys that are immutable from the user's point of view.
NODE_KEY_RE: re.Pattern[str] = re.compile(
    r"^[a-z][a-z0-9_]*$|^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)


class FieldType(StrEnum):
    """Allowed field types for inputs/outputs/state declarations."""

    str = "str"
    int = "int"
    float = "float"
    bool = "bool"
    json = "json"
    list = "list"
    object = "object"


class FieldDef(BaseModel):
    """Typed input/output field declaration."""

    model_config = ConfigDict(extra="forbid")

    key: str
    type: FieldType = FieldType.str
    required: bool = True
    default: Any | None = None
    description: str = ""
    fields: list[FieldDef] | None = None  # only allowed for type=object

    @model_validator(mode="after")
    def _check_key_and_fields(self) -> FieldDef:
        if not FIELD_KEY_RE.fullmatch(self.key):
            raise ValueError(
                f"field key {self.key!r} must match {FIELD_KEY_RE.pattern}"
            )
        if self.fields is not None and self.type != FieldType.object:
            raise ValueError(
                f"field {self.key!r}: nested fields are only allowed for type=object, "
                f"got type={self.type}"
            )
        return self


class MemoryConfig(BaseModel):
    """Chat memory feature configuration (kind=chat only)."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    strategy: Literal["full", "window"] = "full"
    window: int | None = None  # required and >0 when strategy=window (check_structure)


class FeaturesConfig(BaseModel):
    """Workflow-level feature switches."""

    model_config = ConfigDict(extra="forbid")

    memory: MemoryConfig | None = None  # only allowed non-None for kind=chat
    streaming: bool = False  # capability bit, effective in P6
    timeout: int = 600  # seconds, >0
    allow_private_networks: bool = True


class SecretRef(BaseModel):
    """Secret reference: exactly one of env / provider."""

    model_config = ConfigDict(extra="forbid")

    env: str | None = None
    provider: str | None = None

    @model_validator(mode="after")
    def _exactly_one_source(self) -> SecretRef:
        if (self.env is None) == (self.provider is None):
            raise ValueError(
                "secret ref must set exactly one of env / provider"
            )
        return self


class StateVar(BaseModel):
    """Restricted global state variable declaration (V-19).

    The only write port is the assign node; parallel fan-out branches may
    only write `add` variables (STATE_PARALLEL_LAST).
    """

    model_config = ConfigDict(extra="forbid")

    type: FieldType = FieldType.str
    default: Any | None = None
    reducer: Literal["add", "last"] = "last"  # add requires type=list


class ConditionOp(StrEnum):
    """Condition operators supported by ConditionTree."""

    eq = "eq"
    ne = "ne"
    contains = "contains"
    not_contains = "not_contains"
    gt = "gt"
    ge = "ge"
    lt = "lt"
    le = "le"
    is_empty = "is_empty"
    not_empty = "not_empty"
    truthy = "truthy"
    in_ = "in"  # member named in_ (Python keyword); YAML value is still "in"
    not_in = "not_in"


UNARY_OPS: frozenset[str] = frozenset({"is_empty", "not_empty", "truthy"})


class ConditionTree(BaseModel):
    """Condition node: data defined here, evaluation in conditions.py (P2)."""

    model_config = ConfigDict(extra="forbid")

    op: ConditionOp
    left: Any  # unified value syntax (§4.3)
    right: Any | None = None

    @model_validator(mode="after")
    def _unary_has_no_right(self) -> ConditionTree:
        if self.op.value in UNARY_OPS and self.right is not None:
            raise ValueError(
                f"unary op {self.op.value} must not have a right operand"
            )
        return self


class Edge(BaseModel):
    """Directed edge between node keys (target may be the literal "END")."""

    model_config = ConfigDict(extra="forbid")

    source: str
    target: str  # node key or the literal "END"
    condition: ConditionTree | None = None
    label: str | None = None  # path_map stable key + canvas display


class Node(BaseModel):
    """A single workflow node declaration."""

    model_config = ConfigDict(extra="forbid")

    key: str  # slug or uuid4 (NODE_KEY_INVALID in check_structure); uuid keys are frontend-generated and immutable
    type: str  # kept as plain str: plugin types are unconstrained (R4)
    name: str = ""
    inputs: dict[str, Any] = Field(default_factory=dict)  # value syntax (P2)
    config: dict[str, Any] = Field(default_factory=dict)  # node-private static config
    outputs: list[FieldDef] = Field(default_factory=list)
    is_answer: bool = False  # chat Answer outlet marker (P5)


class WorkflowDefinition(BaseModel):
    """Top-level workflow DSL document (schema_version 2)."""

    model_config = ConfigDict(extra="ignore")  # tolerate annotation keys at top level

    schema_version: Literal["2"] = "2"
    workflow_id: str
    kind: Literal["chat", "task"] = "task"
    name: str = ""
    description: str = ""
    status: Literal["draft", "published"] = "draft"
    entry_point: str
    version: int = 1  # snapshot version, maintained by the store (PUT cannot set it)
    inputs: list[FieldDef] = Field(default_factory=list)  # only task allows non-empty
    outputs: list[FieldDef] = Field(default_factory=list)  # only task allows non-empty
    features: FeaturesConfig = Field(default_factory=FeaturesConfig)
    config: dict[str, Any] = Field(default_factory=dict)
    secrets: dict[str, SecretRef] = Field(default_factory=dict)
    state: dict[str, StateVar] = Field(default_factory=dict)  # restricted globals (V-19)
    max_cycles: int = Field(default=25, ge=1)  # dispatch cycle cap per cycle (V-21)
    nodes: list[Node] = Field(default_factory=list)
    edges: list[Edge] = Field(default_factory=list)
    ui_layout: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _keys_unique_and_nodes_present(self) -> WorkflowDefinition:
        if not self.nodes:
            raise ValueError("workflow definition must declare at least one node")
        keys = [node.key for node in self.nodes]
        if len(set(keys)) != len(keys):
            duplicates = sorted({key for key in keys if keys.count(key) > 1})
            raise ValueError(f"duplicate node keys found: {duplicates}")
        return self


def load_dsl_from_yaml(path: str | Path) -> WorkflowDefinition:
    """Load a workflow DSL document from a YAML file.

    Only yaml.safe_load is used (S16). Raises ValueError for a missing file,
    invalid YAML, a non-mapping document, or schema_version != "2";
    raises pydantic ValidationError on model constraint violations.
    """
    file_path = Path(path)
    if not file_path.exists():
        msg = f"workflow DSL file not found: {file_path}"
        raise ValueError(msg)
    try:
        with file_path.open(encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except yaml.YAMLError as exc:
        msg = f"failed to parse YAML file {file_path}: {exc}"
        raise ValueError(msg) from exc
    if not isinstance(data, dict):
        msg = f"expected mapping in YAML file {file_path}, got {type(data).__name__}"
        raise ValueError(msg)
    if data.get("schema_version") != "2":
        msg = (
            f"unsupported schema_version {data.get('schema_version')!r} in {file_path}: "
            "expected '2' (legacy schema 1 is not supported; recreate the definition)"
        )
        raise ValueError(msg)
    return WorkflowDefinition.model_validate(data)

"""Shared pure snippet contracts and declaration-preserving wire projection (P6-03)."""

from __future__ import annotations

import math
from copy import deepcopy
from typing import Annotated, Any, Literal, cast, override

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    GetJsonSchemaHandler,
    JsonValue,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import CoreSchema

from app.workflow.dsl import FIELD_KEY_RE, NODE_KEY_RE, Edge, FieldDef, FieldType, Node

JsonObject = dict[str, JsonValue]
_ReferencePath = Annotated[list[Annotated[str, Field(strict=True, min_length=1)]], Field(min_length=1, strict=True)]


def _strip_undeclared_defaults(source: Any, output: Any) -> None:
    """Walk complete matching projections; opaque JSON mappings are never declarations."""
    pending = [(source, output)]
    while pending:
        current, serialized = pending.pop()
        if isinstance(current, BaseModel) and isinstance(serialized, dict):
            if isinstance(current, FieldDef) and "default" not in current.model_fields_set:
                serialized.pop("default", None)
            pending.extend(
                (getattr(current, name), value)
                for name, value in serialized.items()
                if name in type(current).model_fields
            )
        elif isinstance(current, list) and isinstance(serialized, list):
            pending.extend(zip(current, serialized, strict=True))
        elif isinstance(current, dict) and isinstance(serialized, dict):
            pending.extend((current[name], value) for name, value in serialized.items() if name in current)


def _snippet_wire(value: BaseModel | JsonValue) -> JsonValue:
    """Return a full isolated JSON projection, preserving FieldDef default presence."""
    if isinstance(value, BaseModel):
        output = value.model_dump(mode="json")
        _strip_undeclared_defaults(value, output)
        return cast(JsonValue, output)
    return deepcopy(value)


class _SnippetModel(BaseModel):
    """Strict envelope with full declaration-preserving response serialization."""

    model_config = ConfigDict(extra="forbid")

    @classmethod
    @override
    def __get_pydantic_json_schema__(cls, schema: CoreSchema, handler: GetJsonSchemaHandler) -> JsonSchemaValue:
        """Keep the actual typed schema when projecting declaration presence."""
        # After-model validators wrap the model schema. Remove our wire
        # serializer along that wrapper chain, retaining all field schemas.
        cleaned: dict[str, Any] = dict(schema)
        current = cleaned
        while True:
            current.pop("serialization", None)
            inner = current.get("schema")
            if not isinstance(inner, dict):
                break
            current["schema"] = dict(inner)
            current = current["schema"]
        return handler(cast(CoreSchema, cleaned))

    @model_serializer(mode="wrap")
    def _preserve_declarations(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        # Snippet HTTP delivery is always a complete projection: no index selector
        # adapter or changes to the ordinary DSL serializer are involved.
        output = handler(self)
        _strip_undeclared_defaults(self, output)
        return output


def _check_fields_depth(fields: list[FieldDef] | list[SnippetFieldShape]) -> None:
    """Apply the frozen three-level declaration cap independently of JSON depth."""
    pending = [(field, 1) for field in fields]
    while pending:
        field, depth = pending.pop()
        if depth > 3:
            raise ValueError("FIELDS_DEPTH_INVALID: declaration depth exceeds 3")
        if field.fields:
            pending.extend((child, depth + 1) for child in field.fields)


class SnippetFieldShape(_SnippetModel):
    """A recursive declaration description with no defaults or runtime values."""

    key: str = Field(pattern=FIELD_KEY_RE.pattern)
    type: FieldType = FieldType.str
    required: bool = True
    fields: list[SnippetFieldShape] | None = None
    description: str = ""

    @model_validator(mode="after")
    def _check_shape(self) -> SnippetFieldShape:
        if self.fields is not None and self.type != FieldType.object:
            raise ValueError("nested fields require object type")
        _check_fields_depth([self])
        return self


class SnippetDependency(_SnippetModel):
    """One external full reference and its relative DSL use locations."""

    path: _ReferencePath
    type: FieldType | None
    fields: list[SnippetFieldShape] | None
    uses: list[_ReferencePath]


class SnippetBinding(_SnippetModel):
    """Explicitly redirect an external full path to a target full path."""

    source: _ReferencePath
    target: _ReferencePath


class SnippetLimits(_SnippetModel):
    """Positive deployment capacities supplied to the pure engine by its host."""

    request_bytes: int = Field(default=4194304, strict=True, gt=0)
    response_bytes: int = Field(default=4194304, strict=True, gt=0)
    nodes: int = Field(default=512, strict=True, gt=0)
    graph_nodes: int = Field(default=2048, strict=True, gt=0)
    graph_edges: int = Field(default=8192, strict=True, gt=0)
    json_depth: int = Field(default=64, strict=True, gt=0)


class SnippetNotice(_SnippetModel):
    """Sanitized diagnostic code, DSL field locator, and explanatory message."""

    code: str
    field: str
    message: str


class SnippetVariable(_SnippetModel):
    """Target variable metadata without values, defaults, or host secret sources."""

    path: _ReferencePath
    type: FieldType | None
    fields: list[SnippetFieldShape] | None
    scope: Literal["global", "loop_body"]
    loop_key: str | None = None


class SnippetOmittedEdge(_SnippetModel):
    """Boundary preview that omits the original condition expression."""

    source: str
    target: str
    label: str | None
    has_condition: bool = Field(strict=True)


class SnippetPatch(_SnippetModel):
    """Isolated copied components only, with no target global workflow fields."""

    nodes: list[Node] = Field(min_length=1)
    edges: list[Edge]
    layout: dict[str, JsonObject]

    @model_validator(mode="after")
    def _check_components(self) -> SnippetPatch:
        keys: set[str] = set()
        for node in self.nodes:
            if not NODE_KEY_RE.fullmatch(node.key) or len(node.key) > 128:
                raise ValueError("NODE_KEY_INVALID: invalid original node key")
            if node.key in keys:
                raise ValueError("NODE_KEY_DUP: duplicate snippet node key")
            keys.add(node.key)
            _check_fields_depth(node.outputs)
        if any(edge.source not in keys or edge.target not in keys for edge in self.edges):
            raise ValueError("GRAPH_TOPOLOGY_INVALID: snippet edge endpoint is not internal")
        if not self.layout.keys() <= keys:
            raise ValueError("layout keys must belong to snippet nodes")
        for record in self.layout.values():
            for axis in ("x", "y"):
                if axis in record:
                    coordinate = record[axis]
                    if (
                        isinstance(coordinate, bool)
                        or not isinstance(coordinate, (int, float))
                        or isinstance(coordinate, float) and not math.isfinite(coordinate)
                    ):
                        raise ValueError("layout coordinates must be finite numbers")
        return self


class _SnippetSource(_SnippetModel):
    """Informational origin; never a permissions or dependency credential."""

    workflow_id: str
    kind: Literal["task", "chat"]


class SnippetDocument(SnippetPatch):
    """Versioned portable snippet, reusing the ordinary DSL component classes."""

    format: Literal["workflow-snippet"]
    snippet_version: Annotated[int, Field(strict=True, ge=1, le=1)]
    schema_version: Literal["2"]
    source: _SnippetSource
    dependencies: list[SnippetDependency]

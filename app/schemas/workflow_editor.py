"""HTTP editor projections; engine DTOs remain in the pure workflow package."""

from __future__ import annotations

from typing import Any, Literal, cast, override

from pydantic import (
    ConfigDict,
    Field,
    GetJsonSchemaHandler,
    SerializationInfo,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import CoreSchema

from app.schemas.workflow_debug import _DebugModel, _strip_undeclared_defaults
from app.workflow.catalog import VariableCatalog
from app.workflow.dsl import FieldDef, FieldType, WorkflowDefinition
from app.workflow.editor_contracts import VariableCandidates, VariableConsumer


class _EditorModel(_DebugModel):
    model_config = ConfigDict(extra="forbid", strict=False)

    @classmethod
    @override
    def __get_pydantic_json_schema__(cls, schema: CoreSchema, handler: GetJsonSchemaHandler) -> JsonSchemaValue:
        """Keep field schemas through after-model validators as well as serializers."""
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


class WorkflowPreviewRequest(_EditorModel):
    """One document and, optionally, the exact field asking for candidates."""

    definition: WorkflowDefinition
    consumer: VariableConsumer | None = None
    accepted_types: list[FieldType] | None = None

    @model_validator(mode="after")
    def _consumer_required_for_types(self) -> WorkflowPreviewRequest:
        if self.accepted_types is not None and self.consumer is None:
            raise ValueError("accepted_types requires consumer")
        return self


class WorkflowValidationPreview(_EditorModel):
    """Lossless normalized definition and declaration-only editor projections."""

    definition: WorkflowDefinition
    catalog: VariableCatalog
    warnings: list[dict[str, Any]]
    candidates: VariableCandidates | None = None

    @model_serializer(mode="wrap")
    def _preview_wire(self, handler: SerializerFunctionWrapHandler, info: SerializationInfo) -> dict[str, Any]:
        data = handler(self)
        _strip_undeclared_defaults(self, data, info.include, info.exclude)
        if self.candidates is None:
            data.pop("candidates", None)
        return data


class WorkflowVersionContract(_EditorModel):
    """Exact snapshot I/O and identity, excluding prompts and credentials."""

    workflow_id: str
    version: int = Field(gt=0, strict=True)
    schema_version: Literal["2"]
    kind: Literal["task", "chat"]
    status: Literal["draft", "published"]
    body_hash: str
    inputs: list[FieldDef]
    outputs: list[FieldDef]
    descriptor_revision: str

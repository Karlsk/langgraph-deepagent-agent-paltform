"""Temporary node debug HTTP contracts and internal process projection (P6-02)."""

from typing import Any, Literal, cast, override

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    GetJsonSchemaHandler,
    SerializerFunctionWrapHandler,
    SerializationInfo,
    TypeAdapter,
    field_validator,
    model_serializer,
)

from pydantic.json_schema import JsonSchemaValue
from pydantic_core import CoreSchema

from app.workflow.dsl import FieldDef, WorkflowDefinition
from app.workflow.validation import _debug_definition_issues, _debug_json_safe

_INDEX_SERIALIZER = TypeAdapter(list[int])


def _merge_selectors(left: Any, right: Any) -> Any:
    """Combine Pydantic's __all__ and indexed nested selectors."""
    if left is None:
        return right
    if right is None:
        return left
    if left is True or right is True or left is ... or right is ...:
        return True
    if isinstance(left, set) and isinstance(right, set):
        return left | right
    if isinstance(left, dict) and isinstance(right, dict):
        result = dict(left)
        for key, value in right.items():
            result[key] = _merge_selectors(result.get(key), value)
        return result
    return right


def _child_selector(selector: Any, key: str | int, length: int | None = None) -> Any:
    if not isinstance(selector, dict):
        return None
    if length is None:
        return selector.get(key)
    common = selector.get("__all__")
    specific = selector.get(key)
    negative = selector.get(key - length) if isinstance(key, int) else None
    return _merge_selectors(_merge_selectors(common, specific), negative)


def _strip_undeclared_defaults(source: Any, serialized: Any, include: Any, exclude: Any) -> None:
    """Walk Pydantic's selected original indices, retaining list correspondence."""
    pending: list[tuple[Any, Any, Any, Any]] = [(source, serialized, include, exclude)]
    while pending:
        current, output, selected_include, selected_exclude = pending.pop()
        if isinstance(current, BaseModel) and isinstance(output, dict):
            if isinstance(current, FieldDef) and "default" not in current.model_fields_set:
                output.pop("default", None)
            pending.extend(
                (getattr(current, key), value, _child_selector(selected_include, key), _child_selector(selected_exclude, key))
                for key, value in output.items()
                if key in type(current).model_fields
            )
        elif isinstance(current, list) and isinstance(output, list):
            indices = _INDEX_SERIALIZER.dump_python(
                list(range(len(current))), include=selected_include, exclude=selected_exclude
            )
            pending.extend(
                (current[index], value, _child_selector(selected_include, index, len(current)),
                 _child_selector(selected_exclude, index, len(current)))
                for index, value in zip(indices, output, strict=True)
            )
        elif isinstance(current, dict) and isinstance(output, dict):
            pending.extend(
                (current[key], value, _child_selector(selected_include, key), _child_selector(selected_exclude, key))
                for key, value in output.items() if key in current
            )


class _DebugModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    @classmethod
    @override
    def __get_pydantic_json_schema__(cls, schema: CoreSchema, handler: GetJsonSchemaHandler) -> JsonSchemaValue:
        """Keep the original typed schema: serialization changes only optional presence."""
        return handler(cast(CoreSchema, {key: value for key, value in schema.items() if key != "serialization"}))

    @model_serializer(mode="wrap")
    def _preserve_declarations(
        self, handler: SerializerFunctionWrapHandler, info: SerializationInfo
    ) -> dict[str, Any]:
        # The public DSL dump intentionally materializes defaults. Debug wire
        # documents must retain whether each FieldDef actually declared one.
        data = handler(self)
        _strip_undeclared_defaults(self, data, info.include, info.exclude)
        return data


class DebugBinding(_DebugModel):
    """One required literal JSON value bound to an original reference path."""

    path: list[str] = Field(min_length=1)
    value: JsonValue

    @field_validator("path")
    @classmethod
    def _nonempty_segments(cls, value: list[str]) -> list[str]:
        if any(not segment for segment in value):
            raise ValueError("path segments must be nonempty")
        return value

    @field_validator("value", mode="before")
    @classmethod
    def _literal_json(cls, value: Any) -> Any:
        if not _debug_json_safe(value):
            raise ValueError("value must be finite JSON")
        return value


class _DebugHistoryMessage(_DebugModel):
    role: Literal["user", "assistant"]
    content: str


class DebugContext(_DebugModel):
    """Explicit simulation context; fields_set distinguishes absence from null."""

    iteration_index: int | None = Field(default=None, ge=0)
    iteration_item: JsonValue = None
    history: list[_DebugHistoryMessage] | None = None

    @field_validator("iteration_index", "history", mode="before")
    @classmethod
    def _present_not_null(cls, value: Any) -> Any:
        if value is None:
            raise ValueError("present context field cannot be null")
        return value

    @field_validator("iteration_item", mode="before")
    @classmethod
    def _finite_item(cls, value: Any) -> Any:
        if not _debug_json_safe(value):
            raise ValueError("iteration_item must be finite JSON")
        return value


class DebugPrepareRequest(_DebugModel):
    """The complete temporary draft to analyze without saving."""

    definition: WorkflowDefinition

    @field_validator("definition")
    @classmethod
    def _serializable_draft(cls, value: WorkflowDefinition) -> WorkflowDefinition:
        if _debug_definition_issues(value):
            raise ValueError("definition must support finite JSON serialization and isolated copies")
        return value


class DebugExecuteRequest(DebugPrepareRequest):
    """A pinned draft and literal samples for one isolated execution."""

    definition_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    bindings: list[DebugBinding] = Field(default_factory=list)
    context: DebugContext = Field(default_factory=DebugContext)


class DebugLimits(_DebugModel):
    """Positive deployment limits resolved for this request."""

    timeout_seconds: int = Field(gt=0)
    request_bytes: int = Field(gt=0)
    process_nodes: int = Field(gt=0)
    process_bytes: int = Field(gt=0)
    result_bytes: int = Field(gt=0)


class DebugRequirement(_DebugModel):
    """One original reference and the shortest actual binding path."""

    path: list[str]
    binding_path: list[str] | None
    type: str
    fields: list[FieldDef] | None
    required: bool
    source: Literal["binding", "definition", "host", "generated", "context"]
    uses: list[list[str]]
    has_default: bool
    default: JsonValue | None


class _DebugLoopContext(_DebugModel):
    loop_key: str
    mode: Literal["foreach", "while"]
    index_default: Literal[0] = 0
    item_required: bool


class DebugWarning(_DebugModel):
    """A sanitized code and DSL locator for a preparation warning."""

    code: str
    field: str
    message: str


class DebugPrepareResponse(_DebugModel):
    """Isolated normalized draft, input requirements and execution limits."""

    definition: WorkflowDefinition
    definition_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    base_version: int
    node_key: str
    node_type: str
    requirements: list[DebugRequirement]
    loop_context: _DebugLoopContext | None
    warnings: list[DebugWarning]
    limits: DebugLimits


class DebugProjectionIssue(_DebugModel):
    """A bounded display omission or truncation locator."""

    kind: Literal["text_truncated", "payload_omitted", "non_json_value"]
    path: list[str]


class DebugRunView(_DebugModel):
    """Projected root or pinned child run with actual parent linkage."""

    run_id: str
    workflow_id: str
    root_run_id: str
    parent_run_id: str | None
    parent_node_key: str | None
    kind: Literal["task", "chat"]
    mode: Literal["single_node"] = "single_node"
    base_version: int
    status: Literal["running", "success", "failed"]
    duration_ms: float | None
    error: str | None


class DebugNodeView(_DebugModel):
    """One node activation, including unfinished starts and execution identity."""

    run_id: str
    execution_id: str
    node_key: str
    node_type: str
    status: Literal["running", "success", "failed"]
    attempt: int
    iteration_index: int | None
    sub_run_id: str | None
    inputs: dict[str, JsonValue] | None
    outputs: dict[str, JsonValue] | None
    error: str | None
    duration_ms: float | None
    tokens: dict[str, int] | None
    meta: dict[str, JsonValue] | None


class DebugProcessSnapshot(_DebugModel):
    """Host internal aggregation; adds no fields to the HTTP result."""

    runs: list[DebugRunView] = Field(default_factory=list)
    nodes: list[DebugNodeView] = Field(default_factory=list)
    process_incomplete: bool = False
    process_reasons: list[Literal["record_limit", "byte_limit", "recorder_error"]] = Field(default_factory=list)
    projection_issues: list[DebugProjectionIssue] = Field(default_factory=list)


class DebugResult(DebugProcessSnapshot):
    """A terminal business outcome plus bounded request-local process data."""

    run_id: str
    workflow_id: str
    node_key: str
    node_type: str
    mode: Literal["single_node"] = "single_node"
    definition_source: Literal["temporary_draft"] = "temporary_draft"
    base_version: int
    definition_hash: str
    status: Literal["success", "failed"]
    failure_reason: Literal["EXECUTION_FAILED", "TIMEOUT"] | None
    outputs: dict[str, JsonValue] | None
    diagnostic_outputs: dict[str, JsonValue] | None
    error: str | None
    duration_ms: float
    result_omitted: bool = False

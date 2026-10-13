"""Pure node descriptor wire contracts; no runtime or host dependencies."""

from typing import Any, Literal
from pydantic import BaseModel, Field
from app.workflow.dsl import FieldDef, FieldType


class InputSlot(BaseModel):
    """One value-syntax input port."""

    accepted_types: list[FieldType] = Field(default_factory=list)
    required: bool = False
    supports_ref: bool = True
    supports_template: bool = True
    exclusive_with: list[str] = Field(default_factory=list)


class NodeCapabilities(BaseModel):
    """Static editor capabilities."""

    debug_supported: bool = False
    topology: Literal["ordinary", "loop"] = "ordinary"
    side_effects: bool = False


class NodeDescriptor(BaseModel):
    """Serializable node semantics, detached from constructor behavior."""

    type: str
    revision: str = ""
    config_schema: dict[str, Any] = Field(default_factory=dict)
    defaults: dict[str, Any] = Field(default_factory=dict)
    input_slots: dict[str, InputSlot] = Field(default_factory=dict)
    inputs_open: bool = True
    output_mode: Literal["fixed", "declared", "dependency", "response-schema"] = "declared"
    default_outputs: list[FieldDef] = Field(default_factory=list)
    capabilities: NodeCapabilities = Field(default_factory=NodeCapabilities)
    editor_hints: dict[str, Any] = Field(default_factory=dict)


class NodeDescriptorCollection(BaseModel):
    """Content-versioned collection used by the authenticated API."""

    revision: str
    node_types: list[NodeDescriptor]


class NodeStaticIssue(BaseModel):
    """Local issue whose path is relative to one node."""

    code: str
    path: tuple[str, ...]
    message: str


INPUT_PARAM_TYPES: dict[str, dict[str, frozenset[FieldType]]] = {
    "llm": {
        "system_prompt": frozenset({FieldType.str}),
        "user_prompt": frozenset({FieldType.str}),
        "messages": frozenset({FieldType.list, FieldType.json}),
    },
    "http": {
        "url": frozenset({FieldType.str}),
        "method": frozenset({FieldType.str}),
        "headers": frozenset({FieldType.object, FieldType.json}),
        "body": frozenset(FieldType),  # 请求体任意形状透传
        "params": frozenset({FieldType.object, FieldType.json}),
        "query": frozenset({FieldType.object, FieldType.json}),
    },
    "react": {
        "system_prompt": frozenset({FieldType.str}),
        "user_prompt": frozenset({FieldType.str}),
        "messages": frozenset({FieldType.list, FieldType.json}),
        "tools": frozenset({FieldType.list, FieldType.json}),
    },
}


DEFAULT_NODE_OUTPUTS: dict[str, list[FieldDef]] = {
    "llm": [
        FieldDef(key="response", type=FieldType.str),
        FieldDef(key="model", type=FieldType.str),
        FieldDef(
            key="tokens",
            type=FieldType.object,
            fields=[
                FieldDef(key="in", type=FieldType.int),
                FieldDef(key="out", type=FieldType.int),
                FieldDef(key="total", type=FieldType.int),
            ],
        ),
    ],
    "http": [
        FieldDef(key="status_code", type=FieldType.int),
        FieldDef(key="url", type=FieldType.str),
        FieldDef(key="response", type=FieldType.json),
    ],
    "react": [
        FieldDef(key="result", type=FieldType.str),
        FieldDef(key="messages", type=FieldType.list),
    ],
    "loop": [FieldDef(key="collected", type=FieldType.list)],
}

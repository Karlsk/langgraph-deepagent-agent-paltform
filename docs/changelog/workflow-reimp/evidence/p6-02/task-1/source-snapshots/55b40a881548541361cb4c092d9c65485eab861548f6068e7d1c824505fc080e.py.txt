"""Pure frozen loop configuration, shared by validation, state and execution.

The public nodes.loop_node.LoopConfig import remains an alias of this model.
Keeping the data model here avoids state -> node -> state behavioral cycles.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.workflow.dsl import ConditionTree, WorkflowDefinition


class LoopConfig(BaseModel):
    """Loop node configuration (CONTRACT §4.8, field set frozen)."""

    model_config = ConfigDict(extra="forbid")

    items: Any | None = None  # 值语法（list）；items/while 二选一必填
    while_: ConditionTree | None = Field(default=None, alias="while")
    body: list[str]  # 显式成员，非空不重复
    max_iterations: int = Field(default=100, ge=1)
    exit_when: ConditionTree | None = None
    check_before_first: bool = False
    parallel: bool = False
    max_concurrency: int = Field(default=5, ge=1)
    raise_on_max: bool = False

    @field_validator("body")
    @classmethod
    def _body_non_empty_and_unique(cls, value: list[str]) -> list[str]:
        """Reject an empty body and duplicated members (§5.1: explicit membership)."""
        if not value:
            msg = "loop body must declare at least one member"
            raise ValueError(msg)
        duplicates = sorted({key for key in value if value.count(key) > 1})
        if duplicates:
            msg = f"loop body members must be unique, got duplicates: {duplicates}"
            raise ValueError(msg)
        return value


def _parsed_loop_configs(defn: WorkflowDefinition) -> dict[str, LoopConfig]:
    """Return valid typed loop facts; validation owns malformed draft diagnostics."""
    configs: dict[str, LoopConfig] = {}
    for node in defn.nodes:
        if node.type != "loop":
            continue
        try:
            configs[node.key] = LoopConfig.model_validate(node.config)
        except ValidationError:
            continue
    return configs

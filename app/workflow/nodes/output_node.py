"""Formal task output bindings, resolved through the standard node template."""

from copy import deepcopy
from typing import Any, override

from app.workflow.dsl import FieldDef
from app.workflow.models import WorkflowValidationError
from app.workflow.node_configs import OutputConfig
from app.workflow.node_types import builtin_node_descriptor
from app.workflow.nodes.base import BaseNode
from app.workflow.nodes.factory import register_node_type
from app.workflow.ports import NodeDeps
from app.workflow.value_resolver import resolve_value
from app.workflow.var_pool import VarPool


class OutputNode(BaseNode):
    """Return every declared result binding without directly writing global channels."""

    def __init__(
        self,
        key: str,
        config: dict[str, Any],
        inputs: dict[str, Any] | None = None,
        outputs: list[FieldDef] | None = None,
        deps: NodeDeps | None = None,
    ) -> None:
        """Accept an empty config and the prepared binding contract."""
        cfg = OutputConfig.model_validate(config)
        super().__init__(key, "output", cfg.model_dump(), outputs, deps)
        self.inputs = deepcopy(inputs or {})
        self._audit_inputs = deepcopy(self.inputs)
        self.validate_config()

    @override
    def validate_config(self) -> None:
        """Every output declaration has one mandatory binding, regardless of required."""
        if {field.key for field in self.outputs} != self.inputs.keys():
            raise WorkflowValidationError(f"output node {self.key!r} requires one binding per declared field")

    @override
    def execute(self, pool: VarPool) -> dict[str, Any]:
        """Resolve all inputs; missing values are errors and never defaulted or dropped."""
        return {key: resolve_value(value, pool) for key, value in self.inputs.items()}


register_node_type("output", OutputNode, descriptor=builtin_node_descriptor("output"))

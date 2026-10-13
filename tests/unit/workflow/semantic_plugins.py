"""Explicit installed semantic plugins for editor/validation fixture documents."""
from typing import Any, override

from app.workflow.nodes.base import BaseNode
from app.workflow.nodes.factory import register_node_type
from app.workflow.node_types import get_node_descriptor
from app.workflow.ports import NodeDeps
from app.workflow.dsl import FieldDef
from app.workflow.var_pool import VarPool


class SemanticPlugin(BaseNode):
    """A registered, I/O-free plugin whose tests only consume declarations."""

    def __init__(self, key: str, config: dict[str, Any], inputs: dict[str, Any] | None = None, outputs: list[FieldDef] | None = None, deps: NodeDeps | None = None) -> None:
        """Keep the original uniform plugin construction contract."""
        super().__init__(key, 'semantic_fixture', config, outputs, deps)
        self.inputs = inputs or {}

    @override
    def validate_config(self) -> None:
        """No additional static rules for this legacy open plugin."""

    @override
    def execute(self, pool: VarPool) -> dict[str, Any]:
        """Prevent a declaration-only fixture from unexpectedly executing."""
        raise AssertionError('semantic fixture plugin must not execute')


def register_semantic_plugins(*names: str) -> None:
    """Install specific fixture types; never admit arbitrary unregistered types."""
    for name in names:
        if get_node_descriptor(name) is None:
            register_node_type(name, SemanticPlugin)

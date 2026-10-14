"""Pure generated output contracts, shared by validation, catalog and execution."""

from copy import deepcopy

from app.workflow.dsl import FieldDef, FieldType, Node
from app.workflow.node_configs import LLMConfig
from app.workflow.node_descriptors import DEFAULT_NODE_OUTPUTS


def llm_output_contract(config: LLMConfig) -> list[FieldDef]:
    """Derive the actual mode's business value and fixed model/usage metadata."""
    fields = deepcopy(DEFAULT_NODE_OUTPUTS["llm"])
    if config.output_mode == "structured":
        fields[0] = FieldDef(key="result", type=FieldType.object, fields=deepcopy(config.business_schema))
    return fields


def effective_node_outputs(node: Node, *, defaults: list[FieldDef]) -> list[FieldDef]:
    """Read a detached declaration; LLM declarations must match actual generation."""
    if node.type == "llm":
        fields = llm_output_contract(LLMConfig.model_validate(node.config))
        if node.outputs and node.outputs != fields:
            raise ValueError("LLM output declarations conflict with generation mode")
        return fields
    return deepcopy(node.outputs or defaults)

"""Current model-call omissions and mode contracts, independent of runtime clients."""

import math
from typing import Any

import pytest
from pydantic import ValidationError

from app.workflow.dsl import FieldDef, Node
from app.workflow.node_configs import LLMConfig, ReactConfig
from app.workflow.node_output_contracts import effective_node_outputs, llm_output_contract
from app.workflow.node_types import get_node_descriptor

pytestmark = pytest.mark.unit


def test_text_and_structured_contracts_are_exact_and_detached() -> None:
    """Mode selection changes the generated value contract, keeping metadata typed."""
    text = llm_output_contract(LLMConfig())
    assert [(f.key, f.type.value) for f in text] == [("response", "str"), ("model", "str"), ("tokens", "object")]
    fields = [FieldDef(key="summary"), FieldDef(key="count", type="int")]
    structured = llm_output_contract(LLMConfig(output_mode="structured", business_schema=fields))
    assert [(f.key, f.type.value) for f in structured] == [("result", "object"), ("model", "str"), ("tokens", "object")]
    assert [(f.key, f.type.value) for f in structured[0].fields or []] == [("summary", "str"), ("count", "int")]
    assert [(f.key, f.type.value) for f in structured[2].fields or []] == [("in", "int"), ("out", "int"), ("total", "int")]
    structured[0].fields[0].description = "changed"  # type: ignore[index]
    assert fields[0].description == ""


def test_structured_requires_fields_and_react_has_no_structured_configuration() -> None:
    """A mode label alone cannot promise structured generation or enable it for React."""
    with pytest.raises(ValidationError):
        LLMConfig(output_mode="structured")
    with pytest.raises(ValidationError):
        ReactConfig(output_mode="structured", business_schema=[{"key": "summary"}])
    assert LLMConfig(output_mode="text", business_schema=[FieldDef(key="summary")]).business_schema


def test_conflicting_explicit_llm_outputs_are_rejected() -> None:
    """User outputs cannot override the mode's actual generated fields."""
    with pytest.raises(ValueError):
        effective_node_outputs(Node(key="llm", type="llm", outputs=[FieldDef(key="summary")]), defaults=[])


@pytest.mark.parametrize("config_type", [LLMConfig, ReactConfig])
def test_unset_sampling_is_absent_and_explicit_zero_is_preserved(config_type: Any) -> None:
    """No fixed default/null should become a node override; numeric zero is explicit."""
    config = config_type()
    assert config.temperature is None
    assert not {"temperature", "max_tokens", "top_p"} & config.model_dump(exclude_unset=True).keys()
    config = config_type(temperature=0, max_tokens=0, top_p=0)
    assert {k: config.model_dump(exclude_unset=True)[k] for k in ("temperature", "max_tokens", "top_p")} == {"temperature": 0, "max_tokens": 0, "top_p": 0}
    descriptor = get_node_descriptor("llm" if config_type is LLMConfig else "react")
    assert descriptor is not None
    assert not {"temperature", "max_tokens", "top_p"} & descriptor.defaults.keys()


@pytest.mark.parametrize("config_type", [LLMConfig, ReactConfig])
@pytest.mark.parametrize("key", ["temperature", "max_tokens", "top_p"])
@pytest.mark.parametrize("value", [None, True, math.inf, math.nan, -1, "0"])
def test_explicit_invalid_sampling_is_rejected(config_type: Any, key: str, value: Any) -> None:
    """Null, coercions and nonfinite/negative values cannot masquerade as omissions."""
    with pytest.raises(ValidationError):
        config_type(**{key: value})


def test_schema_depth_and_duplicate_fields_are_rejected() -> None:
    """Business schema must be a uniquely named FieldDef tree within depth three."""
    for fields in (
        [{"key": "summary"}, {"key": "summary"}],
        [{"key": "a", "type": "object", "fields": [{"key": "b", "type": "object", "fields": [{"key": "c", "type": "object", "fields": [{"key": "d"}]}]}]}],
    ):
        with pytest.raises(ValidationError):
            LLMConfig(output_mode="structured", business_schema=fields)


def test_sampling_wire_schema_does_not_offer_null() -> None:
    """The public descriptor must not offer null that model admission rejects."""
    for model in (LLMConfig, ReactConfig):
        properties = model.model_json_schema()["properties"]
        for key in ("temperature", "max_tokens", "top_p"):
            assert "anyOf" not in properties[key]
            assert properties[key]["type"] in {"number", "integer"}
            assert properties[key].get("default", "missing") is not None

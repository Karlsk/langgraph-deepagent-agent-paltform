"""P6-03 HTTP envelopes; raw inputs retain declaration presence for later hashing."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field, model_validator

from app.workflow.snippet_models import (
    JsonObject,
    SnippetBinding,
    SnippetDependency,
    SnippetDocument,
    SnippetLimits,
    SnippetNotice,
    SnippetOmittedEdge,
    SnippetPatch,
    SnippetVariable,
    _SnippetModel,
)


class SnippetExportRequest(_SnippetModel):
    """The original source draft and an explicit selection, without normalization."""

    definition: JsonObject
    node_keys: list[Annotated[str, Field(strict=True, min_length=1)]] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_selection(self) -> SnippetExportRequest:
        if "END" in self.node_keys or len(set(self.node_keys)) != len(self.node_keys):
            raise ValueError("SNIPPET_SELECTION_INVALID: selection must be unique real nodes")
        return self


class SnippetPrepareRequest(_SnippetModel):
    """Raw target and snippet JSON; an empty target is an allowed editing state."""

    definition: JsonObject
    snippet: JsonObject
    bindings: list[SnippetBinding] = Field(default_factory=list)


class SnippetExportResponse(_SnippetModel):
    """Complete portable document, expanded selection, and boundary preview."""

    snippet: SnippetDocument
    selected_node_keys: list[str]
    expanded_node_keys: list[str]
    omitted_edges: list[SnippetOmittedEdge]
    warnings: list[SnippetNotice]
    limits: SnippetLimits


class SnippetPrepareResponse(_SnippetModel):
    """Ready or incomplete preparation, input identity, and value-free metadata."""

    ready_to_apply: bool = Field(strict=True)
    prepared: SnippetPatch | None
    key_mapping: dict[str, str]
    requirements: list[SnippetDependency]
    variables: list[SnippetVariable]
    remaining_dependencies: list[list[str]]
    blocking_issues: list[SnippetNotice]
    draft_issues: list[SnippetNotice]
    warnings: list[SnippetNotice]
    target_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    snippet_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    limits: SnippetLimits

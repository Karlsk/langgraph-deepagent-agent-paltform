"""Pure frozen node config models; original node modules re-export these same classes."""

from __future__ import annotations

import ast
from collections.abc import Mapping
from typing import Annotated, Any, Literal
from pydantic import ValidationError, BaseModel, ConfigDict, Field, field_validator, model_serializer, model_validator
from pydantic.json_schema import SkipJsonSchema
from app.workflow.dsl import FieldDef


RESERVED_GENERATION_PARAMETERS = frozenset(
    {
        "api_key",
        "openai_api_key",
        "anthropic_api_key",
        "model",
        "model_name",
        "base_url",
        "openai_api_base",
        "api_key_env",
        "base_url_env",
        "provider_ref",
        "max_retries",
        "retry_base_delay",
        "model_kwargs",
        "http_client",
        "http_async_client",
        "callbacks",
        "profile",
        "structured_output_method",
        "response_format",
        "structured_output_format",
    }
)
EXPLICIT_GENERATION_PARAMETERS = frozenset({"temperature", "max_tokens", "max_completion_tokens", "top_p"})


class _ModelCallConfig(BaseModel):
    """LLM node configuration (CONTRACT §4.8, S14 extra='forbid').

    Prompts live in ``inputs`` (V-13), not here. No plaintext api_key field
    exists (H6/ADR-008): secrets come from environment variables via
    api_key_env / base_url_env or llm_type defaults, or — when provider_ref is
    set — the host-injected ChatModelFactory (S20).
    """

    model_config = ConfigDict(extra="forbid")

    llm_type: Literal["openai", "anthropic"] = "openai"
    model_name: str = "gpt-4o-mini"
    base_url: str | None = None
    api_key_env: str | None = None  # 显式 env 名；未设置按 llm_type 取默认（AD-12）
    base_url_env: str | None = None
    temperature: Annotated[float, Field(ge=0.0, le=2.0, strict=True, allow_inf_nan=False)] | SkipJsonSchema[None] = (
        Field(default_factory=lambda: None)
    )
    max_tokens: Annotated[int, Field(ge=0, strict=True)] | SkipJsonSchema[None] = Field(default_factory=lambda: None)
    top_p: Annotated[float, Field(ge=0.0, le=1.0, strict=True, allow_inf_nan=False)] | SkipJsonSchema[None] = Field(
        default_factory=lambda: None
    )
    extra_params: dict[str, Any] = Field(default_factory=dict)
    max_retries: int = Field(default=3, ge=0)
    retry_base_delay: float = Field(default=1.0, gt=0)
    # "<provider_name>/<model_name>" reference only (S20). Credentials stay in the
    # provider store and are fetched by the injected factory at call time, so no
    # secret is ever persisted into config or YAML (H6).
    provider_ref: str | None = None

    @field_validator("temperature", "max_tokens", "top_p", mode="before")
    @classmethod
    def _explicit_sampling(cls, value: Any) -> Any:
        if value is None or isinstance(value, bool):
            raise ValueError("sampling overrides must be numbers; omit the key to use defaults")
        return value

    @model_serializer(mode="wrap")
    def _omit_sampling(self, handler: Any) -> dict[str, Any]:
        data = handler(self)
        for key in ("temperature", "max_tokens", "top_p"):
            if getattr(self, key) is None:
                data.pop(key, None)
        return data


class LLMConfig(_ModelCallConfig):
    """Task LLM generation mode and declarative business result schema."""

    output_mode: Literal["text", "structured"] = "text"
    business_schema: list[FieldDef] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_business_schema(self) -> LLMConfig:
        if self.output_mode == "structured" and not self.business_schema:
            raise ValueError("structured mode requires business fields")
        # result is the generated object root, counted in the shared depth limit.
        stack = [(self.business_schema, 2 if self.output_mode == "structured" else 1)]
        while stack:
            fields, depth = stack.pop()
            if depth > 3 or len({field.key for field in fields}) != len(fields):
                raise ValueError("business fields must be unique and within three levels including result")
            for field in fields:
                if field.fields:
                    stack.append((field.fields, depth + 1))
        return self


class ReactConfig(_ModelCallConfig):
    """React node configuration (§4.8: llm provider fields + iteration/tool config)."""

    max_iterations: int = Field(default=10, ge=1, le=100)
    mcp_servers: list[str] = Field(default_factory=list)


class OutputConfig(BaseModel):
    """Formal output bindings have no execution configuration."""

    model_config = ConfigDict(extra="forbid")


class HTTPConfig(BaseModel):
    """HTTP transport behavior (CONTRACT §4.8, S14 extra='forbid').

    Retry and mock are both explicit opt-in switches (S8/S9, H2): max_retries
    defaults to 0 (no retry) and mock_enabled defaults to False. Request shaping
    is not config — it lives in ``inputs`` under the unified value syntax.
    """

    model_config = ConfigDict(extra="forbid")

    timeout: float = Field(default=30.0, gt=0)
    max_retries: int = Field(default=0, ge=0)  # 默认不重试；显式开启（H2）
    retry_base_delay: float = Field(default=1.0, gt=0)
    retry_on_status: list[int] = Field(default_factory=lambda: [429, 500, 502, 503, 504])
    mock_enabled: bool = False  # 默认关闭；显式启用才生效（H2/H6）
    mock_responses: dict[str, str] | None = None
    verify_ssl: bool = False  # default False for internal networks with self-signed certs


class PythonConfig(BaseModel):
    """Python node configuration: ``code`` + ``sandboxed`` only (S14 extra="forbid")."""

    model_config = ConfigDict(extra="forbid")

    code: str
    sandboxed: bool = False

    @model_validator(mode="after")
    def _check_syntax(self) -> PythonConfig:
        """Reject code that does not parse (ValueError -> pydantic ValidationError)."""
        try:
            ast.parse(self.code)
        except SyntaxError as exc:
            msg = f"PythonConfig: code failed to parse: {exc.msg}"
            raise ValueError(msg) from exc
        return self


HTTP_METHODS: frozenset[str] = frozenset({"GET", "POST", "PUT", "DELETE"})
MESSAGE_ROLES: frozenset[str] = frozenset({"system", "user", "ai", "assistant"})


def _validate_model_resource_parameters(extra: Mapping[str, Any]) -> None:
    """Validate resource declarations independently of runtime credentials and node overrides."""
    forbidden = RESERVED_GENERATION_PARAMETERS - {"structured_output_method"}
    if forbidden & extra.keys() or {"max_tokens", "max_completion_tokens"} <= extra.keys():
        raise ValueError("model resource parameter conflicts with model assembly")
    sampling = {
        key: value
        for key, value in extra.items()
        if key in {"temperature", "top_p", "max_tokens", "max_completion_tokens"}
    }
    if "max_completion_tokens" in sampling:
        sampling["max_tokens"] = sampling.pop("max_completion_tokens")
    try:
        LLMConfig.model_validate(sampling)
    except ValidationError as exc:
        raise ValueError("model resource parameter is invalid") from exc
    if "structured_output_method" in extra and (
        not isinstance(extra["structured_output_method"], str)
        or extra["structured_output_method"] not in {"json", "json_schema"}
    ):
        raise ValueError("model resource parameter structured_output_method is invalid")

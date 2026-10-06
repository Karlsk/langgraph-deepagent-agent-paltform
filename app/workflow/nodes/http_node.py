"""HTTP node v2: value-syntax request inputs with explicit retry/mock switches.

CONTRACT §4.8: ``url/method/headers/body/params`` all live in ``inputs`` and go
through the unified value syntax (§4.3), so the v1 ``{key}`` placeholder
renderer, the ``body_template`` JSON string and the ``response_path`` extraction
are retired — ``response`` is a json black box (project it with a python node).
``HTTPConfig`` keeps transport behavior only: timeout, retry (S8; tenacity is the
single retry owner, AD-03), mock (S9; explicit switch — a miss raises
HTTPNodeError and never falls back to a real call) and verify_ssl. Logs carry
summaries only (S15/H6).

``allow_private_networks`` is not node config: it is the workflow-level
``features.allow_private_networks`` switch, threaded in by the composition root /
graph builder as a keyword-only constructor argument (spec-20 SSRF guard).

Dependency red-line: never import registry / graph_builder (nodes know nothing
about graphs); never import app.core.* (``app.workflow.security`` is the
sanctioned host adapter, AD-02).
"""

from __future__ import annotations

import json
import time
from collections.abc import Mapping
from typing import Any, NamedTuple, override

import httpx
import structlog
import tenacity
from pydantic import BaseModel, ConfigDict, Field
from tenacity import RetryError, Retrying, retry_if_exception, stop_after_attempt, wait_exponential

from app.workflow.dsl import FieldDef, FieldType
from app.workflow.models import ExecutionLog, HTTPNodeError, WorkflowValidationError
from app.workflow.nodes.base import BaseNode
from app.workflow.nodes.factory import register_node_type
from app.workflow.ports import NodeDeps
from app.workflow.security import validate_http_url
from app.workflow.value_resolver import resolve_value
from app.workflow.var_pool import VarPool

logger = structlog.get_logger(__name__)

_ALLOWED_METHODS: frozenset[str] = frozenset({"GET", "POST", "PUT", "DELETE"})
_DEFAULT_METHOD = "POST"

# A mock hit simulates a successful response, so its output carries status_code=200
# to stay structurally identical to the real branch.
_MOCK_HIT_STATUS_CODE = 200

DEFAULT_OUTPUTS: list[FieldDef] = [
    FieldDef(key="status_code", type=FieldType.int),
    FieldDef(key="url", type=FieldType.str),
    FieldDef(key="response", type=FieldType.json),
]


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


class _Request(NamedTuple):
    """One execution's request inputs, after the value syntax was resolved."""

    method: str
    url: str
    headers: dict[str, Any] | None
    body: Any
    params: dict[str, Any] | None


def _check_request_method(method: str, *, key: str) -> None:
    """Keep static and resolved method validation on the same formal allowlist."""
    if method not in _ALLOWED_METHODS:
        msg = f"HTTPNode '{key}': method {method!r} must be one of {sorted(_ALLOWED_METHODS)}"
        raise WorkflowValidationError(msg)


def _request_mapping(value: Any, name: str, *, key: str) -> dict[str, Any] | None:
    """Normalize an optional resolved request mapping without I/O."""
    if value is None:
        return None
    if not isinstance(value, Mapping):
        msg = f"HTTPNode '{key}': inputs.{name} must resolve to a mapping, got {type(value).__name__}"
        raise WorkflowValidationError(msg)
    return dict(value) or None


def _normalize_request(resolved: Mapping[str, Any], *, key: str) -> _Request:
    """Validate resolved HTTP fields without constructing a node or capability."""
    url = resolved.get("url")
    if not isinstance(url, str) or not url:
        msg = f"HTTPNode '{key}': inputs.url must resolve to a non-empty string, got {type(url).__name__}"
        raise WorkflowValidationError(msg)
    method = resolved.get("method", _DEFAULT_METHOD)
    if not isinstance(method, str):
        msg = f"HTTPNode '{key}': inputs.method must resolve to a string, got {type(method).__name__}"
        raise WorkflowValidationError(msg)
    _check_request_method(method, key=key)
    params = resolved.get("params")
    return _Request(
        method=method,
        url=url,
        headers=_request_mapping(resolved.get("headers"), "headers", key=key),
        body=resolved.get("body"),
        params=_request_mapping(resolved.get("query") if params is None else params, "params", key=key),
    )


class HTTPNode(BaseNode):
    """HTTP request node: value-syntax inputs, retry_on_status backoff, explicit mock."""

    def __init__(
        self,
        key: str,
        config: HTTPConfig | dict[str, Any],
        inputs: dict[str, Any],
        outputs: list[FieldDef] | None = None,
        deps: NodeDeps | None = None,
        *,
        allow_private_networks: bool = True,
    ) -> None:
        """Validate config shape and materialize the default outputs contract (§4.8)."""
        cfg = config if isinstance(config, HTTPConfig) else HTTPConfig(**config)
        contract = outputs if outputs is not None else [field.model_copy(deep=True) for field in DEFAULT_OUTPUTS]
        super().__init__(key, "http", cfg.model_dump(), contract, deps)
        self._http_config = cfg
        self.inputs = dict(inputs)
        self._allow_private_networks = allow_private_networks

    @override
    def validate_config(self) -> None:
        """Static checks: inputs.url present, literal method legal, mock responses set."""
        if "url" not in self.inputs:
            msg = f"HTTPNode '{self.key}': inputs.url is required (value syntax: literal, template or ref)"
            raise WorkflowValidationError(msg)
        method = self.inputs.get("method")
        if isinstance(method, str):
            self._check_method(method)
        if self._http_config.mock_enabled and not self._http_config.mock_responses:
            msg = f"HTTPNode '{self.key}': mock_enabled=True requires non-empty mock_responses"
            raise WorkflowValidationError(msg)

    @override
    def execute(self, pool: VarPool) -> dict[str, Any]:
        """Resolve inputs, take the mock or real branch and return the frozen outputs."""
        started = time.perf_counter()
        cfg = self._http_config
        request: _Request | None = None
        output: dict[str, Any] = {}
        try:
            request = self._resolve_request(pool)
            # mock 分支（仅 mock_enabled 显式启用）：命中即返回，未命中报错禁回退（S9）
            if cfg.mock_enabled:
                data = self._resolve_mock(request.method, request.url)
                status_code = _MOCK_HIT_STATUS_CODE
            else:
                # 真实分支：执行期 SSRF 守卫 + tenacity 按 retry_on_status 退避（S8）
                validate_http_url(request.url, allow_private_networks=self._allow_private_networks)
                response = self._send_with_retry(request)
                status_code = response.status_code
                data = self._parse_json(response.text, what="response body")
            output = {"status_code": status_code, "url": request.url, "response": data}
            self._log(request, output, (time.perf_counter() - started) * 1000, error=None)
        except Exception as exc:
            # 异常分支：记录后重抛（H2/R6，禁止死 except）
            self._log(request, output, (time.perf_counter() - started) * 1000, error=str(exc))
            logger.exception("http_node_execution_failed", node=self.key, error=str(exc))
            raise
        return output

    def _check_method(self, method: str) -> None:
        """Reject any method outside the allowed set (message names the node)."""
        _check_request_method(method, key=self.key)

    def _resolve_request(self, pool: VarPool) -> _Request:
        """Resolve every declared input through the value syntax and shape the request.

        ``query`` is an alias of ``params``, used when ``params`` is absent. An
        unknown inputs key is a save-time concern (``NODE_INPUTS_UNKNOWN_KEY``)
        and is simply not read here.
        """
        resolved = {name: resolve_value(value, pool) for name, value in self.inputs.items()}
        return _normalize_request(resolved, key=self.key)

    def _as_mapping(self, value: Any, name: str) -> dict[str, Any] | None:
        """Coerce a resolved headers/params value to a dict (None stays absent)."""
        return _request_mapping(value, name, key=self.key)

    def _send_once(self, request: _Request) -> httpx.Response:
        """One synchronous HTTP request (K10); retry ownership lives in tenacity (AD-03)."""
        cfg = self._http_config
        return httpx.request(
            request.method,
            request.url,
            headers=request.headers,
            json=request.body,
            params=request.params,
            timeout=cfg.timeout,
            verify=cfg.verify_ssl,
        )

    def _is_retryable(self, exc: BaseException) -> bool:
        """S8 predicate: only HTTPStatusError whose status hits retry_on_status retries."""
        return isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in self._http_config.retry_on_status

    def _send_with_retry(self, request: _Request) -> httpx.Response:
        """Send with tenacity exponential backoff on retry_on_status (AD-03, S8)."""
        cfg = self._http_config
        retrying = Retrying(
            stop=stop_after_attempt(cfg.max_retries + 1),
            wait=wait_exponential(multiplier=cfg.retry_base_delay),
            retry=retry_if_exception(self._is_retryable),
            reraise=True,
            # Dynamic nap reference so tests can monkeypatch tenacity.nap.sleep (AD-03)
            sleep=tenacity.nap.sleep,
        )
        result: httpx.Response | None = None
        try:
            for attempt in retrying:
                with attempt:
                    response = self._send_once(request)
                    response.raise_for_status()
                    result = response
            assert result is not None  # noqa: S101 — tenacity guarantees assignment on success
            return result
        except RetryError:
            raise  # unreachable with reraise=True, but satisfies the type checker
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            logger.exception(
                "http_node_request_failed", node=self.key, method=request.method, url=request.url, status_code=status
            )
            msg = (
                f"HTTPNode '{self.key}': {request.method} {request.url} failed with status {status} "
                f"after {cfg.max_retries + 1} attempts"
            )
            raise HTTPNodeError(msg) from exc
        except Exception as exc:
            logger.exception("http_node_request_failed", node=self.key, method=request.method, url=request.url)
            msg = (
                f"HTTPNode '{self.key}': {request.method} {request.url} failed after "
                f"{cfg.max_retries + 1} attempts: {exc}"
            )
            raise HTTPNodeError(msg) from exc

    def _resolve_mock(self, method: str, url: str) -> Any:
        """S9: look up "{METHOD} {url}" then "{url}"; a miss raises, never falls back."""
        responses = self._http_config.mock_responses or {}
        key = f"{method} {url}"
        raw = responses.get(key, responses.get(url))
        if raw is None:
            msg = f"HTTPNode '{self.key}': mock enabled but no mock_responses entry for '{key}' or '{url}'"
            raise HTTPNodeError(msg)
        return self._parse_json(raw, what=f"mock response for '{key}'")

    def _parse_json(self, raw: str, *, what: str) -> Any:
        """Decode a JSON document, naming the node and the payload kind on failure."""
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            msg = f"HTTPNode '{self.key}': {what} is not valid JSON: {exc}"
            raise HTTPNodeError(msg) from exc

    def _log(
        self,
        request: _Request | None,
        output: dict[str, Any],
        execution_time_ms: float,
        error: str | None,
    ) -> None:
        """Write an ExecutionLog carrying summaries only: no header values, no bodies (S15/H6)."""
        headers = request.headers if request else None
        self.log_execution(
            ExecutionLog(
                node_name=self.key,
                node_type=self.node_type,
                input_data={
                    "method": request.method if request else "",
                    "url": request.url if request else "",
                    "header_keys": sorted(headers) if headers else [],
                    "has_body": bool(request and request.body is not None),
                },
                output_data={
                    "status_code": output.get("status_code"),
                    "response_type": type(output.get("response")).__name__,
                },
                execution_time_ms=execution_time_ms,
                error=error,
            )
        )


# 模块底部自注册（CONTRACT §4.8；factory 内置分支作双保险）
register_node_type("http", HTTPNode)

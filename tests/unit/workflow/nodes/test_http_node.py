"""Unit tests for app.workflow.nodes.http_node v2 (spec-p2, CONTRACT §4.8 / §4.7).

v2 shape: ``url/method/headers/body/params`` all live in ``inputs`` and go through
the unified value syntax (``${}`` templates and ``{ref}`` leaves resolve against
the VarPool; a miss raises MissingRefError instead of leaving the placeholder in
place). ``HTTPConfig`` keeps transport behavior only (timeout / retry / mock /
verify_ssl). The v1 ``{key}`` renderer, ``body_template`` JSON string and
``response_path`` extraction are gone — ``response`` is a json black box.

Zero real network: traffic is served by ``httpx.MockTransport`` behind a
monkeypatched ``httpx.request``, DNS by a fixed table, sleeps by a recorder.
"""

from __future__ import annotations

import ipaddress
import json
import socket
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import httpx
import pytest
import tenacity
from pydantic import ValidationError

from app.workflow.dsl import FieldDef, FieldType
from app.workflow.models import (
    ContractMismatchError,
    HTTPNodeError,
    MissingRefError,
    WorkflowValidationError,
)
from app.workflow.nodes.base import set_run_collector
from app.workflow.nodes.http_node import DEFAULT_OUTPUTS, HTTPConfig, HTTPNode
from app.workflow.nodes.output_node import OutputNode

pytestmark = pytest.mark.unit

SECRET_VALUE = "Bearer super-secret-token-p2"  # noqa: S105 — dummy sentinel for H6 leak tests
BODY_SENTINEL = "body-sentinel-must-not-be-logged"
URL = "https://api.example.com/v1"
LOOPBACK_URL = "http://127.0.0.1/api"

_DNS_TABLE = {
    "api.example.com": "93.184.216.34",
    "example.com": "93.184.216.34",
    "internal.example.com": "10.0.0.8",
}


@pytest.fixture(autouse=True)
def mock_dns_resolution(monkeypatch: pytest.MonkeyPatch) -> None:
    """Serve every DNS lookup from a fixed table (zero real resolution, spec-20 guard)."""

    def fake_getaddrinfo(host: Any, port: Any, family: int = 0, type: int = 0, proto: int = 0, flags: int = 0) -> list:
        try:
            ip = str(ipaddress.ip_address(str(host)))
        except ValueError:
            ip = _DNS_TABLE.get(str(host), "")
            if not ip:
                raise socket.gaierror(f"cannot resolve {host}") from None
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0))]

    monkeypatch.setattr("app.workflow.security.socket.getaddrinfo", fake_getaddrinfo)


class FakeCollector:
    """Duck-typed run-level log collector (V-15/H3)."""

    def __init__(self) -> None:
        """Open an empty log list."""
        self.logs: list[Any] = []

    def add(self, log: Any) -> None:
        """Record one ExecutionLog."""
        self.logs.append(log)


@contextmanager
def collector() -> Iterator[FakeCollector]:
    """Install a run collector for the block and uninstall it afterwards."""
    fake = FakeCollector()
    set_run_collector(fake)
    try:
        yield fake
    finally:
        set_run_collector(None)


def make_node(
    inputs: dict[str, Any] | None = None,
    config: dict[str, Any] | None = None,
    outputs: list[FieldDef] | None = None,
    *,
    key: str = "http1",
    allow_private_networks: bool = True,
) -> HTTPNode:
    """Build an HTTPNode whose inputs default to a single literal url."""
    return HTTPNode(
        key=key,
        config=config or {},
        inputs={"url": URL, **(inputs or {})},
        outputs=outputs,
        allow_private_networks=allow_private_networks,
    )


def _state(key: str = "http1", /, **channels: Any) -> dict[str, Any]:
    state: dict[str, Any] = {
        "sys": {"trace_id": "tr-1", "run_id": "rn-1"},
        "input": {},
        "config": {},
        "secrets": {},
        "output": {},
        f"nodes__{key}__outputs": {},
        f"nodes__{key}__meta": {},
    }
    state.update(channels)
    return state


def run_node(node: HTTPNode, state: dict[str, Any] | None = None) -> dict[str, Any]:
    """Invoke the frozen §4.7 template against a channel-map state."""
    return node.build_runnable().invoke(state if state is not None else _state(node.key))


def outputs_of(result: dict[str, Any], key: str = "http1") -> dict[str, Any]:
    """Pull this node's private outputs channel out of a drain result."""
    return result[f"nodes__{key}__outputs"]


def counting_transport(handler: Any) -> tuple[httpx.MockTransport, dict[str, int]]:
    """Wrap a MockTransport handler with a call counter (zero-network assertions)."""
    counter = {"calls": 0}

    def wrapped(request: httpx.Request) -> httpx.Response:
        counter["calls"] += 1
        return handler(request)

    return httpx.MockTransport(wrapped), counter


def ok_transport(payload: Any = None) -> tuple[httpx.MockTransport, dict[str, int]]:
    """Transport answering 200 with ``payload`` (default: an empty object)."""
    return counting_transport(lambda request: httpx.Response(200, json={} if payload is None else payload))


def patch_httpx(monkeypatch: pytest.MonkeyPatch, transport: httpx.MockTransport) -> None:
    """Route http_node's httpx.request through a MockTransport-backed client."""

    def fake_request(method: str, url: str, **kwargs: Any) -> httpx.Response:
        kwargs.pop("timeout", None)
        kwargs.pop("verify", None)
        with httpx.Client(transport=transport) as client:
            return client.request(method, url, **kwargs)

    monkeypatch.setattr("app.workflow.nodes.http_node.httpx.request", fake_request)


def patch_sleep(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Monkeypatch tenacity.nap.sleep, returning the recorded delay sequence (AD-03)."""
    delays: list[float] = []
    monkeypatch.setattr(tenacity.nap, "sleep", lambda seconds: delays.append(seconds))
    return delays


def recording_transport(seen: dict[str, Any], payload: Any = None) -> tuple[httpx.MockTransport, dict[str, int]]:
    """Transport capturing method/url/headers/body of the last request into ``seen``."""

    def handler(request: httpx.Request) -> httpx.Response:
        seen["method"] = request.method
        seen["url"] = str(request.url)
        seen["headers"] = dict(request.headers)
        seen["body"] = request.read()
        return httpx.Response(200, json={} if payload is None else payload)

    return counting_transport(handler)


# ---------------------------------------------------------------------------
# HTTPConfig: transport behavior only (S14, v1 field retirement)
# ---------------------------------------------------------------------------


class TestConfig:
    def test_defaults_per_contract(self) -> None:
        """CONTRACT §4.8 defaults: timeout 30, no retry, mock off, ssl verify off."""
        cfg = HTTPConfig()
        assert cfg.timeout == 30.0
        assert cfg.max_retries == 0
        assert cfg.retry_base_delay == 1.0
        assert cfg.retry_on_status == [429, 500, 502, 503, 504]
        assert cfg.mock_enabled is False
        assert cfg.mock_responses is None
        assert cfg.verify_ssl is False

    @pytest.mark.parametrize(
        "legacy_field",
        ["url", "method", "headers", "body_template", "response_path", "allow_private_networks"],
    )
    def test_v1_fields_rejected(self, legacy_field: str) -> None:
        """v1 config fields are retired: extra='forbid' rejects each of them (S14)."""
        with pytest.raises(ValidationError):
            HTTPConfig(**{legacy_field: "x"})  # type: ignore[arg-type]

    def test_nonpositive_timeout_rejected(self) -> None:
        """Config timeout must stay > 0."""
        with pytest.raises(ValidationError):
            HTTPConfig(timeout=0)

    def test_negative_max_retries_rejected(self) -> None:
        """max_retries must stay >= 0."""
        with pytest.raises(ValidationError):
            HTTPConfig(max_retries=-1)


# ---------------------------------------------------------------------------
# Construction / static validation
# ---------------------------------------------------------------------------


class TestConstruction:
    def test_default_outputs_contract(self) -> None:
        """outputs=None materializes the frozen §4.8 triple."""
        assert [(f.key, f.type) for f in DEFAULT_OUTPUTS] == [
            ("status_code", FieldType.int),
            ("url", FieldType.str),
            ("response", FieldType.json),
        ]
        node = make_node()
        assert [(f.key, f.type) for f in node.outputs] == [(f.key, f.type) for f in DEFAULT_OUTPUTS]
        assert node.node_type == "http"
        assert node.config == HTTPConfig().model_dump()

    def test_declared_outputs_override_default(self) -> None:
        """An explicit object+fields response contract is kept as declared."""
        declared = [
            FieldDef(key="status_code", type=FieldType.int),
            FieldDef(key="url", type=FieldType.str),
            FieldDef(key="response", type=FieldType.object, fields=[FieldDef(key="ticket", type=FieldType.str)]),
        ]
        assert make_node(outputs=declared).outputs == declared

    def test_accepts_config_instance(self) -> None:
        """An HTTPConfig instance is used as-is."""
        cfg = HTTPConfig(timeout=5.0)
        node = HTTPNode(key="http1", config=cfg, inputs={"url": URL})
        assert node._http_config is cfg  # noqa: SLF001

    def test_v1_helpers_are_gone(self) -> None:
        """The v1 placeholder renderer / dot-path extractor no longer exist (§10 gates)."""
        node = make_node()
        assert not hasattr(node, "render_template")
        assert not hasattr(node, "_extract")

    def test_missing_url_input(self) -> None:
        """inputs.url is mandatory (it moved out of config in v2)."""
        node = HTTPNode(key="http1", config={}, inputs={"method": "GET"})
        with pytest.raises(WorkflowValidationError, match="url"):
            node.validate_config()

    def test_unknown_literal_method(self) -> None:
        """A literal method outside GET/POST/PUT/DELETE fails at validate time."""
        with pytest.raises(WorkflowValidationError, match="method"):
            make_node({"method": "FETCH"}).validate_config()

    def test_mock_enabled_without_responses(self) -> None:
        """mock_enabled=True requires a non-empty mock_responses map (S9/H2)."""
        with pytest.raises(WorkflowValidationError, match="mock_responses"):
            make_node(config={"mock_enabled": True}).validate_config()
        with pytest.raises(WorkflowValidationError, match="mock_responses"):
            make_node(config={"mock_enabled": True, "mock_responses": {}}).validate_config()

    def test_valid_returns_none(self) -> None:
        """validate_config is a raising check: a valid node returns None."""
        assert make_node().validate_config() is None


# ---------------------------------------------------------------------------
# Real branch: value syntax in, black-box json out
# ---------------------------------------------------------------------------


class TestRealBranch:
    def test_success_writes_private_channels(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """200 drains {status_code, url, response} plus a finished_at meta stamp."""
        transport, counter = ok_transport({"data": {"result": "ok"}})
        patch_httpx(monkeypatch, transport)
        state = _state(input={"token": "abc"})
        result = run_node(make_node(), state)
        assert counter["calls"] == 1
        assert outputs_of(result) == {"status_code": 200, "url": URL, "response": {"data": {"result": "ok"}}}
        assert set(result) == {"nodes__http1__outputs", "nodes__http1__meta"}
        assert result["nodes__http1__meta"]["finished_at"]
        # R3: the incoming state is never mutated
        assert state["input"] == {"token": "abc"}
        assert state["nodes__http1__outputs"] == {}

    def test_url_template_rendered_from_state(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """${input.tenant} interpolates into the url."""
        seen: dict[str, Any] = {}
        transport, _ = recording_transport(seen)
        patch_httpx(monkeypatch, transport)
        node = make_node({"url": "https://api.example.com/${input.tenant}/run", "method": "GET"})
        run_node(node, _state(input={"tenant": "t1"}))
        assert seen["url"] == "https://api.example.com/t1/run"

    def test_url_ref_is_type_faithful(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """{ref} leaves resolve through the pool, not through string rendering."""
        seen: dict[str, Any] = {}
        transport, _ = recording_transport(seen)
        patch_httpx(monkeypatch, transport)
        node = make_node({"url": {"ref": ["nodes", "prev", "outputs", "url"]}})
        state = _state(**{"nodes__prev__outputs": {"url": "https://api.example.com/from-ref"}})
        result = run_node(node, state)
        assert seen["url"] == "https://api.example.com/from-ref"
        assert outputs_of(result)["url"] == "https://api.example.com/from-ref"

    def test_method_defaults_to_post(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """No method declared -> POST (v1 default preserved)."""
        seen: dict[str, Any] = {}
        transport, _ = recording_transport(seen)
        patch_httpx(monkeypatch, transport)
        run_node(make_node())
        assert seen["method"] == "POST"

    def test_headers_and_body_value_syntax(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Header templates render; a structured body keeps ref types (no JSON string)."""
        seen: dict[str, Any] = {}
        transport, _ = recording_transport(seen)
        patch_httpx(monkeypatch, transport)
        node = make_node(
            {
                "headers": {"Authorization": "Bearer ${input.token}"},
                "body": {"who": "${input.name}", "count": {"ref": ["input", "count"]}},
            }
        )
        run_node(node, _state(input={"token": "t-123", "name": "alice", "count": 3}))
        assert seen["headers"]["authorization"] == "Bearer t-123"
        assert json.loads(seen["body"]) == {"who": "alice", "count": 3}

    def test_params_become_query_string(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """inputs.params is sent as query string; outputs.url stays the declared url."""
        seen: dict[str, Any] = {}
        transport, _ = recording_transport(seen)
        patch_httpx(monkeypatch, transport)
        node = make_node({"method": "GET", "params": {"q": {"ref": ["nodes", "ask", "outputs", "response"]}}})
        state = _state(**{"nodes__ask__outputs": {"response": "beta"}})
        result = run_node(node, state)
        assert seen["url"] == f"{URL}?q=beta"
        assert outputs_of(result)["url"] == URL

    def test_query_is_params_alias(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """inputs.query is accepted as an alias when params is absent."""
        seen: dict[str, Any] = {}
        transport, _ = recording_transport(seen)
        patch_httpx(monkeypatch, transport)
        run_node(make_node({"method": "GET", "query": {"page": 2}}))
        assert seen["url"] == f"{URL}?page=2"

    def test_unresolved_template_raises_missing_ref(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A ${} miss raises instead of passing through, before any request (H2)."""
        transport, counter = ok_transport()
        patch_httpx(monkeypatch, transport)
        node = make_node({"url": "https://api.example.com/${input.absent}"})
        with pytest.raises(MissingRefError):
            run_node(node)
        assert counter["calls"] == 0

    def test_runtime_method_mismatch_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A method resolved from a ref is still checked against the allowed set."""
        transport, counter = ok_transport()
        patch_httpx(monkeypatch, transport)
        node = make_node({"method": {"ref": ["input", "method"]}})
        with pytest.raises(WorkflowValidationError, match="method"):
            run_node(node, _state(input={"method": "FETCH"}))
        assert counter["calls"] == 0

    def test_empty_url_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """An empty resolved url is rejected before the request."""
        transport, counter = ok_transport()
        patch_httpx(monkeypatch, transport)
        with pytest.raises(WorkflowValidationError, match="url"):
            run_node(make_node({"url": ""}))
        assert counter["calls"] == 0

    def test_declared_outputs_gate_enforced(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Narrowing the declared contract trips the frozen §4.7 outputs gate."""
        transport, _ = ok_transport()
        patch_httpx(monkeypatch, transport)
        node = make_node(
            outputs=[FieldDef(key="status_code", type=FieldType.int), FieldDef(key="url", type=FieldType.str)]
        )
        with pytest.raises(ContractMismatchError, match="unexpected keys"):
            run_node(node)


# ---------------------------------------------------------------------------
# Mock branch (S9): explicit switch, a miss never falls back
# ---------------------------------------------------------------------------


class TestMockBranch:
    def test_hit_method_url_key(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """'{METHOD} {url}' hit returns the parsed mock body with status_code 200."""
        transport, counter = ok_transport({"real": True})
        patch_httpx(monkeypatch, transport)
        node = make_node(
            config={"mock_enabled": True, "mock_responses": {f"POST {URL}": '{"data": {"result": "mocked"}}'}}
        )
        result = run_node(node)
        assert counter["calls"] == 0
        assert outputs_of(result) == {"status_code": 200, "url": URL, "response": {"data": {"result": "mocked"}}}

    def test_hit_bare_url_fallback_key(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The bare url key is used when no '{METHOD} {url}' entry exists."""
        transport, counter = ok_transport()
        patch_httpx(monkeypatch, transport)
        node = make_node(config={"mock_enabled": True, "mock_responses": {URL: '{"ok": true}'}})
        assert outputs_of(run_node(node))["response"] == {"ok": True}
        assert counter["calls"] == 0

    def test_miss_raises_without_fallback(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A mock miss raises HTTPNodeError and never issues a real call (S9/H6)."""
        transport, counter = ok_transport({"real": True})
        patch_httpx(monkeypatch, transport)
        node = make_node(config={"mock_enabled": True, "mock_responses": {"GET https://other.example.com": "{}"}})
        with pytest.raises(HTTPNodeError, match="mock"):
            run_node(node)
        assert counter["calls"] == 0

    def test_disabled_ignores_mock_responses(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """mock_enabled=False takes the real branch even with mock_responses set."""
        transport, counter = ok_transport({"real": True})
        patch_httpx(monkeypatch, transport)
        node = make_node(config={"mock_enabled": False, "mock_responses": {f"POST {URL}": '{"mocked": true}'}})
        assert outputs_of(run_node(node))["response"] == {"real": True}
        assert counter["calls"] == 1

    def test_invalid_mock_payload_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A non-JSON mock payload names the node instead of leaking a bare decode error."""
        transport, counter = ok_transport()
        patch_httpx(monkeypatch, transport)
        node = make_node(config={"mock_enabled": True, "mock_responses": {URL: "not-json"}})
        with pytest.raises(HTTPNodeError, match="http1"):
            run_node(node)
        assert counter["calls"] == 0

    def test_mock_skips_ssrf_guard(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The guard is execution-time and real-branch only: mock hits stay offline."""
        transport, counter = ok_transport()
        patch_httpx(monkeypatch, transport)
        node = make_node(
            {"url": LOOPBACK_URL, "method": "GET"},
            config={"mock_enabled": True, "mock_responses": {f"GET {LOOPBACK_URL}": '{"status": "mocked"}'}},
            allow_private_networks=False,
        )
        assert outputs_of(run_node(node))["response"] == {"status": "mocked"}
        assert counter["calls"] == 0


# ---------------------------------------------------------------------------
# SSRF guard (spec-20) threading
# ---------------------------------------------------------------------------


class TestSsrfGuard:
    def test_private_network_blocked_when_disabled(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """allow_private_networks=False rejects a loopback target before sending."""
        transport, counter = ok_transport()
        patch_httpx(monkeypatch, transport)
        node = make_node({"url": LOOPBACK_URL}, allow_private_networks=False)
        with pytest.raises(WorkflowValidationError, match="private"):
            run_node(node)
        assert counter["calls"] == 0

    def test_private_network_allowed_by_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The permissive default reaches the transport for internal targets."""
        transport, counter = ok_transport({"ok": True})
        patch_httpx(monkeypatch, transport)
        node = make_node({"url": "http://internal.example.com/api"})
        assert outputs_of(run_node(node))["status_code"] == 200
        assert counter["calls"] == 1

    def test_non_http_scheme_rejected(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Only http/https schemes pass the guard, whatever the switch says."""
        transport, counter = ok_transport()
        patch_httpx(monkeypatch, transport)
        node = make_node({"url": "file:///etc/passwd"})
        with pytest.raises(WorkflowValidationError, match="scheme"):
            run_node(node)
        assert counter["calls"] == 0


# ---------------------------------------------------------------------------
# Retry (AD-03 / S8): tenacity is the single retry owner
# ---------------------------------------------------------------------------


class TestRetry:
    def test_retry_on_500_then_success(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Two 500s then 200 succeeds with exponential delays [1, 2]."""
        delays = patch_sleep(monkeypatch)
        responses = iter(
            [
                httpx.Response(500, json={"err": 1}),
                httpx.Response(500, json={"err": 2}),
                httpx.Response(200, json={"ok": True}),
            ]
        )
        transport, counter = counting_transport(lambda request: next(responses))
        patch_httpx(monkeypatch, transport)
        result = run_node(make_node(config={"max_retries": 2}))
        assert counter["calls"] == 3
        assert outputs_of(result)["response"] == {"ok": True}
        assert delays == [1.0, 2.0]

    def test_no_retry_by_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """max_retries=0: one request, then HTTPNodeError naming the status."""
        delays = patch_sleep(monkeypatch)
        transport, counter = counting_transport(lambda request: httpx.Response(500, json={}))
        patch_httpx(monkeypatch, transport)
        with pytest.raises(HTTPNodeError, match="500"):
            run_node(make_node())
        assert counter["calls"] == 1
        assert delays == []

    def test_non_retryable_status_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A 404 outside retry_on_status raises immediately."""
        delays = patch_sleep(monkeypatch)
        transport, counter = counting_transport(lambda request: httpx.Response(404, json={}))
        patch_httpx(monkeypatch, transport)
        with pytest.raises(HTTPNodeError, match="404"):
            run_node(make_node(config={"max_retries": 3}))
        assert counter["calls"] == 1
        assert delays == []

    def test_retry_exhausted_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Always-500 with max_retries=2 exhausts after 3 attempts."""
        delays = patch_sleep(monkeypatch)
        transport, counter = counting_transport(lambda request: httpx.Response(500, json={}))
        patch_httpx(monkeypatch, transport)
        with pytest.raises(HTTPNodeError, match="3 attempts"):
            run_node(make_node(config={"max_retries": 2}))
        assert counter["calls"] == 3
        assert delays == [1.0, 2.0]

    def test_custom_retry_base_delay(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """retry_base_delay scales the backoff sequence."""
        delays = patch_sleep(monkeypatch)
        responses = iter([httpx.Response(503, json={}), httpx.Response(503, json={}), httpx.Response(200, json={})])
        transport, _ = counting_transport(lambda request: next(responses))
        patch_httpx(monkeypatch, transport)
        run_node(make_node(config={"max_retries": 2, "retry_base_delay": 0.5}))
        assert delays == [0.5, 1.0]

    def test_custom_retry_on_status(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """retry_on_status is honored verbatim: a listed 418 is retried."""
        delays = patch_sleep(monkeypatch)
        transport, counter = counting_transport(lambda request: httpx.Response(418, json={}))
        patch_httpx(monkeypatch, transport)
        with pytest.raises(HTTPNodeError, match="418"):
            run_node(make_node(config={"max_retries": 2, "retry_on_status": [418]}))
        assert counter["calls"] == 3
        assert delays == [1.0, 2.0]

    def test_transport_error_not_retried(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The predicate is status-code only: a connect error surfaces at once."""
        delays = patch_sleep(monkeypatch)

        def failing(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("connection refused")

        transport, counter = counting_transport(failing)
        patch_httpx(monkeypatch, transport)
        with pytest.raises(HTTPNodeError, match="http1"):
            run_node(make_node(config={"max_retries": 2}))
        assert counter["calls"] == 1
        assert delays == []

    def test_non_json_body_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A 200 with a non-JSON body fails the json outputs contract explicitly."""
        transport, _ = counting_transport(lambda request: httpx.Response(200, text="plain text"))
        patch_httpx(monkeypatch, transport)
        with pytest.raises(HTTPNodeError, match="not valid JSON"):
            run_node(make_node())


# ---------------------------------------------------------------------------
# Logs: summary only, no secret / body leak (S15/H6)
# ---------------------------------------------------------------------------


class TestLogging:
    def test_success_log_is_summary_only(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """One log per run: method + url in, status + response type out."""
        transport, _ = ok_transport({"data": BODY_SENTINEL})
        patch_httpx(monkeypatch, transport)
        node = make_node({"headers": {"Authorization": SECRET_VALUE}})
        with collector() as fake:
            run_node(node)
        assert len(fake.logs) == 1
        log = fake.logs[0]
        assert log.node_name == "http1"
        assert log.node_type == "http"
        assert log.input_data == {
            "method": "POST",
            "url": URL,
            "header_keys": ["Authorization"],
            "has_body": False,
        }
        assert log.output_data == {"status_code": 200, "response_type": "dict"}
        assert log.execution_time_ms >= 0
        assert log.error is None
        dumped = log.model_dump_json()
        assert SECRET_VALUE not in dumped
        assert BODY_SENTINEL not in dumped

    def test_failure_log_records_error_without_leak(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The failure path logs the error string, never header values."""
        transport, _ = counting_transport(lambda request: httpx.Response(500, json={}))
        patch_httpx(monkeypatch, transport)
        node = make_node({"headers": {"Authorization": SECRET_VALUE}})
        with collector() as fake, pytest.raises(HTTPNodeError):
            run_node(node)
        assert len(fake.logs) == 1
        log = fake.logs[0]
        assert log.error is not None
        assert "500" in log.error
        assert SECRET_VALUE not in log.model_dump_json()

    def test_no_collector_is_not_an_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Outside a run the node still executes (V-15: logs go to the collector only)."""
        transport, _ = ok_transport()
        patch_httpx(monkeypatch, transport)
        assert outputs_of(run_node(make_node()))["status_code"] == 200


@pytest.mark.parametrize("projection", ["object", "json", "subfield"])
def test_spec03_http_response_contract_matrix(monkeypatch: pytest.MonkeyPatch, projection: str) -> None:
    """The form's response declaration checks the original value without pruning."""
    payload = {"count": 0, "enabled": False, "message": 'quoted "value"\nline'}
    transport, counter = ok_transport(payload)
    patch_httpx(monkeypatch, transport)
    declared = [
        FieldDef(key="status_code", type="int"),
        FieldDef(key="url", type="str"),
        FieldDef(key="response", type="object", fields=[FieldDef(key="count", type="int")]),
    ] if projection == "object" else None
    node = make_node(outputs=declared)
    if projection == "object":
        with pytest.raises(ContractMismatchError):
            run_node(node)
        assert counter["calls"] == 1
        assert payload == {"count": 0, "enabled": False, "message": 'quoted "value"\nline'}
        return
    result = run_node(node)
    assert outputs_of(result)["response"] == payload
    assert counter["calls"] == 1
    if projection == "subfield":
        output = OutputNode(
            key="out", config={}, inputs={"count": {"ref": ["nodes", node.key, "outputs", "response", "count"]}},
            outputs=[FieldDef(key="count", type="int")],
        )
        forwarded = output.build_runnable().invoke({**_state(), **result})
        assert forwarded["nodes__out__outputs"] == {"count": 0}
        assert outputs_of(result)["response"] == payload

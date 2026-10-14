"""Shared admission boundaries, no-DB directory, and frozen v2 output differences."""

from copy import deepcopy
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException
from app.api.error_handlers import http_exception_handler, rate_limit_exceeded_handler

from app.api.v1.auth import get_current_user
from app.api.v1.agent_assets_common import get_db_session
from app.workflow import api, validation
from app.workflow.dsl import FieldDef, FieldType, Node, WorkflowDefinition
from app.workflow.graph_builder import GraphBuilder
from app.workflow.models import WorkflowValidationError
from app.workflow.nodes.base import _check_field
from app.workflow.outputs_contract import _check_value
from app.workflow.snippet import _export_snippet
from app.workflow.snippet_models import SnippetLimits
from app.workflow.validation import ValidationContext

pytestmark = pytest.mark.unit


def draft() -> dict[str, Any]:
    """Use a valid selected node and unrelated rejected submitted nodes."""
    return {
        "schema_version": "2",
        "workflow_id": "descriptor_paths",
        "entry_point": "chosen",
        "nodes": [
            {"key": "chosen", "type": "llm", "inputs": {"user_prompt": "hello"}},
            {"key": "unknown", "type": "unregistered_spec01"},
            {"key": "invalid", "type": "llm", "config": {"temperature": 9}},
        ],
    }


def test_admission_paths_share_codes_without_expanding_local_scope() -> None:
    """Full submission rejects unrelated errors; selected debug/snippet remain usable."""
    raw = draft()
    definition, report = api._validate_request_definition(raw)
    assert {"NODE_TYPE_UNKNOWN", "NODE_CONFIG_INVALID", "NODE_INPUT_REQUIRED"} <= {item.code for item in report.issues}
    target, report = validation._analyze_debug_target(
        WorkflowDefinition.model_validate(raw), node_key="chosen", ctx=ValidationContext(), allow_pin=True
    )
    assert report.ok and target is not None
    result = _export_snippet(raw, node_keys=("chosen",), ctx=ValidationContext(), limits=SnippetLimits())
    assert result.report.ok and result.snippet is not None
    raw["nodes"][0]["config"] = {"top_p": 9}
    for report in [
        api._validate_request_definition(raw)[1],
        validation._analyze_debug_target(
            WorkflowDefinition.model_validate(raw), node_key="chosen", ctx=ValidationContext(), allow_pin=True
        )[1],
        _export_snippet(raw, node_keys=("chosen",), ctx=ValidationContext(), limits=SnippetLimits()).report,
    ]:
        assert any(
            item.code == "NODE_PARAMETER_UNSUPPORTED" and item.path[-2:] == ("config", "top_p")
            for item in report.issues
        )


def test_build_rejects_invalid_sampling_without_changing_definition() -> None:
    """Current sampling validity applies to cold builds without rewriting the DSL."""
    definition = WorkflowDefinition(
        workflow_id="historical", entry_point="old", nodes=[Node(key="old", type="llm", config={"top_p": 2})]
    )
    before = definition.model_dump_json()
    with pytest.raises(WorkflowValidationError, match="NODE_CONFIG_INVALID"):
        GraphBuilder().build_graph(definition)
    assert definition.model_dump_json() == before


@pytest.mark.parametrize("kind", [FieldType.list, FieldType.object, FieldType.json])
def test_node_and_workflow_container_contracts_use_the_same_checks(kind: FieldType) -> None:
    """Both boundaries require real containers while JSON remains an opaque value."""
    field = FieldDef(key="result", type=kind)
    node_errors = _check_field("result", field, "container value")
    _, errors = _check_value(field, "container value", "result", fill_defaults=False)
    assert bool(node_errors) == bool(errors)
    assert bool(errors) is (kind is not FieldType.json)


def test_descriptor_api_auth_no_database_and_isolated_response(monkeypatch: pytest.MonkeyPatch) -> None:
    """Directory dispatch does not require registry or DB and excludes environment values."""
    monkeypatch.setenv("OPENAI_API_KEY", "do-not-expose-spec01")
    app = FastAPI()
    app.state.limiter = api.limiter
    app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.include_router(api.router)

    def database() -> None:
        raise AssertionError("directory must not query DB")

    app.dependency_overrides[get_db_session] = database
    with TestClient(app) as client:
        assert client.get("/workflows/node-types").status_code == 401
        assert (
            client.get("/workflows/node-types", headers={"Authorization": "Bearer e30.e30.invalid"}).status_code == 401
        )
        client.headers["Authorization"] = "Bearer offline-directory-test"
        user = MagicMock(id=1)
        app.dependency_overrides[get_current_user] = lambda: user
        response = client.get("/workflows/node-types")
        assert response.status_code == 200
        body = response.json()
        assert body["code"] == 200 and body["message"] == "success"
        data = body["data"]
        kinds = [item["type"] for item in data["node_types"]]
        assert kinds == sorted(kinds)
        assert {"llm", "http", "react", "python", "loop", "subworkflow"} <= set(kinds)
        assert "do-not-expose-spec01" not in response.text
        saved = deepcopy(data)
        next(item for item in data["node_types"] if item["type"] == "llm")["defaults"]["extra_params"]["mutation"] = (
            True
        )
        assert client.get("/workflows/node-types").json()["data"] == saved
        # Exercise the actual decorator with an authenticated request, as on the host.
        monkeypatch.setattr(
            api.limiter,
            "_check_request_limit",
            lambda *_args, **_kwargs: (_ for _ in ()).throw(
                RateLimitExceeded(MagicMock(limit="1/minute", error_message="limited"))
            ),
        )
        assert client.get("/workflows/node-types").status_code == 429


def test_invalid_pinned_child_is_rejected_without_changing_parent_or_fact() -> None:
    """Precise pin remains immutable even when current config validation rejects it."""
    child = WorkflowDefinition(
        workflow_id="child",
        version=2,
        status="published",
        entry_point="old",
        nodes=[Node(key="old", type="llm", config={"top_p": 2})],
        outputs=[FieldDef(key="response")],
    )
    parent = WorkflowDefinition(
        workflow_id="parent",
        entry_point="call",
        nodes=[
            Node(key="call", type="subworkflow", config={"workflow_id": "child", "version": 2, "inputs_mapping": {}})
        ],
        outputs=[FieldDef(key="response")],
    )
    ctx = ValidationContext(
        known_workflows={
            "child": validation.WorkflowMeta(workflow_id="child", kind="task", versions=[2], status="published")
        },
        workflow_versions={"child": {2: child}},
    )
    before = (parent.model_dump_json(), child.model_dump_json())
    report = validation.validate_definition(parent, ctx)
    assert not report.ok and any(item.code == "NODE_CONFIG_INVALID" for item in report.issues)
    assert (parent.model_dump_json(), child.model_dump_json()) == before
    assert {"NODE_INPUT_REQUIRED", "NODE_PARAMETER_UNSUPPORTED"} <= {
        item.code for item in validation.validate_definition(child, ValidationContext()).issues
    }

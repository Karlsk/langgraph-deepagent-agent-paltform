"""Actual ASGI export/prepare and formal validate/PUT/tasks generate frontend goldens."""

# ruff: noqa: F811 — pytest injects fixtures imported into this test module.
import json
import os
from collections.abc import Iterator
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.tools import StructuredTool
from slowapi.errors import RateLimitExceeded
from sqlmodel import Session, select
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.error_handlers import http_exception_handler, rate_limit_exceeded_handler, validation_exception_handler
from app.api.v1.auth import get_current_user
from app.core.limiter import limiter
from app.models.provider import Provider, ModelConfig
from app.models.user import User
from app.models.workflow_definition import WorkflowVersionAsset
from app.models.workflow_run import WorkflowNodeRunAsset, WorkflowRun
from app.services.workflow.db_run_recorder import DbRunRecorder
from app.workflow import api, store
from app.workflow.ports import NodeDeps
from app.workflow.registry import WorkflowRegistry
from tests.integration.workflow.p6_snippet_pg_fixtures import (
    EVIDENCE,
    SnippetDatabase,
    snippet_database as snippet_database,
)
from tests.integration.workflow.test_p6_node_debug_product_chain import ProductToolChat
from tests.unit.workflow.test_p6_debug_exploration import SDK, offline_sdk as offline_sdk
from tests.unit.workflow.test_single_node_execution import SearchArgs
from tests.unit.workflow.snippet_fixtures import loop_definition
from tests.unit.workflow.test_snippet_prepare import scope_document
from tests.unit.workflow.semantic_plugins import register_semantic_plugins

pytestmark = pytest.mark.integration
GOLDEN = Path(__file__).resolve().parents[3] / "agent-web/tests/fixtures/workflow-snippet.json"


def llm(key: str, prompt: Any) -> dict[str, Any]:
    """Generation is fake; node, graph, resolver and SDK callback remain real."""
    return {
        "key": key,
        "type": "llm",
        "inputs": {"user_prompt": prompt},
        "config": {"max_retries": 0, "provider_ref": "offline/chat"},
    }


def draft(workflow_id: str, nodes: list[Any], outputs: list[Any], *, entry: str | None = None) -> dict[str, Any]:
    """Fixed IDs and positions, no normalization of declarations."""
    nodes = [{"name": "", "inputs": {}, "config": {}, "outputs": [], "is_answer": False, **node} for node in nodes]
    return {
        "name": "",
        "description": "",
        "status": "draft",
        "version": 1,
        "max_cycles": 25,
        "features": {"memory": None, "streaming": False, "timeout": 600, "allow_private_networks": True},
        "schema_version": "2",
        "workflow_id": workflow_id,
        "kind": "task",
        "entry_point": entry or nodes[0]["key"],
        "outputs": outputs,
        "nodes": nodes,
        "edges": [],
        "inputs": [],
        "secrets": {},
        "state": {},
        "config": {},
        "ui_layout": {
            "nodes": {
                node["key"]: {"x": 10 + i * 100, "y": 20 + i * 40, "extra": {"default": None}}
                for i, node in enumerate(nodes)
            }
        },
    }


def editor_draft(value: dict[str, Any]) -> dict[str, Any]:
    """Construct actual editor DTO shape while keeping default declaration presence exact."""

    def fields(items: list[Any]) -> list[Any]:
        return [
            {
                "type": "str",
                "required": True,
                "description": "",
                "fields": None,
                **item,
                **({"fields": fields(item["fields"])} if item.get("fields") is not None else {}),
            }
            for item in items
        ]

    value = deepcopy(value)
    value["inputs"] = fields(value["inputs"])
    value["outputs"] = fields(value["outputs"])
    for node in value["nodes"]:
        node["outputs"] = fields(node["outputs"])
    value["edges"] = [{"condition": None, "label": None, **edge} for edge in value["edges"]]
    return value


def cases(name: str) -> tuple[dict[str, Any], dict[str, Any], list[str], list[Any]]:
    """Ordinary namespace collision, complete body expansion, and pinned child paths."""
    target = draft("snippet_target_" + name, [llm("fetch", "target value")], [{"key": "response"}])
    if name == "ordinary":
        source = draft(
            "snippet_source_ordinary",
            [
                llm("fetch", "${input.fetch}"),
                {
                    "key": "finish",
                    "type": "react",
                    "inputs": {"user_prompt": "${nodes.fetch.outputs.response}", "tools": ["ask_human"]},
                    "config": {"max_iterations": 3, "provider_ref": "offline/react"},
                },
            ],
            [{"key": "result"}],
        )
        source["inputs"] = [{"key": "fetch"}]
        source["edges"] = [{"source": "fetch", "target": "finish"}, {"source": "finish", "target": "END"}]
        target["outputs"] = [{"key": "result"}]
        return (
            source,
            target,
            ["fetch", "finish"],
            [{"source": ["input", "fetch"], "target": ["nodes", "fetch", "outputs", "response"]}],
        )
    if name == "loop":
        source = draft(
            "snippet_source_loop",
            [
                {
                    "key": "loop",
                    "type": "loop",
                    "config": {
                        "items": ["https://offline.example/one", "https://offline.example/two"],
                        "body": ["body"],
                    },
                },
                {
                    "key": "body",
                    "type": "http",
                    "inputs": {"url": "${sys.iteration_item}"},
                    "config": {
                        "mock_enabled": True,
                        "mock_responses": {
                            "https://offline.example/one": '{"value":"one"}',
                            "https://offline.example/two": '{"value":"two"}',
                        },
                    },
                },
            ],
            [{"key": "collected", "type": "list"}],
        )
        source["edges"] = [{"source": "loop", "target": "END"}]
        target["outputs"] = [{"key": "collected", "type": "list"}]
        return source, target, ["body"], []
    source = draft(
        "snippet_source_child",
        [
            {
                "key": "call",
                "type": "subworkflow",
                "config": {"workflow_id": "snippet_child", "inputs_mapping": {"prompt": {"ref": ["input", "fetch"]}}},
            }
        ],
        [{"key": "response"}],
    )
    source["inputs"] = [{"key": "fetch"}]
    source["edges"] = [{"source": "call", "target": "END"}]
    return (
        source,
        target,
        ["call"],
        [{"source": ["input", "fetch"], "target": ["nodes", "fetch", "outputs", "response"]}],
    )


@pytest.fixture()
def product_client(
    snippet_database: SnippetDatabase,
    offline_sdk: SDK,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,  # noqa: F811 — imported pytest fixture
) -> Iterator[TestClient]:  # noqa: F811
    """Real routing/auth dependency chain and owned PG recorder, offline model/tool capabilities."""
    register_semantic_plugins("future_plugin")
    with Session(snippet_database.engine) as setup:
        provider = Provider(name="offline", type="OPENAI")
        setup.add(provider)
        setup.flush()
        for name in ("chat", "react"):
            setup.add(ModelConfig(provider_id=provider.id, name=name, model_id="fake_" + name))
        setup.commit()
    app = FastAPI()
    tool = StructuredTool.from_function(
        lambda query: "offline tool result", name="ask_human", description="Offline tool", args_schema=SearchArgs
    )
    recorder = DbRunRecorder(lambda: Session(snippet_database.engine))
    deps = NodeDeps(
        chat_model_factory=lambda ref, _: ProductToolChat()
        if ref == "offline/react"
        else FakeListChatModel(responses=["offline reply"]),
        tool_resolver=lambda *_: [tool],
        recorder=recorder,
        callbacks=[offline_sdk.handler],
    )
    app.state.workflow_registry = WorkflowRegistry(deps=deps, recorder=recorder)
    app.state.limiter = limiter
    for cls, handler in [
        (HTTPException, http_exception_handler),
        (StarletteHTTPException, http_exception_handler),
        (RequestValidationError, validation_exception_handler),
        (RateLimitExceeded, rate_limit_exceeded_handler),
    ]:
        app.add_exception_handler(cls, handler)
    app.include_router(api.router, prefix="/api/v1")

    def session() -> Iterator[Session]:
        with Session(snippet_database.engine) as caller:
            yield caller

    async def user() -> User:
        return User(username="snippet_admin", email="snippet@example.test", hashed_password="")

    app.dependency_overrides[api.get_db_session] = session
    app.dependency_overrides[get_current_user] = user
    monkeypatch.setattr(limiter, "enabled", False)
    monkeypatch.setattr(store, "user_workflow_dir", lambda: tmp_path)
    with TestClient(app, headers={"Authorization": "Bearer offline-authorized"}) as client:
        yield client


def checked(response: Any, code: int = 200) -> dict[str, Any]:
    """Keep complete backend envelopes; errors retain their own status semantics."""
    assert response.status_code == code, response.text
    value = response.json()
    assert value["code"] == code and set(value) == {"code", "message", "data"}
    return value


def golden(name: str, value: dict[str, Any]) -> None:
    """Only actual ASGI outputs generate fixtures; normal test mode compares exact bytes' objects."""
    if os.environ.get("P6_WRITE_GOLDENS") == "1":
        document = json.loads(GOLDEN.read_text()) if GOLDEN.exists() else {}
        document[name] = value
        GOLDEN.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n")
    else:
        assert GOLDEN.exists(), "backend-generated fixture has not been produced"
        assert json.loads(GOLDEN.read_text())[name] == value


def test_actual_http_wire_preserves_absence_through_frontend(
    product_client: TestClient,
    snippet_database: SnippetDatabase,  # noqa: F811 — imported pytest fixture
) -> None:  # noqa: F811
    """Future plugin configuration and nested absence/null/defaults survive complete envelopes."""
    fields = [
        {"key": "absent"},
        {"key": "null", "default": None},
        {
            "key": "object",
            "type": "object",
            "fields": [
                {"key": "child"},
                {"key": "nullchild", "default": None},
                {"key": "literal", "default": "$${nodes.fetch.outputs.response}"},
            ],
        },
    ]
    source = draft(
        "snippet_source_wire",
        [
            {
                "key": "fetch",
                "type": "future_plugin",
                "config": {
                    "unknown": {
                        "nested": [None, {"path": "nodes.fetch.outputs.response", "escaped": "$${input.fetch}"}],
                        "precise": 123.5,
                    }
                },
                "outputs": fields,
            }
        ],
        [],
    )
    target = draft("snippet_target_wire", [llm("fetch", "target")], [{"key": "response"}])
    source, target = editor_draft(source), editor_draft(target)
    with snippet_database.readonly_phase("wire"):
        with snippet_database.request("export-no-facts", facts_required=False):
            exported = checked(
                product_client.post(
                    f"/api/v1/workflows/{source['workflow_id']}/snippet",
                    json={"definition": source, "node_keys": ["fetch"]},
                )
            )
        with snippet_database.request("prepare-no-facts", facts_required=False):
            ready = checked(
                product_client.post(
                    f"/api/v1/workflows/{target['workflow_id']}/snippet/prepare",
                    json={"definition": target, "snippet": exported["data"]["snippet"]},
                )
            )
        node = ready["data"]["prepared"]["nodes"][0]
        assert "default" not in node["outputs"][0] and node["outputs"][1]["default"] is None
        assert "default" not in node["outputs"][2]["fields"][0] and node["config"] == source["nodes"][0]["config"]
    golden(
        "wire",
        {
            "source": source,
            "target": target,
            "selection": ["fetch"],
            "bindings": [],
            "export": exported,
            "prepare": ready,
        },
    )


@pytest.mark.parametrize("name", ["ordinary", "loop", "child"])
def test_three_formal_product_paths(
    product_client: TestClient,
    snippet_database: SnippetDatabase,
    offline_sdk: SDK,
    name: str,  # noqa: F811 — imported pytest fixture
) -> None:  # noqa: F811
    """Snippet permission never bypasses manual wiring, formal validation/save and audit execution."""
    source, target, selection, bindings = cases(name)
    if name == "child":
        child = draft("snippet_child", [llm("emit", "${input.prompt}")], [{"key": "response"}])
        child["inputs"] = [{"key": "prompt"}]
        child["nodes"].append(
            {
                "key": "result",
                "type": "output",
                "inputs": {"response": {"ref": ["nodes", "emit", "outputs", "response"]}},
            }
        )
        child["edges"] = [{"source": "emit", "target": "result"}, {"source": "result", "target": "END"}]
        checked(product_client.put("/api/v1/workflows/snippet_child", json=child))
    source, target = editor_draft(source), editor_draft(target)
    with snippet_database.readonly_phase(name + "-prepare"):
        with snippet_database.request("export", facts_required=name != "loop"):
            exported = checked(
                product_client.post(
                    f"/api/v1/workflows/{source['workflow_id']}/snippet",
                    json={"definition": source, "node_keys": selection},
                )
            )
        snippet = exported["data"]["snippet"]
        with snippet_database.request("initial-prepare", facts_required=name != "loop"):
            missing = checked(
                product_client.post(
                    f"/api/v1/workflows/{target['workflow_id']}/snippet/prepare",
                    json={"definition": target, "snippet": snippet},
                )
            )
        if bindings:
            assert not missing["data"]["ready_to_apply"] and missing["data"]["prepared"] is None
        with snippet_database.request("bound-prepare", facts_required=name != "loop"):
            ready = checked(
                product_client.post(
                    f"/api/v1/workflows/{target['workflow_id']}/snippet/prepare",
                    json={"definition": target, "snippet": snippet, "bindings": bindings},
                )
            )
        assert ready["data"]["ready_to_apply"]
        if name == "ordinary":
            assert ready["data"]["key_mapping"]["fetch"] == "fetch_copy"
            assert ready["data"]["prepared"]["nodes"][0]["inputs"]["user_prompt"] == "${nodes.fetch.outputs.response}"
        if name == "child":
            assert snippet["nodes"][0]["config"]["version"] == 1
            assert "version" not in source["nodes"][0]["config"]
    formal_before = snippet_database.digest()
    snippet_database.statements.clear()
    patch = ready["data"]["prepared"]
    applied = deepcopy(target)
    applied["nodes"].extend(deepcopy(patch["nodes"]))
    applied["edges"].extend(deepcopy(patch["edges"]))
    positions = list(patch["layout"].values())
    minx = min(p["x"] for p in positions)
    miny = min(p["y"] for p in positions)
    for key, position in patch["layout"].items():
        applied["ui_layout"]["nodes"][key] = {
            **position,
            "x": position["x"] - minx + 400,
            "y": position["y"] - miny + 300,
        }
    initial = checked(product_client.post("/api/v1/workflows/validate", json={"definition": applied}), 422)
    assert initial["data"]["metadata"]["issues"]
    wired = deepcopy(applied)
    entry = ready["data"]["key_mapping"][selection[0]] if name != "loop" else "loop"
    wired["edges"].extend(
        [
            {"source": "fetch", "target": entry},
            {"source": patch["nodes"][-1]["key"] if name == "ordinary" else entry, "target": "END"},
        ]
    )
    final = patch["nodes"][-1]["key"] if name == "ordinary" else entry
    field = "result" if name == "ordinary" else "response" if name == "child" else "collected"
    wired["nodes"].append(
        {
            "key": "result",
            "type": "output",
            "name": "返回结果",
            "is_answer": False,
            "config": {},
            "inputs": {field: {"ref": ["nodes", final, "outputs", field]}},
            "outputs": wired["outputs"],
        }
    )
    wired["edges"] = [
        {**edge, "target": "result"} if edge["source"] == final and edge["target"] == "END" else edge
        for edge in wired["edges"]
    ]
    wired["edges"].append({"source": "result", "target": "END"})
    wired = editor_draft(wired)
    validated = checked(product_client.post("/api/v1/workflows/validate", json={"definition": wired}))
    saved = checked(product_client.put(f"/api/v1/workflows/{target['workflow_id']}", json=wired))
    executed = checked(product_client.post(f"/api/v1/workflows/{target['workflow_id']}/tasks", json={}))
    result = executed["data"]
    expected = (
        {"result": "final answer"}
        if name == "ordinary"
        else {"response": "offline reply"}
        if name == "child"
        else {
            "collected": [
                {
                    "iteration_index": i,
                    "outputs": {
                        "body": {
                            "response": {"value": label},
                            "url": "https://offline.example/" + label,
                            "status_code": 200,
                        }
                    },
                }
                for i, label in enumerate(("one", "two"))
            ]
        }
    )
    assert result["outputs"] == expected
    with Session(snippet_database.engine) as session:
        runs = session.exec(select(WorkflowRun)).all()
        nodes = session.exec(select(WorkflowNodeRunAsset)).all()
        root = next(row for row in runs if row.run_id == result["run_id"])
        assert root.status == "success" and root.workflow_id == target["workflow_id"]
        assert all(row.status == "success" for row in runs + nodes)
        assert nodes and all(row.meta.get("execution_id") for row in nodes)
        if name == "child":
            child_run = next(row for row in runs if row.workflow_id == "snippet_child")
            assert (
                child_run.parent_run_id == root.run_id
                and child_run.root_run_id == root.run_id
                and child_run.workflow_version == 1
            )
            call = next(row for row in nodes if row.node_key == "call")
            assert call.sub_run_id == child_run.run_id
        offline_sdk.provider.force_flush()
        spans = offline_sdk.exporter.get_finished_spans()
        span_ids = {f"{span.context.span_id:016x}" for span in spans}
        llm_rows = [row for row in nodes if row.node_type == "llm"]
        assert spans and llm_rows and all(row.span_id in span_ids for row in llm_rows), (
            "formal LLM audit span linkage missing"
        )
        if name == "ordinary":
            assert any(span.attributes.get("langfuse.observation.type") == "generation" for span in spans)
            assert any("ask_human" in span.name for span in spans), "offline tool tracing missing"
    formal_operations = list(snippet_database.statements)
    formal_after = snippet_database.digest()
    assert formal_after["workflow_runs"]["count"] > formal_before["workflow_runs"]["count"]
    assert formal_after["workflow_node_runs"]["count"] > formal_before["workflow_node_runs"]["count"]
    (EVIDENCE / f"formal-{name}-{snippet_database.schema}.json").write_text(
        json.dumps(
            {
                "phase": "formal_validate_save_task_audit_writes",
                "schema": snippet_database.schema,
                "before": formal_before,
                "after": formal_after,
                "sql_verb_table": formal_operations,
                "business_output_asserted": True,
                "audit_status_execution_links_asserted": True,
                "llm_sdk_span_links_asserted": True,
                "sdk_span_count": len(spans),
                "child_parent_root_pin_links_asserted": name == "child",
                "generation_and_tool_spans_asserted": name == "ordinary",
            },
            indent=2,
        )
        + "\n"
    )
    stable_executed = deepcopy(executed)
    # Only formal task identity and elapsed duration are nondeterministic; snippet envelopes are untouched.
    stable_executed["data"]["run_id"] = "@formal_run_id"
    stable_executed["data"]["duration_ms"] = "@elapsed"
    golden(
        name,
        {
            "source": source,
            "target": target,
            "selection": selection,
            "bindings": bindings,
            "export": exported,
            "missing": missing,
            "prepare": ready,
            "applied": applied,
            "unwired_validation": initial,
            "wired": wired,
            "validate": validated,
            "save": saved,
            "tasks": stable_executed,
            "normalization": ["tasks.data.run_id", "tasks.data.duration_ms"],
        },
    )


def test_formal_save_revalidates_pin_after_ready_preview(
    product_client: TestClient,
    snippet_database: SnippetDatabase,  # noqa: F811 — imported pytest fixture
) -> None:  # noqa: F811
    """Deleting a pin between preview and PUT cannot be bypassed by ready_to_apply or hashes."""
    source, target, selection, bindings = cases("child")
    source, target = editor_draft(source), editor_draft(target)
    child = draft("snippet_child", [llm("emit", "${input.prompt}")], [{"key": "response"}])
    child["inputs"] = [{"key": "prompt"}]
    child["nodes"].append(
        {"key": "result", "type": "output", "inputs": {"response": {"ref": ["nodes", "emit", "outputs", "response"]}}}
    )
    child["edges"] = [{"source": "emit", "target": "result"}, {"source": "result", "target": "END"}]
    checked(product_client.put("/api/v1/workflows/snippet_child", json=child))
    exported = checked(
        product_client.post(
            f"/api/v1/workflows/{source['workflow_id']}/snippet", json={"definition": source, "node_keys": selection}
        )
    )
    prepared = checked(
        product_client.post(
            f"/api/v1/workflows/{target['workflow_id']}/snippet/prepare",
            json={"definition": target, "snippet": exported["data"]["snippet"], "bindings": bindings},
        )
    )
    assert prepared["data"]["ready_to_apply"]
    candidate = deepcopy(target)
    candidate["nodes"].extend(prepared["data"]["prepared"]["nodes"])
    candidate["edges"] = [{"source": "fetch", "target": "call"}, {"source": "call", "target": "END"}]
    with Session(snippet_database.engine) as writer:
        snapshot = writer.exec(select(WorkflowVersionAsset)).one()
        writer.delete(snapshot)
        writer.commit()
    before = snippet_database.digest()
    response = checked(product_client.put(f"/api/v1/workflows/{target['workflow_id']}", json=candidate), 422)
    assert any(issue["code"] == "SUBWORKFLOW_NOT_FOUND" for issue in response["data"]["metadata"]["issues"])
    assert snippet_database.digest() == before


def test_actual_http_candidate_scope_goldens(product_client: TestClient, snippet_database: SnippetDatabase) -> None:  # noqa: F811
    """I1 responses are produced by real routing/prepare, never a repaired fake DTO."""
    target = loop_definition()
    cases = {}
    for name in (
        "ordinary",
        "body",
        "edge",
        "boundary",
        "prebody",
        "prebody_false",
        "items",
        "whilebody",
        "mixed",
        "separate",
        "multiple",
        "two_loops",
    ):
        snippet = scope_document(name)
        with snippet_database.readonly_phase("eligibility-" + name):
            with snippet_database.request("prepare-missing-no-facts", facts_required=False):
                response = checked(
                    product_client.post(
                        f"/api/v1/workflows/{target['workflow_id']}/snippet/prepare",
                        json={"definition": target, "snippet": snippet},
                    )
                )
            assert response["data"]["prepared"] is None and not response["data"]["ready_to_apply"]
            assert all(
                "999" not in use for requirement in response["data"]["requirements"] for use in requirement["uses"]
            )
        cases[name] = {"target": target, "snippet": snippet, "missing": response}
    # Generation occurs before the assertion to preserve old-source received DTOs for mounted RED.
    golden("eligibility", cases)
    for case in cases.values():
        assert not any(
            variable["path"][:2] in [["nodes", "body_a"], ["nodes", "body_b"]]
            for variable in case["missing"]["data"]["variables"]
        )

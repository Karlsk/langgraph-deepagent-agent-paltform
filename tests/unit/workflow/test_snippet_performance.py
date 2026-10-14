"""Fixed-scale observations and capacity boundaries, not production SLO/RSS promises."""

import json
import time
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from rich.console import Console

from app.workflow.snippet import _export_snippet, _prepare_snippet, _snippet_capacity
from app.workflow.snippet_models import SnippetBinding, SnippetLimits, _snippet_wire
from app.workflow import validation, api
from app.workflow.validation import ValidationContext
from tests.unit.workflow.snippet_fixtures import ordinary_definition, loop_definition, pinned_subworkflow_context
from tests.unit.workflow.test_snippet_api import client as snippet_api_client  # noqa: F401 — pytest fixture discovery

from tests.unit.workflow.semantic_plugins import register_semantic_plugins

pytestmark = pytest.mark.unit
EVIDENCE = Path(__file__).resolve().parents[3] / "docs/changelog/workflow-reimp/evidence/p6-03/task-6"


def many_paths(size: int) -> dict[str, Any]:
    """One selected node reads independently declared full paths, no duplicated graph per requirement."""
    register_semantic_plugins("future_plugin")
    return {
        "schema_version": "2",
        "workflow_id": "many_paths",
        "entry_point": "copy",
        "inputs": [{"key": f"field_{i}"} for i in range(size)],
        "nodes": [
            {
                "key": "copy",
                "type": "future_plugin",
                "inputs": {f"field_{i}": {"ref": ["input", f"field_{i}"]} for i in range(size)},
            }
        ],
        "edges": [],
    }


@pytest.mark.parametrize("name,size,repeats", [("ordinary", 3, 5), ("loop", 5, 5), ("many_paths", 128, 3)])
def test_fixed_scale_prepare_concurrent_and_repeated_paste(
    name: str, size: int, repeats: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Dropped dependencies or shared request mutation fails; timing is observational only."""
    source = ordinary_definition() if name == "ordinary" else loop_definition() if name == "loop" else many_paths(size)
    selection = ("copy",) if name != "loop" else ("body_a",)
    exported = _export_snippet(source, node_keys=selection, ctx=ValidationContext(), limits=SnippetLimits())
    assert exported.report.ok and exported.snippet is not None
    snippet = _snippet_wire(exported.snippet)
    target = deepcopy(source)
    bindings = tuple(SnippetBinding(source=dep.path, target=dep.path) for dep in exported.snippet.dependencies)
    if name == "ordinary":
        bindings = (
            SnippetBinding(
                source=["nodes", "before", "outputs", "value"], target=["nodes", "before", "outputs", "value"]
            ),
        )
    original = deepcopy((target, snippet))
    catalog_calls: list[int] = []
    collect = validation._snippet_variables

    def observed(*args: Any, **kwargs: Any) -> Any:
        catalog_calls.append(1)
        return collect(*args, **kwargs)

    monkeypatch.setattr(validation, "_snippet_variables", observed)

    def prepare(_: int) -> Any:
        result = _prepare_snippet(
            target, snippet=snippet, bindings=bindings, ctx=ValidationContext(), limits=SnippetLimits()
        )
        assert result.ready_to_apply and result.prepared is not None, result.report
        assert len(result.requirements) == len(exported.snippet.dependencies)
        assert len(result.variables) >= len(result.requirements)
        return result

    tracemalloc.start()
    started = time.perf_counter()
    singles = [prepare(i) for i in range(repeats)]
    single_seconds = time.perf_counter() - started
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=4) as workers:
        concurrent = list(workers.map(prepare, range(repeats * 2)))
    concurrent_seconds = time.perf_counter() - started
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert len(catalog_calls) == repeats * 3
    assert (target, snippet) == original
    assert singles[0].key_mapping == concurrent[-1].key_mapping
    first = singles[0]
    target["nodes"].extend(_snippet_wire(first.prepared)["nodes"])
    target["edges"].extend(_snippet_wire(first.prepared)["edges"])
    second = prepare(0)
    assert set(first.key_mapping.values()).isdisjoint(second.key_mapping.values())
    observation = {
        "sample": name,
        "source_nodes": len(source["nodes"]),
        "source_edges": len(source["edges"]),
        "independent_paths": len(exported.snippet.dependencies),
        "single_requests": repeats,
        "concurrent_requests": repeats * 2,
        "workers": 4,
        "single_seconds": single_seconds,
        "concurrent_seconds": concurrent_seconds,
        "python_tracemalloc_peak_bytes": peak,
        "catalog_calls": len(catalog_calls),
        "catalog": "one collection per prepare request; no per-dependency graph copies",
        "production_slo_claim": False,
    }
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / f"performance-{name}.json").write_text(json.dumps(observation, indent=2) + "\n")
    Console().print(observation)


@pytest.mark.parametrize("kind,limit", [("nodes", 8), ("edges", 12)])
@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_graph_capacity_exact_boundary_before_semantic_analysis(kind: str, limit: int, delta: int) -> None:
    """Size rejection has a structured limit issue before parsing deliberately invalid elements."""
    raw = {kind: [None] * (limit + delta)}
    limits = SnippetLimits(
        graph_nodes=limit if kind == "nodes" else 2048, graph_edges=limit if kind == "edges" else 8192
    )
    report = _snippet_capacity(raw, limits)
    assert report.ok is (delta <= 0)
    if delta > 0:
        assert report.issues[0].code == "SNIPPET_LIMIT_EXCEEDED"


@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_json_container_depth_exact_boundary(delta: int) -> None:
    """Root depth one and last accepted nested container are measured independently of fields depth."""
    raw: Any = 0
    for _ in range(8 + delta):
        raw = {"value": raw}
    assert _snippet_capacity(raw, SnippetLimits(json_depth=8)).ok is (delta <= 0)


@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_selected_node_limit_exact_boundary(delta: int) -> None:
    """Selection expansion rejects an extra node without a partial export."""
    register_semantic_plugins("future_plugin")
    raw = {
        "schema_version": "2",
        "workflow_id": "scale",
        "entry_point": "n_0",
        "nodes": [{"key": f"n_{i}", "type": "future_plugin"} for i in range(8 + delta)],
        "edges": [],
    }
    result = _export_snippet(
        raw,
        node_keys=tuple(node["key"] for node in raw["nodes"]),
        ctx=ValidationContext(),
        limits=SnippetLimits(nodes=8),
    )
    assert result.report.ok is (delta <= 0)
    assert (result.snippet is not None) is (delta <= 0)


@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_necessary_child_closure_cumulative_node_limit(delta: int) -> None:
    """Small individual graphs still reject their cumulative necessary closure above the cap."""
    raw = ordinary_definition()
    raw["nodes"][1].update(
        type="subworkflow", inputs={}, config={"workflow_id": "child", "version": 2, "inputs_mapping": {}}, outputs=[]
    )
    result = _export_snippet(
        raw, node_keys=("copy",), ctx=pinned_subworkflow_context(), limits=SnippetLimits(graph_nodes=5 + delta)
    )
    assert result.report.ok is (delta >= 0)
    if delta < 0:
        assert result.snippet is None and any(issue.code == "SNIPPET_LIMIT_EXCEEDED" for issue in result.report.issues)


@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_actual_request_byte_boundary(snippet_api_client: Any, monkeypatch: pytest.MonkeyPatch, delta: int) -> None:  # noqa: F811 — imported pytest fixture
    """Exact incoming bytes cross the limit before JSON/DSL work, without a partial success."""
    body = json.dumps(
        {"definition": ordinary_definition(), "node_keys": ["copy"]}, ensure_ascii=False, separators=(",", ":")
    ).encode()
    monkeypatch.setattr(api.settings, "WORKFLOW_SNIPPET_MAX_REQUEST_BYTES", len(body) + delta)
    response = snippet_api_client.post(
        "/api/v1/workflows/source/snippet", content=body, headers={"Content-Type": "application/json"}
    )
    assert response.status_code == (413 if delta < 0 else 200)
    if delta < 0:
        assert "snippet" not in response.json()["data"]


@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_actual_complete_response_byte_boundary(
    snippet_api_client: Any, monkeypatch: pytest.MonkeyPatch, delta: int  # noqa: F811 — imported pytest fixture
) -> None:
    """Response size includes limit metadata and the complete envelope, not just nodes."""
    payload = {"definition": ordinary_definition(), "node_keys": ["copy"]}
    observed = snippet_api_client.post("/api/v1/workflows/source/snippet", json=payload)
    size = len(observed.content)
    # Settle the deterministic size of the response's own response_bytes metadata.
    for _ in range(3):
        monkeypatch.setattr(api.settings, "WORKFLOW_SNIPPET_MAX_RESPONSE_BYTES", size + 100)
        observed = snippet_api_client.post("/api/v1/workflows/source/snippet", json=payload)
        assert observed.status_code == 200
        size = len(observed.content)
    monkeypatch.setattr(api.settings, "WORKFLOW_SNIPPET_MAX_RESPONSE_BYTES", size + delta)
    response = snippet_api_client.post("/api/v1/workflows/source/snippet", json=payload)
    assert response.status_code == (413 if delta < 0 else 200)
    if delta < 0:
        assert "snippet" not in response.json()["data"]
    else:
        assert len(response.content) == size

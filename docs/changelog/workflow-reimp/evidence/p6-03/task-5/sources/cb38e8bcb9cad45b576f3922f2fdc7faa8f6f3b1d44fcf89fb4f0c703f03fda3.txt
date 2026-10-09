"""Recorder persistence against the verified disposable PostgreSQL database."""

import ast
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier, Event, Lock

import pytest
import yaml
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.models.workflow_run import WorkflowNodeRunAsset, WorkflowRun
from app.services.workflow.db_run_recorder import DbRunRecorder
from app.workflow.dsl import WorkflowDefinition
from app.workflow.models import ExecutionLog
from app.workflow.nodes.llm_node import LLMConfig
from app.workflow.nodes.python_node import PythonConfig
from app.workflow.nodes.react_node import ReactConfig
from app.workflow.ports import NodeMeta, RunContext
from app.workflow.registry import RunResult

pytestmark = pytest.mark.integration


def _result(run_id: str, *, error: str | None = None) -> RunResult:
    started = datetime.now(UTC)
    return RunResult(
        workflow_id="wf",
        run_id=run_id,
        output={"nested": {"Authorization": "output-canary", "text": "z" * 10_050}},
        execution_logs=[
            ExecutionLog(
                node_name="step",
                node_type="probe",
                input_data={"password": "log-canary"},
                output_data={"message": "password=log-text-canary"},
                execution_time_ms=4,
            )
        ],
        started_at=started,
        finished_at=started + timedelta(milliseconds=23),
        status="failed" if error else "success",
        error_message=error,
        root_run_id="parent",
    )


def test_running_rows_finish_with_sanitized_payloads_and_full_definition(pg_engine: Engine) -> None:
    """Persist complete run/node transitions without storing credential canaries."""
    snapshot = yaml.safe_dump(
        {
            "schema_version": "2",
            "workflow_id": "wf",
            "name": "full definition",
            "secrets": {"service_key": {"env": "SERVICE_KEY_ENV"}},
            "nodes": [
                {"key": "step", "type": "python", "config": {"code": "print('hello')"}},
                {"key": "end", "type": "python"},
            ],
            "edges": [{"source": "step", "target": "end"}],
            "password": "definition-canary",
        }
    )
    recorder = DbRunRecorder(lambda: Session(pg_engine))
    recorder.start_run(
        RunContext(
            run_id="parent",
            workflow_id="wf",
            workflow_version=8,
            kind="task",
            mode="debug",
            trigger="api",
            root_run_id="parent",
            trace_id="trace-one",
            session_id="session-one",
            definition_snapshot=snapshot,
            created_by="alice",
            input_data={"password": "input-canary", "nested": {"Authorization": "nested-canary", "long": "x" * 501}},
        )
    )
    recorder.start_run(
        RunContext(
            run_id="child",
            workflow_id="wf",
            root_run_id="parent",
            parent_run_id="parent",
            parent_node_key="step",
            input_data={"child": "own"},
        )
    )
    recorder.start_node(
        "parent",
        "step",
        "python",
        {"Authorization": "node-canary", "nested": {"password": "node-nested-canary"}, "long": "x" * 501},
    )
    with Session(pg_engine) as check:
        parent = check.exec(select(WorkflowRun).where(WorkflowRun.run_id == "parent")).one()
        node = check.exec(select(WorkflowNodeRunAsset).where(WorkflowNodeRunAsset.run_id == "parent")).one()
        assert parent.status == node.status == "running"
        assert parent.input_data["password"] == "***REDACTED***"  # noqa: S105 — redaction marker
        assert len(parent.input_data["nested"]["long"]) > 500
        assert parent.input_data["nested"]["long"].endswith("...(truncated)")
        assert node.inputs["Authorization"] == "***REDACTED***"
        assert check.exec(select(WorkflowRun).where(WorkflowRun.run_id == "child")).one().input_data == {
            "child": "own"
        }
    recorder.finish_node(
        "parent",
        "step",
        {"message": "password=node-output-canary"},
        "password=node-error-canary",
        NodeMeta(
            attempt=2,
            iteration_index=3,
            sub_run_id="child",
            span_id="span-one",
            tokens={"in": 2, "out": 3, "total": 5},
            meta={"warnings": ["loop_max_iterations_hit"], "password": "meta-canary"},
        ),
    )
    recorder.finish_run("parent", _result("parent", error="password=run-error-canary"))
    with Session(pg_engine) as check:
        parent = check.exec(select(WorkflowRun).where(WorkflowRun.run_id == "parent")).one()
        node = check.exec(select(WorkflowNodeRunAsset).where(WorkflowNodeRunAsset.run_id == "parent")).one()
        assert parent.status == node.status == "failed"
        assert parent.node_count == 2 and parent.duration_ms == 23
        assert parent.workflow_version == 8 and parent.trace_id == "trace-one"
        assert parent.session_id == "session-one" and parent.created_by == "alice"
        assert parent.mode == "debug" and parent.trigger == "api"
        assert (
            node.attempt == 2
            and node.iteration_index == 3
            and node.sub_run_id == "child"
            and node.span_id == "span-one"
        )
        assert node.tokens == {"in": 2, "out": 3, "total": 5}
        assert node.meta == {"warnings": ["loop_max_iterations_hit"], "password": "***REDACTED***"}
        assert node.duration_ms is not None and node.duration_ms >= 0
        assert parent.output_data["nested"]["Authorization"] == "***REDACTED***"
        assert parent.output_data["nested"]["text"].endswith("...(truncated)")
        assert yaml.safe_load(parent.definition_snapshot)["secrets"]["service_key"]["env"] == "SERVICE_KEY_ENV"
        assert yaml.safe_load(parent.definition_snapshot)["nodes"][0]["config"]["code"] == "print('hello')"
        stored = json.dumps({"run": parent.model_dump(), "node": node.model_dump()}, default=str)
        for canary in (
            "definition-canary",
            "input-canary",
            "nested-canary",
            "node-canary",
            "node-nested-canary",
            "node-output-canary",
            "node-error-canary",
            "meta-canary",
            "output-canary",
            "run-error-canary",
            "log-canary",
            "log-text-canary",
        ):
            assert canary not in stored
        child = check.exec(select(WorkflowRun).where(WorkflowRun.run_id == "child")).one()
        assert child.status == "running" and child.input_data == {"child": "own"}


def test_parallel_same_key_uses_separate_sessions_and_exact_rows(pg_engine: Engine) -> None:
    """Parallel invocations keep distinct sessions and finish their own rows."""
    created: list[Session] = []
    guard = Lock()
    rendezvous = Barrier(2)
    second_finished = Event()

    def make_session() -> Session:
        session = Session(pg_engine)
        with guard:
            created.append(session)
        return session

    recorder = DbRunRecorder(make_session)
    recorder.start_run(RunContext(run_id="parallel", workflow_id="wf"))

    def execute(branch: str) -> None:
        recorder.start_node("parallel", "step", "probe", {"branch": branch})
        rendezvous.wait(timeout=10)
        if branch == "first":
            assert second_finished.wait(timeout=10)
        recorder.finish_node(
            "parallel",
            "step",
            {"branch": branch},
            "second failed" if branch == "second" else None,
            NodeMeta(iteration_index=0 if branch == "first" else 1),
        )
        if branch == "second":
            second_finished.set()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(execute, branch) for branch in ("first", "second")]
        for future in futures:
            future.result(timeout=15)
    assert len(created) == 5 and len({id(session) for session in created}) == 5
    with Session(pg_engine) as check:
        rows = list(check.exec(select(WorkflowNodeRunAsset).where(WorkflowNodeRunAsset.run_id == "parallel")))
        assert len({row.id for row in rows}) == 2
        assert {(row.inputs["branch"], row.outputs["branch"], row.status, row.iteration_index) for row in rows} == {
            ("first", "first", "success", 0),
            ("second", "second", "failed", 1),
        }


def test_definition_snapshot_preserves_valid_refs_templates_schema_and_code(pg_engine: Engine) -> None:
    """A safe DSL snapshot must retain executable structure while masking literals."""
    definition = {
        "schema_version": "2",
        "workflow_id": "wf",
        "entry_point": "step",
        "inputs": [{"key": "password", "type": "str", "required": False, "default": None}],
        "secrets": {"credential": {"env": "SERVICE_TOKEN_ENV"}},
        "nodes": [
            {
                "key": "step",
                "type": "python",
                "inputs": {
                    "password": {"ref": ["secrets", "credential"]},
                    "Authorization": "Bearer ${secrets.credential}",
                },
                "config": {"code": 'def main(password: "str"):\n    return {"value": password}'},
            }
        ],
        "edges": [{"source": "step", "target": "END"}],
    }
    WorkflowDefinition.model_validate(definition)
    recorder = DbRunRecorder(lambda: Session(pg_engine))
    recorder.start_run(RunContext(run_id="safe-dsl", workflow_id="wf", definition_snapshot=yaml.safe_dump(definition)))
    with Session(pg_engine) as check:
        row = check.exec(select(WorkflowRun).where(WorkflowRun.run_id == "safe-dsl")).one()
        assert yaml.safe_load(row.definition_snapshot) == definition
    definition["config"] = {"password": "definition-literal-canary"}
    recorder.start_run(
        RunContext(run_id="literal-dsl", workflow_id="wf", definition_snapshot=yaml.safe_dump(definition))
    )
    with Session(pg_engine) as check:
        row = check.exec(select(WorkflowRun).where(WorkflowRun.run_id == "literal-dsl")).one()
        persisted = yaml.safe_load(row.definition_snapshot)
        assert "definition-literal-canary" not in row.definition_snapshot
        assert persisted["config"]["password"] == "***REDACTED***"  # noqa: S105 — redaction marker
        assert persisted["nodes"] == definition["nodes"]
    definition["nodes"][0]["inputs"]["password"] = {"literal": "nested-canary"}
    recorder.start_run(
        RunContext(run_id="nested-literal-dsl", workflow_id="wf", definition_snapshot=yaml.safe_dump(definition))
    )
    with Session(pg_engine) as check:
        row = check.exec(select(WorkflowRun).where(WorkflowRun.run_id == "nested-literal-dsl")).one()
        persisted = yaml.safe_load(row.definition_snapshot)
        assert "nested-canary" not in row.definition_snapshot
        assert persisted["nodes"][0]["inputs"]["password"] == {"literal": "***REDACTED***"}  # noqa: S105
    definition["nodes"][0]["config"]["code"] = (
        'api_key = "plain-canary"\n'
        'password: "str" = "code-literal-canary"\n'
        'def main(password: "str" = "default-canary"):\n'
        '    send(password="kw-canary")\n'
        '    return {"password": "dict-canary", "value": password}'
    )
    recorder.start_run(
        RunContext(run_id="code-literal-dsl", workflow_id="wf", definition_snapshot=yaml.safe_dump(definition))
    )
    with Session(pg_engine) as check:
        row = check.exec(select(WorkflowRun).where(WorkflowRun.run_id == "code-literal-dsl")).one()
        persisted_code = yaml.safe_load(row.definition_snapshot)["nodes"][0]["config"]["code"]
        for canary in ("plain-canary", "code-literal-canary", "default-canary", "kw-canary", "dict-canary"):
            assert canary not in persisted_code
        assert 'api_key = "***"' in persisted_code
        assert 'password: "str" = "***"' in persisted_code
        assert 'def main(password: "str" = "***"):' in persisted_code
        assert 'send(password="***")' in persisted_code
        assert 'return {"password": "***", "value": password}' in persisted_code
        ast.parse(persisted_code)


@pytest.mark.parametrize("node_type", ["llm", "react"])
@pytest.mark.parametrize("max_tokens", [123, "123", 123.0, True, None])
def test_persisted_llm_snapshot_preserves_safe_config_and_masks_unrelated_literals(
    pg_engine: Engine, node_type: str, max_tokens: int | str | float | bool | None
) -> None:
    """Stored LLM-backed definitions remain executable without credential literals."""
    safe_config = {
        "llm_type": "openai",
        "model_name": "example-model",
        "max_tokens": max_tokens,
        "api_key_env": "EXAMPLE_API_KEY",
        "base_url_env": "EXAMPLE_BASE_URL",
        "extra_params": {"payload_api_key_env": "extra-credential-canary"},
    }
    definition = {
        "schema_version": "2",
        "workflow_id": "llm-snapshot",
        "entry_point": "generate",
        "inputs": [{"key": "prompt", "type": "str", "required": True}],
        "secrets": {
            "service_key": {"env": "SERVICE_TOKEN_ENV"},
            "provider_credential": {"provider": "vault-account"},
        },
        "nodes": [
            {
                "key": "generate",
                "type": node_type,
                "inputs": {
                    "prompt": "Answer ${input.prompt} with ${secrets.service_key}",
                    "payload_api_key_env": "input-credential-canary",
                },
                "config": safe_config,
                "outputs": [{"key": "answer", "type": "str"}],
            }
        ],
        "edges": [{"source": "generate", "target": "END"}],
        "config": {"payload_api_key_env": "root-credential-canary"},
    }
    WorkflowDefinition.model_validate(definition)
    config_model = LLMConfig if node_type == "llm" else ReactConfig
    config_model.model_validate(safe_config)
    recorder = DbRunRecorder(lambda: Session(pg_engine))
    recorder.start_run(
        RunContext(
            run_id="llm-snapshot",
            workflow_id="llm-snapshot",
            definition_snapshot=yaml.safe_dump(definition),
        )
    )
    with Session(pg_engine) as check:
        row = check.exec(select(WorkflowRun).where(WorkflowRun.run_id == "llm-snapshot")).one()
        stored = yaml.safe_load(row.definition_snapshot)
        reparsed = WorkflowDefinition.model_validate(stored)
        stored_config = reparsed.nodes[0].config
        assert stored_config["max_tokens"] == max_tokens
        assert type(stored_config["max_tokens"]) is type(max_tokens)
        assert config_model.model_validate(stored_config).model_dump(exclude={"extra_params"}) == config_model.model_validate(
            safe_config
        ).model_dump(exclude={"extra_params"})
        assert stored_config["api_key_env"] == "EXAMPLE_API_KEY"
        assert stored_config["base_url_env"] == "EXAMPLE_BASE_URL"
        assert stored_config["model_name"] == safe_config["model_name"]
        assert stored_config["extra_params"] == {"payload_api_key_env": "***REDACTED***"}  # noqa: S105
        assert reparsed.secrets == WorkflowDefinition.model_validate(definition).secrets
        assert stored["inputs"] == definition["inputs"]
        assert stored["nodes"][0]["inputs"]["prompt"] == definition["nodes"][0]["inputs"]["prompt"]
        assert stored["nodes"][0]["outputs"] == definition["nodes"][0]["outputs"]
        assert stored["nodes"][0]["inputs"]["payload_api_key_env"] == "***REDACTED***"  # noqa: S105
        assert stored["config"]["payload_api_key_env"] == "***REDACTED***"  # noqa: S105
        for canary in ("extra-credential-canary", "input-credential-canary", "root-credential-canary"):
            assert canary not in row.definition_snapshot


def test_invalid_max_tokens_literal_remains_masked(pg_engine: Engine) -> None:
    """An invalid secret-like value does not gain the config-field exemption."""
    definition = {
        "schema_version": "2",
        "workflow_id": "invalid-token-limit",
        "entry_point": "generate",
        "nodes": [
            {"key": "generate", "type": "llm", "config": {"max_tokens": "invalid-token-canary"}}
        ],
        "edges": [{"source": "generate", "target": "END"}],
    }
    WorkflowDefinition.model_validate(definition)
    with pytest.raises(ValueError):
        LLMConfig.model_validate(definition["nodes"][0]["config"])
    recorder = DbRunRecorder(lambda: Session(pg_engine))
    recorder.start_run(
        RunContext(
            run_id="invalid-token-limit",
            workflow_id="invalid-token-limit",
            definition_snapshot=yaml.safe_dump(definition),
        )
    )
    with Session(pg_engine) as check:
        row = check.exec(select(WorkflowRun).where(WorkflowRun.run_id == "invalid-token-limit")).one()
        assert "invalid-token-canary" not in row.definition_snapshot
        assert yaml.safe_load(row.definition_snapshot)["nodes"][0]["config"]["max_tokens"] == "***REDACTED***"  # noqa: S105


def test_nested_literal_under_secret_input_is_masked(pg_engine: Engine) -> None:
    """A secret-named literal container may not bypass snapshot masking."""
    definition = {
        "schema_version": "2",
        "workflow_id": "wf",
        "entry_point": "step",
        "nodes": [{"key": "step", "type": "python", "inputs": {"password": {"literal": "nested-canary"}}}],
        "edges": [{"source": "step", "target": "END"}],
    }
    WorkflowDefinition.model_validate(definition)
    recorder = DbRunRecorder(lambda: Session(pg_engine))
    recorder.start_run(
        RunContext(run_id="nested-alone", workflow_id="wf", definition_snapshot=yaml.safe_dump(definition))
    )
    with Session(pg_engine) as check:
        row = check.exec(select(WorkflowRun).where(WorkflowRun.run_id == "nested-alone")).one()
        persisted = yaml.safe_load(row.definition_snapshot)
        assert "nested-canary" not in row.definition_snapshot
        assert persisted["nodes"][0]["inputs"]["password"] == {"literal": "***REDACTED***"}  # noqa: S105


def test_static_composed_code_credentials_are_masked_without_changing_dynamic_refs(pg_engine: Engine) -> None:
    """Static string expressions are credentials; dynamic refs and annotations remain code."""
    code = (
        'password = "expression-canary" + "tail"\n'
        'api_key = ("nested-canary" + "middle") + "end"\n'
        'cookie = "repeat-canary" * 2\n'
        'token = f"fstring-canary"\n'
        'headers = {"Authorization": "Basic " + "dict-canary"}\n'
        'def main(password: "str" = "default-canary" + "suffix"):\n'
        '    send(password="keyword-canary" + "suffix")\n'
        '    dynamic_password = secrets["password"]\n'
        '    password = "public-prefix" + secrets["password"]\n'
        "    return dynamic_password"
    )
    definition = {
        "schema_version": "2",
        "workflow_id": "wf",
        "entry_point": "step",
        "nodes": [{"key": "step", "type": "python", "config": {"code": code}}],
        "edges": [{"source": "step", "target": "END"}],
    }
    WorkflowDefinition.model_validate(definition)
    PythonConfig.model_validate({"code": code})
    recorder = DbRunRecorder(lambda: Session(pg_engine))
    snapshot = yaml.safe_dump(definition)
    recorder.start_run(RunContext(run_id="static-expression", workflow_id="wf", definition_snapshot=snapshot))
    with Session(pg_engine) as check:
        row = check.exec(select(WorkflowRun).where(WorkflowRun.run_id == "static-expression")).one()
        stored_code = yaml.safe_load(row.definition_snapshot)["nodes"][0]["config"]["code"]
        for canary in (
            "expression-canary",
            "nested-canary",
            "repeat-canary",
            "fstring-canary",
            "dict-canary",
            "default-canary",
            "keyword-canary",
        ):
            assert canary not in stored_code
        assert 'dynamic_password = secrets["password"]' in stored_code
        assert 'password = "public-prefix" + secrets["password"]' in stored_code
        assert 'def main(password: "str"' in stored_code
        ast.parse(stored_code)

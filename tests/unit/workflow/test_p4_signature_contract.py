"""Machine-check P4's frozen public signatures and model field defaults."""

from __future__ import annotations

import ast
import inspect
from dataclasses import MISSING, fields
from pathlib import Path
from typing import Any, get_args, get_type_hints

import pytest
from pydantic_core import PydanticUndefined

from app.workflow import models as workflow_models
from app.workflow import ports, registry, rules, store, validation
from app.workflow.nodes.subworkflow_node import SubWorkflowNodeConfig as ExportedSubWorkflowNodeConfig

pytestmark = pytest.mark.unit


def test_recorder_result_annotation_resolves_without_registry_namespace() -> None:
    """Runtime protocol introspection resolves the shared result type directly."""
    hints = get_type_hints(ports.RunRecorder.finish_run)
    assert hints["result"] is workflow_models.RunResult


def test_registry_result_export_is_shared_model() -> None:
    """Old registry import users and the recorder use one result class."""
    assert registry.RunResult is workflow_models.RunResult


def test_recorder_port_imports_only_shared_data_model() -> None:
    """Even type-checking-only imports cannot point the port back at behavior."""

    def workflow_imports(module_path: Path) -> list[str]:
        tree = ast.parse(module_path.read_text())
        imports: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                if node.level > 0:
                    imports.append("." * node.level + (node.module or ""))
                elif node.module is not None and (
                    node.module == "app.workflow" or node.module.startswith("app.workflow.")
                ):
                    imports.append(node.module)
            elif isinstance(node, ast.Import):
                imports.extend(
                    alias.name
                    for alias in node.names
                    if alias.name == "app.workflow" or alias.name.startswith("app.workflow.")
                )
        return imports

    assert workflow_imports(Path(ports.__file__)) == ["app.workflow.models"]
    assert workflow_imports(Path(workflow_models.__file__)) == []


def signature_evidence() -> dict[str, Any]:
    """Return stable, JSON-ready facts checked against CONTRACT-v2 §4."""
    functions = {
        "rules.check_nesting_kind": rules.check_nesting_kind,
        "rules.check_cycle": rules.check_cycle,
        "rules.check_depth": rules.check_depth,
        "rules.validate_inputs_mapping": rules.validate_inputs_mapping,
        "store.rebuild_references": store.rebuild_references,
        "store.assert_deletable": store.assert_deletable,
        "store.save_definition": store.save_definition,
        "store.load_definition": store.load_definition,
        "store.save_version_snapshot": store.save_version_snapshot,
        "store.sync_workflow_mirrors": store.sync_workflow_mirrors,
        "registry.WorkflowRegistry.__init__": registry.WorkflowRegistry.__init__,
        "registry.WorkflowRegistry.register_workflow": registry.WorkflowRegistry.register_workflow,
        "registry.WorkflowRegistry.delete_workflow": registry.WorkflowRegistry.delete_workflow,
        "registry.WorkflowRegistry.get_workflow": registry.WorkflowRegistry.get_workflow,
        "registry.WorkflowRegistry.has_workflow": registry.WorkflowRegistry.has_workflow,
        "registry.WorkflowRegistry.list_workflows": registry.WorkflowRegistry.list_workflows,
        "registry.WorkflowRegistry.execute_workflow": registry.WorkflowRegistry.execute_workflow,
        "ports.NodeDeps.__init__": ports.NodeDeps.__init__,
        "ports.RunRecorder.start_run": ports.RunRecorder.start_run,
        "ports.RunRecorder.finish_run": ports.RunRecorder.finish_run,
        "ports.RunRecorder.start_node": ports.RunRecorder.start_node,
        "ports.RunRecorder.finish_node": ports.RunRecorder.finish_node,
    }
    models = {
        "rules.SubWorkflowNodeConfig": rules.SubWorkflowNodeConfig,
        "validation.ValidationContext": validation.ValidationContext,
        "validation.WorkflowMeta": validation.WorkflowMeta,
        "store.WorkflowReferenceImpact": store.WorkflowReferenceImpact,
        "store.WorkflowSyncItem": store.WorkflowSyncItem,
        "store.WorkflowSyncReport": store.WorkflowSyncReport,
    }
    return {
        "functions": {name: str(inspect.signature(function)) for name, function in functions.items()},
        "models": {
            name: {
                field_name: {
                    "type": str(field.annotation),
                    "required": field.is_required(),
                    "default": None if field.default is PydanticUndefined else repr(field.default),
                    "factory": None if field.default_factory is None else field.default_factory.__name__,
                }
                for field_name, field in model.model_fields.items()
            }
            for name, model in models.items()
        },
        "dataclasses": {
            name: {
                field.name: {
                    "type": str(field.type),
                    "required": field.default is MISSING and field.default_factory is MISSING,
                    "default": None if field.default is MISSING else repr(field.default),
                    "factory": None if field.default_factory is MISSING else field.default_factory.__name__,
                }
                for field in fields(model)
            }
            for name, model in {
                "registry.RunResult": registry.RunResult,
                "ports.RunContext": ports.RunContext,
            }.items()
        },
        "workflow_runner": str(ports.WorkflowRunner),
        "subworkflow_export_is_shared": ExportedSubWorkflowNodeConfig is rules.SubWorkflowNodeConfig,
    }


def test_p4_public_signatures_match_frozen_contract() -> None:
    """Names, order, kinds, defaults, annotations and return types stay frozen."""
    actual = signature_evidence()
    expected = {
        "rules.check_nesting_kind": "(parent_kind: 'str', child_kind: 'str') -> 'None'",
        "rules.check_cycle": "(references: 'dict[str, set[str]]') -> 'list[str]'",
        "rules.check_depth": "(references: 'dict[str, set[str]]', max_depth: 'int') -> 'list[str]'",
        "rules.validate_inputs_mapping": "(mapping: 'dict[str, Any]', child_inputs: 'list[FieldDef]') -> 'list[str]'",
        "store.rebuild_references": "(session: 'Session', workflow_id: 'str') -> 'None'",
        "store.assert_deletable": "(session: 'Session', workflow_id: 'str') -> 'list[WorkflowReferenceImpact]'",
        "store.save_definition": "(definition: 'dsl.WorkflowDefinition', *, session: 'Session | None' = None) -> 'Path'",
        "store.load_definition": "(session: 'Session', workflow_id: 'str') -> 'dsl.WorkflowDefinition'",
        "store.save_version_snapshot": "(session: 'Session', workflow_id: 'str', body: 'str', *, created_by: 'str | None' = None, comment: 'str | None' = None) -> 'WorkflowVersionAsset'",
        "store.sync_workflow_mirrors": "(session: 'Session', workflow_ids: 'list[str] | None' = None, *, dry_run: 'bool' = False) -> 'WorkflowSyncReport'",
        "registry.WorkflowRegistry.__init__": "(self, *, no_match_policy: \"Literal['raise', 'default']\" = 'raise', deps: 'NodeDeps | None' = None, max_nesting_depth: 'int' = 3, recorder: 'RunRecorder | None' = None) -> 'None'",
        "registry.WorkflowRegistry.register_workflow": "(self, defn: 'WorkflowDefinition', *, default_edges: 'dict[str, str] | None' = None) -> 'str'",
        "registry.WorkflowRegistry.delete_workflow": "(self, workflow_id: 'str') -> 'bool'",
        "registry.WorkflowRegistry.get_workflow": "(self, workflow_id: 'str', *, version: 'int | None' = None) -> 'Any'",
        "registry.WorkflowRegistry.has_workflow": "(self, workflow_id: 'str') -> 'bool'",
        "registry.WorkflowRegistry.list_workflows": "(self) -> 'list[str]'",
        "registry.WorkflowRegistry.execute_workflow": "(self, workflow_id: 'str', payload: 'dict[str, Any]', *, version: 'int | None' = None, run_ctx: 'RunContext | None' = None) -> 'RunResult'",
        "ports.NodeDeps.__init__": "(self, *, chat_model_factory: 'ChatModelFactory | None' = None, workflow_runner: 'WorkflowRunner | None' = None, tool_resolver: 'ToolResolver | None' = None, recorder: 'RunRecorder | None' = None, event_sink: 'EventSink | None' = None, callbacks: 'list[Any] | None' = None, neo4j: 'Neo4jQueryPort | None' = None) -> 'None'",
        "ports.RunRecorder.start_run": "(self, ctx: 'RunContext') -> 'None'",
        "ports.RunRecorder.finish_run": "(self, run_id: 'str', result: 'RunResult') -> 'None'",
        "ports.RunRecorder.start_node": "(self, run_id: 'str', node_key: 'str', node_type: 'str', inputs: 'dict') -> 'None'",
        "ports.RunRecorder.finish_node": "(self, run_id: 'str', node_key: 'str', outputs: 'dict | None', error: 'str | None', meta: 'NodeMeta') -> 'None'",
    }
    assert actual["functions"] == expected
    assert get_args(ports.WorkflowRunner)[0] == [str, dict[str, Any], str]
    assert get_args(ports.WorkflowRunner)[1] == dict[str, Any]
    assert actual["subworkflow_export_is_shared"] is True


def test_p4_model_fields_and_defaults_match_frozen_contract() -> None:
    """P4 additions preserve required fields and exact defaults."""
    models = signature_evidence()["models"]
    assert models["rules.SubWorkflowNodeConfig"] == {
        "workflow_id": {"type": "<class 'str'>", "required": True, "default": None, "factory": None},
        "version": {"type": "int | None", "required": False, "default": "None", "factory": None},
        "inputs_mapping": {"type": "dict[str, typing.Any]", "required": True, "default": None, "factory": None},
        "timeout": {"type": "<class 'int'>", "required": False, "default": "600", "factory": None},
    }
    assert models["validation.ValidationContext"] == {
        "phase": {"type": "<enum 'Phase'>", "required": False, "default": "<Phase.save: 'save'>", "factory": None},
        "known_workflows": {
            "type": "dict[str, app.workflow.validation.WorkflowMeta]",
            "required": False,
            "default": None,
            "factory": "dict",
        },
        "chat_workflow_ids": {"type": "set[str]", "required": False, "default": None, "factory": "set"},
        "workflow_versions": {
            "type": "dict[str, dict[int, app.workflow.dsl.WorkflowDefinition]]",
            "required": False,
            "default": None,
            "factory": "dict",
        },
        "max_nesting_depth": {"type": "<class 'int'>", "required": False, "default": "3", "factory": None},
        # Approved spec-01 tail addition; all original fields remain verbatim.
        "node_admission": {"type": "typing.Literal['submission', 'snapshot']", "required": False, "default": "'submission'", "factory": None},
    }
    assert models["validation.WorkflowMeta"] == {
        "workflow_id": {"type": "<class 'str'>", "required": True, "default": None, "factory": None},
        "kind": {"type": "<class 'str'>", "required": True, "default": None, "factory": None},
        "inputs": {"type": "list[app.workflow.dsl.FieldDef]", "required": False, "default": None, "factory": "list"},
        "versions": {"type": "list[int]", "required": False, "default": None, "factory": "list"},
        "status": {"type": "<class 'str'>", "required": False, "default": "'draft'", "factory": None},
    }
    assert models["store.WorkflowReferenceImpact"] == {
        "workflow_id": {"type": "<class 'str'>", "required": True, "default": None, "factory": None},
        "node_key": {"type": "<class 'str'>", "required": True, "default": None, "factory": None},
    }
    assert models["store.WorkflowSyncItem"] == {
        "workflow_id": {"type": "<class 'str'>", "required": True, "default": None, "factory": None},
        "version": {"type": "int | None", "required": True, "default": None, "factory": None},
        "status": {
            "type": "typing.Literal['unchanged', 'created', 'updated', 'would_create', 'would_update', 'orphan', 'failed']",
            "required": True,
            "default": None,
            "factory": None,
        },
        "db_hash": {"type": "str | None", "required": True, "default": None, "factory": None},
        "disk_hash": {"type": "str | None", "required": True, "default": None, "factory": None},
        "error": {"type": "str | None", "required": True, "default": None, "factory": None},
    }
    assert models["store.WorkflowSyncReport"] == {
        "dry_run": {"type": "<class 'bool'>", "required": True, "default": None, "factory": None},
        "ok": {"type": "<class 'bool'>", "required": True, "default": None, "factory": None},
        "summary": {"type": "dict[str, int]", "required": True, "default": None, "factory": None},
        "items": {
            "type": "list[app.workflow.store.WorkflowSyncItem]",
            "required": True,
            "default": None,
            "factory": None,
        },
    }


def test_run_result_and_context_fields_remain_frozen() -> None:
    """P4 preserves the P3 run envelope and root/child trace context defaults."""
    dataclasses = signature_evidence()["dataclasses"]
    assert list(dataclasses["registry.RunResult"]) == [
        "workflow_id",
        "run_id",
        "output",
        "execution_logs",
        "started_at",
        "finished_at",
        "status",
        "error_message",
        "workflow_version",
        "root_run_id",
    ]
    assert [field["required"] for field in dataclasses["registry.RunResult"].values()] == [
        True,
        True,
        True,
        True,
        True,
        True,
        False,
        False,
        False,
        False,
    ]
    assert {key: value["type"] for key, value in dataclasses["registry.RunResult"].items()} == {
        "workflow_id": "str",
        "run_id": "str",
        "output": "dict[str, Any]",
        "execution_logs": "list[ExecutionLog]",
        "started_at": "datetime",
        "finished_at": "datetime",
        "status": "Literal['success', 'failed']",
        "error_message": "str | None",
        "workflow_version": "int",
        "root_run_id": "str",
    }
    assert {key: value["default"] for key, value in dataclasses["registry.RunResult"].items()} == {
        "workflow_id": None,
        "run_id": None,
        "output": None,
        "execution_logs": None,
        "started_at": None,
        "finished_at": None,
        "status": "'success'",
        "error_message": "None",
        "workflow_version": "1",
        "root_run_id": "''",
    }
    assert all(value["factory"] is None for value in dataclasses["registry.RunResult"].values())
    assert list(dataclasses["ports.RunContext"]) == [
        "run_id",
        "workflow_id",
        "workflow_version",
        "kind",
        "mode",
        "trigger",
        "root_run_id",
        "parent_run_id",
        "parent_node_key",
        "session_id",
        "trace_id",
        "definition_snapshot",
        "created_by",
        "input_data",
    ]
    assert {key: value["type"] for key, value in dataclasses["ports.RunContext"].items()} == {
        "run_id": "str",
        "workflow_id": "str",
        "workflow_version": "int",
        "kind": "str",
        "mode": "str",
        "trigger": "str",
        "root_run_id": "str",
        "parent_run_id": "str | None",
        "parent_node_key": "str | None",
        "session_id": "str | None",
        "trace_id": "str",
        "definition_snapshot": "str",
        "created_by": "str | None",
        "input_data": "dict[str, Any]",
    }
    assert {key: value["default"] for key, value in dataclasses["ports.RunContext"].items()} == {
        "run_id": None,
        "workflow_id": None,
        "workflow_version": "1",
        "kind": "'task'",
        "mode": "'release'",
        "trigger": "'api'",
        "root_run_id": "''",
        "parent_run_id": "None",
        "parent_node_key": "None",
        "session_id": "None",
        "trace_id": "''",
        "definition_snapshot": "''",
        "created_by": "None",
        "input_data": None,
    }
    assert {key: value["factory"] for key, value in dataclasses["ports.RunContext"].items()} == {
        **{key: None for key in dataclasses["ports.RunContext"] if key != "input_data"},
        "input_data": "dict",
    }

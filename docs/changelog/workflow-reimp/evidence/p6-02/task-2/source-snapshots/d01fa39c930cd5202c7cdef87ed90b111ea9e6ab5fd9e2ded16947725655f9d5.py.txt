"""Unit tests for app.workflow.models: exception family + ExecutionLog (CONTRACT §5)."""

from datetime import datetime
from importlib import import_module
from pathlib import Path

import pytest

from app.workflow import models
from app.workflow.models import (
    ConditionNotMatchedError,
    ConfigError,
    ContractMismatchError,
    ExecutionLog,
    HTTPNodeError,
    InvalidRefError,
    LLMNodeError,
    LoopLimitExceededError,
    MissingRefError,
    NestedWorkflowError,
    PythonNodeError,
    WorkflowEngineError,
    WorkflowNotFoundError,
    WorkflowRuleError,
    WorkflowValidationError,
    WriteOutOfScopeError,
)


@pytest.mark.unit
def test_exception_hierarchy() -> None:
    """Every exception in the CONTRACT §5 frozen block subclasses WorkflowEngineError."""
    assert issubclass(WorkflowEngineError, Exception)
    for exc_type in (
        ConfigError,
        WorkflowNotFoundError,
        ConditionNotMatchedError,
        LLMNodeError,
        HTTPNodeError,
        PythonNodeError,
        WorkflowValidationError,
        NestedWorkflowError,
        MissingRefError,
        InvalidRefError,
        WriteOutOfScopeError,
        ContractMismatchError,
        LoopLimitExceededError,
        WorkflowRuleError,
    ):
        assert issubclass(exc_type, WorkflowEngineError)
        assert issubclass(exc_type, Exception)


@pytest.mark.unit
def test_validation_error_single_point_of_definition() -> None:
    """Guard (CONTRACT §5): WorkflowValidationError is defined in models.py, not re-defined in security.py."""
    assert WorkflowValidationError.__module__ == "app.workflow.models"

    security = import_module("app.workflow.security")
    assert security.WorkflowValidationError is WorkflowValidationError
    assert "class WorkflowValidationError" not in Path(str(security.__file__)).read_text(encoding="utf-8")


@pytest.mark.unit
def test_no_domain_residue_in_models() -> None:
    """Guard (R2/C2): models.py carries no legacy domain field literals."""
    source = Path(models.__file__).read_text(encoding="utf-8")
    for residue in ("circle_", "planner_", "worker_", "dispatcher"):
        assert residue not in source, f"domain residue found in models.py: {residue}"


@pytest.mark.unit
def test_v1_models_are_gone() -> None:
    """The v1 YAML model layer retired with the v1 engine; DSL models live in app.workflow.dsl."""
    for retired in (
        "NodeType",
        "StateFieldSchema",
        "NodeDefinition",
        "EdgeDefinition",
        "OperatorLog",
        "WorkflowDefinition",
        "parse_definition",
        "load_definition_from_yaml",
    ):
        assert not hasattr(models, retired), f"v1 symbol survived retirement: {retired}"


@pytest.mark.unit
def test_execution_log_defaults() -> None:
    """ExecutionLog stamps a datetime and leaves error open."""
    log = ExecutionLog(
        node_name="n1",
        node_type="llm",
        input_data={"a": 1},
        output_data={"b": 2},
        execution_time_ms=1.5,
    )
    assert log.error is None
    assert isinstance(log.timestamp, datetime)
    assert log.input_data == {"a": 1}
    assert log.output_data == {"b": 2}

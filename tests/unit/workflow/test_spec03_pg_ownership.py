"""Only the explicitly selected suite and exact owned container can create schemas."""

import json
from typing import Any

import pytest

from tests.integration.workflow import p6_debug_pg_fixtures as fixtures

pytestmark = pytest.mark.unit


class _IdentityConnection:
    def __enter__(self) -> "_IdentityConnection":
        return self

    def __exit__(self, *_args: Any) -> None:
        return None

    def execute(self, _statement: Any) -> "_IdentityConnection":
        return self

    def one(self) -> tuple[str, str]:
        return "workflow_fix01_test", "workflow_test"

    def scalar(self, _statement: Any) -> str:
        return "w9e5c1a7f3d4"


class _IdentityEngine:
    def connect(self) -> _IdentityConnection:
        return _IdentityConnection()

    def dispose(self) -> None:
        return None


@pytest.mark.parametrize("suite", ["02", "03"])
def test_explicit_suite_ownership_accepts_only_its_matching_name_and_labels(
    monkeypatch: pytest.MonkeyPatch, suite: str
) -> None:
    """Test harness suite selection does not broaden database/container identity."""
    name = f"pml-spec{suite}-final-pg-01234567"
    monkeypatch.setenv("P6_ALLOW_PG", "1")
    monkeypatch.setenv("WORKFLOW_TEST_SPEC", suite)
    monkeypatch.setenv(
        "WORKFLOW_TEST_DATABASE_URL", "postgresql+psycopg2://workflow_test:offline@127.0.0.1:15449/workflow_fix01_test"
    )
    monkeypatch.setenv("WORKFLOW_TEST_CONTAINER_NAME", name)
    monkeypatch.setenv("WORKFLOW_TEST_CONTAINER_ID", "a" * 64)
    info: dict[str, Any] = {
        "Id": "a" * 64,
        "Name": "/" + name,
        "State": {"Running": True},
        "Config": {
            "Labels": {"codex.task": "workflow-config-redesign-spec" + suite, "codex.purpose": "final-verification"}
        },
        "NetworkSettings": {"Ports": {"5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": "15449"}]}},
    }
    monkeypatch.setattr(fixtures.subprocess, "check_output", lambda _argv: json.dumps([info]).encode())
    monkeypatch.setattr(fixtures, "create_engine", lambda *_a, **_kw: _IdentityEngine())
    assert fixtures.retained_identity().database == "workflow_fix01_test"
    info["Config"]["Labels"]["codex.task"] = "other-task"
    with pytest.raises(AssertionError):
        fixtures.retained_identity()

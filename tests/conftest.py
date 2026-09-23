"""Shared pytest fixtures for the test suite."""

from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from dotenv import load_dotenv

from app.workflow import store

load_dotenv()


def unwrap(response: Any, *, expected_code: int | None = None) -> Any:
    """Unwrap the ApiResponse envelope of an httpx/TestClient response.

    Asserts the body is a well-formed envelope (``code``/``message``/``data``
    all present) and returns its ``data`` payload, so tests keep reading the
    endpoint's original projection. ``expected_code`` optionally pins the
    envelope code (which mirrors the HTTP status by design).

    Args:
        response: A TestClient/httpx response whose body is an ApiResponse.
        expected_code: When given, the envelope ``code`` must equal it.

    Returns:
        The envelope's ``data`` field (None for DELETE/void endpoints).
    """
    body = response.json()
    assert isinstance(body, dict), f"envelope must be a JSON object, got: {body!r}"
    for key in ("code", "message", "data"):
        assert key in body, f"envelope missing '{key}' key: {body!r}"
    if expected_code is not None:
        assert body["code"] == expected_code, f"envelope code {body['code']} != {expected_code}"
    return body["data"]


@pytest.fixture(autouse=True)
def restore_node_registry() -> Generator[None, None, None]:
    """Snapshot and restore the node type registry around each test (D7/AD-08).

    Test files register their own throwaway node types (probe, fail_leak, …);
    this fixture keeps those registrations from leaking across tests.
    """
    from app.workflow.nodes import factory  # noqa: PLC0415 — import inside fixture per AD-08

    snapshot = dict(factory._NODE_REGISTRY)  # noqa: SLF001 — private access per AD-08 spec
    yield
    factory._NODE_REGISTRY.clear()  # noqa: SLF001
    factory._NODE_REGISTRY.update(snapshot)  # noqa: SLF001


@pytest.fixture()
def isolated_user_workflow_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point ``user_workflow_dir`` at an empty tmp dir for the duration of a test.

    ``build_registry`` scans the real ``app/workflow/config/user`` on top of the
    directory it is given, so YAML saved through the designer at runtime both
    leaks into registry-content assertions and shadows a same-id example.
    Modules that build a registry opt in via ``pytest.mark.usefixtures``;
    ``test_store`` stays out because it asserts the real path shape.
    """
    empty = tmp_path / "user_workflows"
    empty.mkdir()
    monkeypatch.setattr(store, "user_workflow_dir", lambda: empty)
    return empty

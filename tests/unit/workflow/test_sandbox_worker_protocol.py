"""Worker protocol behavior without changing this pytest process's resource limits."""

import io
import json
from typing import Any

import pytest

from app.workflow import sandbox_worker as worker

pytestmark = pytest.mark.unit


def _run_worker(monkeypatch: pytest.MonkeyPatch, payload: str) -> tuple[int, dict[str, Any]]:
    frames: list[tuple[int, bytes]] = []

    def write(fd: int, data: bytes) -> int:
        frames.append((fd, data))
        return len(data)

    with monkeypatch.context() as patch:
        patch.setattr(worker.sys, "stdin", io.StringIO(payload))
        patch.setattr(worker.sys, "stdout", io.StringIO())
        patch.setattr(worker.os, "write", write)
        # Real limits/child isolation remain covered by integration tests.
        patch.setattr(worker.resource, "setrlimit", lambda *_: None)
        status = worker.main()
    assert len(frames) == 1
    assert frames[0][0] == 1
    return status, json.loads(frames[0][1])


@pytest.mark.parametrize(
    "payload,expected",
    [
        ({"code": 'print("noise", flush=True)\nreturn {"n": state["n"] + 1}', "state": {"n": 2}}, {"n": 3}),
        ({"code": 'def main(n):\n    return {"n": n + 1}', "inputs": {"n": 4}}, {"n": 5}),
    ],
)
def test_success_emits_exactly_one_json_document_despite_user_prints(
    monkeypatch: pytest.MonkeyPatch, payload: dict[str, Any], expected: dict[str, Any]
) -> None:
    """User stdout cannot corrupt the result protocol or bound input values."""
    status, response = _run_worker(monkeypatch, json.dumps(payload))
    assert status == 0
    assert response["ok"] is True
    assert response["output"] == expected
    assert {"RLIMIT_AS", "RLIMIT_CPU", "RLIMIT_FSIZE"} <= set(response["limits"]["applied"])


@pytest.mark.parametrize(
    "payload,status,error",
    [
        ({"code": "return ("}, 2, "failed to compile"),
        ({"code": 'return {"value": 1 / 0}'}, 0, "ZeroDivisionError"),
        ({"code": "return []"}, 0, "must return a dict"),
        ({"code": 'return {"value": {1, 2}}'}, 0, "not JSON-serializable"),
        ({"code": "value = 1", "inputs": {}}, 0, "defines no 'main'"),
        ({"code": "import socket\nreturn {}"}, 0, "import of socket is not allowed"),
    ],
)
def test_user_failures_keep_the_protocol_and_exit_classification(
    monkeypatch: pytest.MonkeyPatch, payload: dict[str, Any], status: int, error: str
) -> None:
    """Compilation, execution and serialization failures remain distinct wire outcomes."""
    actual_status, response = _run_worker(monkeypatch, json.dumps(payload))
    assert actual_status == status
    assert response["ok"] is False
    assert error in response["error"]
    assert "output" not in response


def test_malformed_stdin_is_a_worker_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """An unreadable request is a worker failure rather than a user-code failure."""
    status, response = _run_worker(monkeypatch, "{broken")
    assert status == 3
    assert response == {"ok": False, "error": "worker received a malformed stdin document", "limits": {}}


def test_a_refused_limit_does_not_skip_the_remaining_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    """A platform refusal cannot silently disable unrelated resource protections."""
    calls: list[tuple[int, tuple[int, int]]] = []

    def setrlimit(kind: int, limits: tuple[int, int]) -> None:
        calls.append((kind, limits))
        if kind == worker.resource.RLIMIT_AS:
            raise ValueError("platform refused address-space limit")
        if kind == worker.resource.RLIMIT_CPU:
            raise OSError("platform refused CPU limit")

    monkeypatch.setattr(worker.resource, "setrlimit", setrlimit)
    monkeypatch.delattr(worker.resource, "RLIMIT_NPROC", raising=False)
    report = worker._apply_limits({"max_memory_mb": 16, "timeout_s": 2.1})
    assert calls == [
        (worker.resource.RLIMIT_AS, (16 * 1024 * 1024, 16 * 1024 * 1024)),
        (worker.resource.RLIMIT_CPU, (3, 3)),
        (worker.resource.RLIMIT_FSIZE, (0, 0)),
    ]
    assert report == {"applied": ["RLIMIT_FSIZE"], "refused": ["RLIMIT_AS:ValueError", "RLIMIT_CPU:OSError"]}

"""Callback propagation and usage stay local to each LLM attempt."""

from typing import Any

import pytest
import tenacity
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from app.workflow._audit import _NODE_META
from app.workflow.nodes.llm_node import LLMNode
from app.workflow.ports import NodeDeps, NodeMeta
from app.workflow.var_pool import VarPool

pytestmark = pytest.mark.unit


class RecordingChatModel:
    """Record the real invocation boundary and optionally fail first attempt."""

    def __init__(self, fail: bool = False) -> None:
        """Initialize invocation capture."""
        self.calls: list[dict[str, Any]] = []
        self.fail = fail

    def invoke(self, messages: Any, config: Any = None) -> AIMessage:
        """Return usage or a retryable provider failure."""
        self.calls.append({"messages": messages, "config": config})
        if self.fail and len(self.calls) == 1:
            error = RuntimeError("retry")
            error.status_code = 503  # type: ignore[attr-defined]
            raise error
        return AIMessage(content="ok", usage_metadata={"input_tokens": 2, "output_tokens": 3, "total_tokens": 5})


class EqualHandler(BaseCallbackHandler):
    """Distinct handler identities that happen to compare equal."""

    def __eq__(self, other: Any) -> bool:
        """Compare values while keeping distinct callback identities."""
        return isinstance(other, EqualHandler)


@pytest.mark.parametrize("equal", [False, True])
@pytest.mark.parametrize("fail", [False, True])
@pytest.mark.parametrize("with_deps", [False, True])
def test_parent_config_and_distinct_callbacks_survive_each_attempt(
    monkeypatch: pytest.MonkeyPatch, fail: bool, with_deps: bool, equal: bool
) -> None:
    """Dropping parent config, duplicating callbacks or ignoring usage breaks this."""
    monkeypatch.setattr(tenacity.nap, "sleep", lambda _: None)
    model = RecordingChatModel(fail)
    parent = EqualHandler() if equal else BaseCallbackHandler()
    extra = EqualHandler() if equal else BaseCallbackHandler()
    deps = NodeDeps(chat_model_factory=lambda *_: model, callbacks=[parent, extra, extra] if with_deps else None)
    node = LLMNode("llm", {"provider_ref": "fake/model"}, {"user_prompt": "hi"}, deps=deps)
    meta = NodeMeta()
    token = _NODE_META.set(meta)
    try:
        result = RunnableLambda(lambda _: node.execute(VarPool({}, writer_key="llm"))).invoke(
            {}, config={"callbacks": [parent], "metadata": {"label": "original"}, "configurable": {"thread_id": "abc"}}
        )
    finally:
        _NODE_META.reset(token)
    assert result["response"] == "ok"
    assert len(model.calls) == (2 if fail else 1)
    for call in model.calls:
        config = call["config"]
        assert config is not None
        callbacks = config["callbacks"]
        handlers = callbacks if isinstance(callbacks, list) else callbacks.handlers
        assert sum(item is parent for item in handlers) == 1
        assert sum(item is extra for item in handlers) == int(with_deps)
        assert callbacks.parent_run_id is not None
        assert config["metadata"]["label"] == "original"
        assert config["configurable"]["thread_id"] == "abc"
        assert call["messages"][1].content == "hi"
    assert meta.tokens == {"in": 2, "out": 3, "total": 5}
    assert meta.attempt == (2 if fail else 1)
    assert _NODE_META.get() is None

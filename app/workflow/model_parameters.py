"""Verify explicit sampling survives SDK construction before a model request."""

from collections.abc import Mapping
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_openai.chat_models.base import BaseChatOpenAI
from langchain_anthropic import ChatAnthropic


def validate_explicit_sampling(client: Any, parameters: Mapping[str, Any]) -> None:
    """SDK adapters must retain explicit values; host fakes retain their own protocol."""
    if not isinstance(client, BaseChatModel):
        return
    explicit = {
        key: parameters[key] for key in ("temperature", "top_p", "max_tokens") if parameters.get(key) is not None
    }
    if not explicit:
        return
    for key in ("temperature", "top_p", "max_tokens"):
        if key not in parameters or parameters[key] is None:
            continue
        if getattr(client, key, None) != parameters[key]:
            raise ValueError(f"model adapter cannot preserve explicit {key}")
    if isinstance(client, (BaseChatOpenAI, ChatAnthropic)):
        # These verified SDK serializers are local and make no transport call.
        payload = client._get_request_payload([HumanMessage(content="sampling parameter validation")])
        for key, value in explicit.items():
            aliases = ("max_tokens", "max_completion_tokens", "max_output_tokens") if key == "max_tokens" else (key,)
            if not any(alias in payload and payload[alias] == value for alias in aliases):
                raise ValueError(f"model adapter cannot serialize explicit {key}")

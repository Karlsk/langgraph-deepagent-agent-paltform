"""Private LangChain configuration merge shared by registry and LLM attempts."""

from typing import Any

from langchain_core.runnables.config import RunnableConfig, ensure_config, get_callback_manager_for_config


def _invocation_config(callbacks: list[Any] | None) -> RunnableConfig:
    """Retain the current parent manager, adding injected handlers by identity."""
    config = ensure_config()
    manager = get_callback_manager_for_config(config).copy()
    for callback in callbacks or []:
        if not any(handler is callback for handler in manager.handlers):
            # LangChain add_handler uses equality, but the injection contract
            # deduplicates identities. Both lists belong to this copied manager.
            manager.handlers.append(callback)
            if not any(handler is callback for handler in manager.inheritable_handlers):
                manager.inheritable_handlers.append(callback)
    config["callbacks"] = manager
    return config

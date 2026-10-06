"""Host services with compatible exports resolved only when requested."""

from importlib import import_module
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from app.services.database import database_service as database_service
    from app.services.llm import LLMRegistry as LLMRegistry, llm_service as llm_service

__all__ = ["database_service", "LLMRegistry", "llm_service"]

_EXPORT_MODULES = {
    "database_service": "app.services.database",
    "LLMRegistry": "app.services.llm",
    "llm_service": "app.services.llm",
}


def __getattr__(name: str) -> Any:
    """Preserve old object identities without initializing unrelated services."""
    module = _EXPORT_MODULES.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(import_module(module), name)


def __dir__() -> list[str]:
    """Keep the previous exported names discoverable before lazy access."""
    return sorted(set(globals()) | set(__all__))

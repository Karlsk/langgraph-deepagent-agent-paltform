"""Application configuration management.

This module handles environment-specific configuration loading, parsing, and management
for the application. It includes environment detection, .env file loading, and
configuration value parsing.
"""

import logging
import math
import os
from datetime import datetime
from email.utils import format_datetime, parsedate_to_datetime
from enum import Enum
from pathlib import Path

from dotenv import load_dotenv


# Define environment types
class Environment(str, Enum):
    """Application environment types.

    Defines the possible environments the application can run in:
    development, staging, production, and test.
    """

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"
    TEST = "test"


# Determine environment
def get_environment() -> Environment:
    """Get the current environment.

    Returns:
        Environment: The current environment (development, staging, production, or test)
    """
    match os.getenv("APP_ENV", "development").lower():
        case "production" | "prod":
            return Environment.PRODUCTION
        case "staging" | "stage":
            return Environment.STAGING
        case "test":
            return Environment.TEST
        case _:
            return Environment.DEVELOPMENT


# Load appropriate .env file based on environment
def load_env_file():
    """Load environment-specific .env file."""
    env = get_environment()
    print(f"Loading environment: {env}")
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))

    # Define env files in priority order
    env_files = [
        os.path.join(base_dir, f".env.{env.value}.local"),
        os.path.join(base_dir, f".env.{env.value}"),
        os.path.join(base_dir, ".env.local"),
        os.path.join(base_dir, ".env"),
    ]

    # Load the first env file that exists
    for env_file in env_files:
        if os.path.isfile(env_file):
            load_dotenv(dotenv_path=env_file)
            print(f"Loaded environment from {env_file}")
            return env_file

    # Fall back to default if no env file found
    return None


ENV_FILE = load_env_file()


def positive_env_number(key: str, default: float, *, integer: bool = False) -> float:
    """Reject zero, negative and non-finite budgets before opening resources."""
    value = float(os.getenv(key, str(default)))
    if not math.isfinite(value) or value <= 0 or (integer and not value.is_integer()):
        raise ValueError(f"{key} must be a positive {'integer' if integer else 'finite number'}")
    return value


# Parse list values from environment variables
def parse_list_from_env(env_key, default=None):
    """Parse a comma-separated list from an environment variable."""
    value = os.getenv(env_key)
    if not value:
        return default or []

    # Remove quotes if they exist
    value = value.strip("\"'")
    # Handle single value case
    if "," not in value:
        return [value]
    # Split comma-separated values
    return [item.strip() for item in value.split(",") if item.strip()]


# Parse dict of lists from environment variables with prefix
def parse_dict_of_lists_from_env(prefix, default_dict=None):
    """Parse dictionary of lists from environment variables with a common prefix."""
    result = default_dict or {}

    # Look for all env vars with the given prefix
    for key, value in os.environ.items():
        if key.startswith(prefix):
            endpoint = key[len(prefix) :].lower()  # Extract endpoint name
            # Parse the values for this endpoint
            if value:
                value = value.strip("\"'")
                if "," in value:
                    result[endpoint] = [item.strip() for item in value.split(",") if item.strip()]
                else:
                    result[endpoint] = [value]

    return result


def parse_http_date_from_env(env_key: str) -> datetime | None:
    """Read an optional canonical HTTP-date (IMF-fixdate, GMT), rejecting invalid values."""
    value = os.getenv(env_key)
    if value is None or value == "":
        return None
    try:
        parsed = parsedate_to_datetime(value)
        if format_datetime(parsed, usegmt=True) != value:
            raise ValueError("not a canonical HTTP-date")
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError(f"{env_key} must be an HTTP-date, e.g. Wed, 30 Sep 2026 00:00:00 GMT") from exc
    return parsed


class Settings:
    """Application settings without using pydantic."""

    WORKFLOW_SNIPPET_MAX_REQUEST_BYTES: int
    WORKFLOW_SNIPPET_MAX_RESPONSE_BYTES: int
    WORKFLOW_SNIPPET_MAX_NODES: int
    WORKFLOW_SNIPPET_MAX_GRAPH_NODES: int
    WORKFLOW_SNIPPET_MAX_GRAPH_EDGES: int
    WORKFLOW_SNIPPET_MAX_JSON_DEPTH: int
    WORKFLOW_NODE_DEBUG_MAX_TIMEOUT_SECONDS: int
    WORKFLOW_NODE_DEBUG_MAX_REQUEST_BYTES: int
    WORKFLOW_NODE_DEBUG_MAX_PROCESS_NODES: int
    WORKFLOW_NODE_DEBUG_MAX_PROCESS_BYTES: int
    WORKFLOW_NODE_DEBUG_MAX_RESULT_BYTES: int

    def __init__(self):
        """Initialize application settings from environment variables.

        Loads and sets all configuration values from environment variables,
        with appropriate defaults for each setting. Also applies
        environment-specific overrides based on the current environment.
        """
        # Set the environment
        self.ENVIRONMENT = get_environment()

        # Application Settings
        self.PROJECT_NAME = os.getenv("PROJECT_NAME", "FastAPI LangGraph Template")
        self.VERSION = os.getenv("VERSION", "1.0.0")
        self.DESCRIPTION = os.getenv(
            "DESCRIPTION", "A production-ready FastAPI template with LangGraph and Langfuse integration"
        )
        self.API_V1_STR = os.getenv("API_V1_STR", "/api/v1")
        self.DEBUG = os.getenv("DEBUG", "false").lower() in ("true", "1", "t", "yes")

        # CORS Settings
        self.ALLOWED_ORIGINS = parse_list_from_env("ALLOWED_ORIGINS", ["*"])

        # Langfuse Configuration
        self.LANGFUSE_TRACING_ENABLED = os.getenv("LANGFUSE_TRACING_ENABLED", "true").lower() in (
            "true",
            "1",
            "t",
            "yes",
        )
        self.LANGFUSE_PUBLIC_KEY = os.getenv("LANGFUSE_PUBLIC_KEY", "")
        self.LANGFUSE_SECRET_KEY = os.getenv("LANGFUSE_SECRET_KEY", "")
        self.LANGFUSE_HOST = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")

        # LangGraph Configuration
        self.OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
        self.DEFAULT_LLM_MODEL = os.getenv("DEFAULT_LLM_MODEL", "gpt-5-mini")
        # Ordered model fallback chain for LLMService; falls back to the
        # default model when unset so the registry is never empty.
        self.LLM_MODELS = parse_list_from_env("LLM_MODELS", []) or [self.DEFAULT_LLM_MODEL]
        self.DEFAULT_LLM_TEMPERATURE = float(os.getenv("DEFAULT_LLM_TEMPERATURE", "0.2"))
        self.MAX_TOKENS = int(os.getenv("MAX_TOKENS", "2000"))
        self.MAX_LLM_CALL_RETRIES = int(os.getenv("MAX_LLM_CALL_RETRIES", "3"))
        self.LLM_TOTAL_TIMEOUT = int(os.getenv("LLM_TOTAL_TIMEOUT", "60"))
        # G3 §11.4.4: global fallback compression threshold (tokens) used when
        # AgentApp.context_size is NULL; every app gets SummarizationMiddleware.
        self.DEFAULT_AGENT_CONTEXT_SIZE = int(os.getenv("DEFAULT_AGENT_CONTEXT_SIZE", "128000"))

        # Long term memory Configuration
        # Fact-extraction LLM follows DEFAULT_LLM_MODEL so it always matches the
        # configured gateway (OpenAI-specific model names break non-OpenAI endpoints).
        self.LONG_TERM_MEMORY_MODEL = os.getenv("LONG_TERM_MEMORY_MODEL", self.DEFAULT_LLM_MODEL)
        self.LONG_TERM_MEMORY_EMBEDDER_MODEL = os.getenv("LONG_TERM_MEMORY_EMBEDDER_MODEL", "text-embedding-3-small")
        # Independent embedder endpoint: many chat gateways have no usable
        # /embeddings. Empty values fall back to OPENAI_BASE_URL / OPENAI_API_KEY
        # inside mem0 (see mem0 embeddings/openai.py).
        self.LONG_TERM_MEMORY_EMBEDDER_BASE_URL = os.getenv("LONG_TERM_MEMORY_EMBEDDER_BASE_URL", "")
        self.LONG_TERM_MEMORY_EMBEDDER_API_KEY = os.getenv("LONG_TERM_MEMORY_EMBEDDER_API_KEY", "")
        # Must match the embedder model's real dimensions (mem0 always sends
        # this as the `dimensions` parameter); changing it requires rebuilding
        # the pgvector collection (collection dims are fixed at creation time).
        self.LONG_TERM_MEMORY_EMBEDDER_DIMS = int(os.getenv("LONG_TERM_MEMORY_EMBEDDER_DIMS", "1536"))
        self.LONG_TERM_MEMORY_COLLECTION_NAME = os.getenv("LONG_TERM_MEMORY_COLLECTION_NAME", "longterm_memory")
        # JWT Configuration
        self.JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "")
        self.JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
        self.JWT_ACCESS_TOKEN_EXPIRE_DAYS = int(os.getenv("JWT_ACCESS_TOKEN_EXPIRE_DAYS", "7"))
        self.JWT_REFRESH_TOKEN_EXPIRE_DAYS = int(os.getenv("JWT_REFRESH_TOKEN_EXPIRE_DAYS", "30"))

        try:
            self.WORKFLOW_SUBWORKFLOW_MAX_DEPTH = int(os.getenv("WORKFLOW_SUBWORKFLOW_MAX_DEPTH", "3"))
            if self.WORKFLOW_SUBWORKFLOW_MAX_DEPTH <= 0:
                raise ValueError("nonpositive nesting depth")
        except ValueError as exc:
            raise ValueError("WORKFLOW_SUBWORKFLOW_MAX_DEPTH must be a positive integer") from exc
        # Temporary node debug limits are independent from persisted audit retention.
        for name, default in (
            ("TIMEOUT_SECONDS", 600),
            ("REQUEST_BYTES", 2097152),
            ("PROCESS_NODES", 1000),
            ("PROCESS_BYTES", 2097152),
            ("RESULT_BYTES", 2097152),
        ):
            key = "WORKFLOW_NODE_DEBUG_MAX_" + name
            try:
                value = int(os.getenv(key, str(default)))
                if value <= 0:
                    raise ValueError("nonpositive debug limit")
            except ValueError as exc:
                raise ValueError(f"{key} must be a positive integer") from exc
            setattr(self, key, value)
        for name, default in (
            ("REQUEST_BYTES", 4194304),
            ("RESPONSE_BYTES", 4194304),
            ("NODES", 512),
            ("GRAPH_NODES", 2048),
            ("GRAPH_EDGES", 8192),
            ("JSON_DEPTH", 64),
        ):
            key = "WORKFLOW_SNIPPET_MAX_" + name
            try:
                value = int(os.getenv(key, str(default)))
                if value <= 0:
                    raise ValueError("nonpositive snippet limit")
            except ValueError as exc:
                raise ValueError(f"{key} must be a positive integer") from exc
            setattr(self, key, value)
        # Old flat run lists remain available for one version cycle; no rolling sunset.
        self.WORKFLOW_RUNS_SUNSET_AT = parse_http_date_from_env("WORKFLOW_RUNS_SUNSET_AT")
        self.WORKFLOW_EXECUTE_SUNSET_AT = parse_http_date_from_env("WORKFLOW_EXECUTE_SUNSET_AT")
        # Explicit host maintenance only; this setting never starts a scheduler.
        try:
            self.WORKFLOW_DEBUG_RUN_TTL = int(os.getenv("WORKFLOW_DEBUG_RUN_TTL", "7"))
            if self.WORKFLOW_DEBUG_RUN_TTL <= 0:
                raise ValueError("nonpositive retention")
        except ValueError as exc:
            raise ValueError("WORKFLOW_DEBUG_RUN_TTL must be a positive integer number of days") from exc

        # Workflow HTTP SSRF allowlist (spec-20: optional host whitelist, env-only)
        # Empty list = allow all public hosts (private networks always blocked)
        self.WORKFLOW_HTTP_ALLOWED_HOSTS: list[str] = parse_list_from_env("WORKFLOW_HTTP_ALLOWED_HOSTS", [])

        # Workspace roots (G2 three-layer layout; spec-g2-workspace v3.3 §2.2).
        # DATA_ROOT is the single parent of global/, agents/<app_id>/ and
        # users/. The legacy SKILLS_ROOT env is honored one major version for
        # backward compatibility: when only SKILLS_ROOT is set, DATA_ROOT
        # falls back to its parent so both roots stay on the same volume.
        _skills_root_env = os.getenv("SKILLS_ROOT", "")
        _data_root_env = os.getenv("DATA_ROOT", "")
        self.SKILLS_ROOT = _skills_root_env or "./data/skills"  # DEPRECATED (G2): use DATA_ROOT
        if _data_root_env:
            self.DATA_ROOT = _data_root_env
        elif _skills_root_env:
            self.DATA_ROOT = str(Path(_skills_root_env).parent)
            logging.getLogger(__name__).warning(
                "SKILLS_ROOT env is deprecated (G2 v3): set DATA_ROOT instead; DATA_ROOT fell back to its parent: %s",
                self.DATA_ROOT,
            )
        else:
            self.DATA_ROOT = "./data"
        # Legacy on-disk layout detection (spec §10.2): old {SKILLS_ROOT}/global
        # data that has not been migrated to {DATA_ROOT}/global/skills yet.
        if (Path(self.SKILLS_ROOT) / "global").is_dir() and not (Path(self.DATA_ROOT) / "global").is_dir():
            logging.getLogger(__name__).warning(
                "skills_root_legacy_detected: legacy skills at %s/global; run "
                "scripts/migrate_workspace.py --apply to migrate to %s/global/skills",
                self.SKILLS_ROOT,
                self.DATA_ROOT,
            )

        # MCP stdio command allowlist (phase-1 command-surface lockdown;
        # comma-separated executable basenames accepted as stdio commands).
        self.MCP_STDIO_ALLOWED_COMMANDS = [
            part.strip().lower()
            for part in os.getenv("MCP_STDIO_ALLOWED_COMMANDS", "python,node,uvx,npx").split(",")
            if part.strip()
        ]

        # MCP pooled session idle TTL (seconds): pooled sessions unused longer
        # than this are closed on the next acquire. Deliberately below the
        # adapters' default 300s sse_read_timeout so we recycle first.
        self.MCP_SESSION_IDLE_TTL = float(os.getenv("MCP_SESSION_IDLE_TTL", "240"))

        # Grace period (seconds) awaiting a pooled session worker's graceful
        # exit on close/shutdown before force-cancelling it (the fallback
        # cancel is still delivered inside the worker task, preserving anyio
        # cancel-scope task affinity).
        self.MCP_SESSION_STOP_TIMEOUT = float(os.getenv("MCP_SESSION_STOP_TIMEOUT", "10"))

        # Root directory of stdio MCP manifests (one JSON file per server;
        # Docker deployments mount ./mcp-servers here and sync via API).
        self.MCP_STDIO_ROOT = os.getenv("MCP_STDIO_ROOT", "./mcp-servers")

        # Logging Configuration
        self.LOG_DIR = Path(os.getenv("LOG_DIR", "logs"))
        self.LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
        self.LOG_FORMAT = os.getenv("LOG_FORMAT", "json")  # "json" or "console"

        # Profiling Configuration (DEBUG only)
        self.PROFILING_DIR = Path(os.getenv("PROFILING_DIR", "/tmp/fastapi_profiles"))
        self.PROFILING_THRESHOLD_SECONDS = float(os.getenv("PROFILING_THRESHOLD_SECONDS", "2.0"))

        # Postgres Configuration
        self.POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")
        self.POSTGRES_PORT = int(os.getenv("POSTGRES_PORT", "5432"))
        self.POSTGRES_DB = os.getenv("POSTGRES_DB", "food_order_db")
        self.POSTGRES_USER = os.getenv("POSTGRES_USER", "postgres")
        self.POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "postgres")
        self.POSTGRES_POOL_SIZE = int(os.getenv("POSTGRES_POOL_SIZE", "20"))
        self.POSTGRES_MAX_OVERFLOW = int(os.getenv("POSTGRES_MAX_OVERFLOW", "10"))
        self.CHECKPOINT_TABLES = ["checkpoint_blobs", "checkpoint_writes", "checkpoints"]

        # Optional-service warmups never gate ASGI startup.
        self.STARTUP_WARMUP_TIMEOUT = positive_env_number("STARTUP_WARMUP_TIMEOUT", 10)
        self.MCP_WARMUP_SERVER_TIMEOUT = positive_env_number("MCP_WARMUP_SERVER_TIMEOUT", 5)
        self.MCP_WARMUP_TIMEOUT = positive_env_number("MCP_WARMUP_TIMEOUT", 15)
        self.MCP_WARMUP_CONCURRENCY = int(positive_env_number("MCP_WARMUP_CONCURRENCY", 4, integer=True))
        self.VALKEY_CONNECT_TIMEOUT = positive_env_number("VALKEY_CONNECT_TIMEOUT", 2)
        self.VALKEY_SOCKET_TIMEOUT = positive_env_number("VALKEY_SOCKET_TIMEOUT", 2)
        self.POSTGRES_CONNECT_TIMEOUT = int(positive_env_number("POSTGRES_CONNECT_TIMEOUT", 5, integer=True))
        self.MEMORY_POOL_TIMEOUT = positive_env_number("MEMORY_POOL_TIMEOUT", 5)
        self.MEMORY_QUERY_TIMEOUT = positive_env_number("MEMORY_QUERY_TIMEOUT", 5)
        self.LANGFUSE_AUTH_TIMEOUT = int(positive_env_number("LANGFUSE_AUTH_TIMEOUT", 5, integer=True))

        # Valkey/Redis Cache Configuration (optional — if host is set, caching is enabled)
        self.VALKEY_HOST = os.getenv("VALKEY_HOST", "")
        self.VALKEY_PORT = int(os.getenv("VALKEY_PORT", "6379"))
        self.VALKEY_DB = int(os.getenv("VALKEY_DB", "0"))
        self.VALKEY_PASSWORD = os.getenv("VALKEY_PASSWORD", "")
        self.VALKEY_MAX_CONNECTIONS = int(os.getenv("VALKEY_MAX_CONNECTIONS", "20"))
        self.CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "60"))

        # Rate Limiting Configuration
        self.RATE_LIMIT_DEFAULT = parse_list_from_env("RATE_LIMIT_DEFAULT", ["200 per day", "50 per hour"])

        # Rate limit endpoints defaults
        default_endpoints = {
            "chat": ["30 per minute"],
            "chat_stream": ["20 per minute"],
            "messages": ["50 per minute"],
            "register": ["10 per hour"],
            "login": ["20 per minute"],
            "auth_refresh": ["10 per minute"],
            "auth_logout": ["20 per minute"],
            "root": ["10 per minute"],
            "health": ["20 per minute"],
            "live": ["60 per minute"],
            "workflows_execute": ["20 per minute"],
            "workflows_tasks": ["20 per minute"],
            "workflows_tasks_stream": ["20 per minute"],
            "workflows_tasks_updates": ["60 per minute"],
            "workflows_publish": ["20 per minute"],
            "workflows_versions": ["20 per minute"],
            "workflows_version_contract": ["20 per minute"],
            "workflows_list": ["20 per minute"],
            "workflows_detail": ["20 per minute"],
            "workflows_statistics": ["20 per minute"],
            "workflows_save": ["20 per minute"],
            "workflows_validate": ["20 per minute"],
            "workflows_snippet_export": ["20 per minute"],
            "workflows_snippet_prepare": ["20 per minute"],
            "workflows_node_debug_prepare": ["20 per minute"],
            "workflows_node_debug": ["20 per minute"],
            "workflows_sync": ["20 per minute"],
            "workflows_delete": ["20 per minute"],
            "subagent": ["60 per minute"],
            "skill": ["60 per minute"],
            "agent_app": ["60 per minute"],
            "sessions": ["60 per minute"],
            "mcp_server": ["60 per minute"],
            "mcp_tools_debug": ["30 per minute"],
            "provider": ["60 per minute"],
            "model_config": ["60 per minute"],
            "tools_catalog": ["60 per minute"],
            "subagent_test": ["5 per minute"],
            "skill_generate": ["5 per minute"],
            "rebuild": ["5 per minute"],
            "bundle": ["30 per minute"],
            "chat_stream_async": ["20 per minute"],
            "chat_updates": ["60 per minute"],
            "chat_task_status": ["60 per minute"],
        }

        # Update rate limit endpoints from environment variables
        self.RATE_LIMIT_ENDPOINTS = default_endpoints.copy()
        for endpoint in default_endpoints:
            env_key = f"RATE_LIMIT_{endpoint.upper()}"
            value = parse_list_from_env(env_key)
            if value:
                self.RATE_LIMIT_ENDPOINTS[endpoint] = value

        # Provider connectivity probe configuration
        self.PROVIDER_TEST_TIMEOUT_SECONDS = float(os.getenv("PROVIDER_TEST_TIMEOUT_SECONDS", "10"))
        self.PROVIDER_HEALTH_DEGRADED_MS = int(os.getenv("PROVIDER_HEALTH_DEGRADED_MS", "5000"))

        # Chat interaction layer (spec-g4-chat §4.4/§7.2/§8.1)
        self.CHAT_TRACE_ENABLED = os.getenv("CHAT_TRACE_ENABLED", "true").lower() == "true"
        self.CHAT_AUTO_APPROVE_MAX_ROUNDS = int(os.getenv("CHAT_AUTO_APPROVE_MAX_ROUNDS", "10"))
        self.SESSION_NAMING_ENABLED = os.getenv("SESSION_NAMING_ENABLED", "true").lower() == "true"

        # Evaluation Configuration
        self.EVALUATION_LLM = os.getenv("EVALUATION_LLM", "gpt-5")
        self.EVALUATION_BASE_URL = os.getenv("EVALUATION_BASE_URL", "https://api.openai.com/v1")
        self.EVALUATION_API_KEY = os.getenv("EVALUATION_API_KEY", self.OPENAI_API_KEY)
        self.EVALUATION_SLEEP_TIME = int(os.getenv("EVALUATION_SLEEP_TIME", "10"))

        # Apply environment-specific settings
        self.apply_environment_settings()

    def apply_environment_settings(self):
        """Apply environment-specific settings based on the current environment."""
        env_settings = {
            Environment.DEVELOPMENT: {
                "DEBUG": True,
                "LOG_LEVEL": "DEBUG",
                "LOG_FORMAT": "console",
                "RATE_LIMIT_DEFAULT": ["1000 per day", "200 per hour"],
            },
            Environment.STAGING: {
                "DEBUG": False,
                "LOG_LEVEL": "INFO",
                "RATE_LIMIT_DEFAULT": ["500 per day", "100 per hour"],
            },
            Environment.PRODUCTION: {
                "DEBUG": False,
                "LOG_LEVEL": "WARNING",
                "RATE_LIMIT_DEFAULT": ["200 per day", "50 per hour"],
            },
            Environment.TEST: {
                "DEBUG": True,
                "LOG_LEVEL": "DEBUG",
                "LOG_FORMAT": "console",
                "RATE_LIMIT_DEFAULT": ["1000 per day", "1000 per hour"],  # Relaxed for testing
            },
        }

        # Get settings for current environment
        current_env_settings = env_settings.get(self.ENVIRONMENT, {})

        # Apply settings if not explicitly set in environment variables
        for key, value in current_env_settings.items():
            env_var_name = key.upper()
            # Only override if environment variable wasn't explicitly set
            if env_var_name not in os.environ:
                setattr(self, key, value)


# Create settings instance
settings = Settings()

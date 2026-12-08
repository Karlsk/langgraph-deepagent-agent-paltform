"""This file contains the main application entry point."""

import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from threading import Event

from dotenv import load_dotenv
from fastapi import (
    FastAPI,
    HTTPException,
    Request,
    status,
)
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from sqlmodel import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from asgi_correlation_id import CorrelationIdMiddleware

from app.api.error_handlers import (
    http_exception_handler,
    rate_limit_exceeded_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.api.v1.api import api_router
from app.core.cache import ValkeyCacheService, cache_service
from app.core.config import settings
from app.core.langgraph.pool import get_shared_connection_pool
from app.core.limiter import limiter
from app.core.startup import WarmupTasks
from app.core.logging import logger
from app.core.metrics import setup_metrics
from app.core.middleware import (
    LoggingContextMiddleware,
    MetricsMiddleware,
    ProfilingMiddleware,
)
from app.core.observability import langfuse_callback_handler, langfuse_init, shutdown_langfuse_warmup, warmup_langfuse
from app.services.agents.bootstrap import ensure_all_agent_workspaces, ensure_default_agent_app
from app.services.agents.mcp_manager import (
    ToolCatalogEntry,
    build_tool_catalog,
    get_mcp_tools,
    shutdown_mcp_clients,
    warmup_mcp_tools,
)
from app.core.langgraph.tools import tools as builtin_tools
from app.services.agents.workflow_bridge import (
    WorkflowUnavailableError,
    begin_workflow_startup,
    initialize_host_workflows,
    reset_workflow_registry,
    set_workflow_registry,
)
from app.schemas.health import LivenessResponse
from app.services.database import database_service
from app.services.llm.provider_service import resolve_chat_model
from app.services.memory import memory_service
from app.services.workflow.db_run_recorder import DbRunRecorder
from app.workflow.ports import NodeDeps
from app.workflow.api import WorkflowExecuteDeprecationMiddleware
from app.workflow.registry import WorkflowRegistry

# Load environment variables
load_dotenv()
langfuse_init()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Handle application startup and shutdown events."""
    logger.info(
        "application_startup",
        project_name=settings.PROJECT_NAME,
        version=settings.VERSION,
        api_prefix=settings.API_V1_STR,
    )

    started = time.monotonic()
    # Required state repairs remain startup gates. Sessions and synchronous DB
    # work are owned by a worker, never by the serving event loop.
    await run_in_threadpool(_bootstrap_agent_workspaces)
    begin_workflow_startup()
    app.state.workflow_registry = None
    logger.info(
        "application_required_initialization_completed", duration_ms=round((time.monotonic() - started) * 1000)
    )

    memory_service.prepare()
    if isinstance(cache_service, ValkeyCacheService):
        cache_service.prepare()
    warmups = WarmupTasks()
    app.state.warmups = warmups
    workflow_stop = Event()
    workflow_worker = asyncio.create_task(_load_workflow_registry(workflow_stop), name="workflow-startup-worker")
    warmups.start(
        "workflow", lambda: _warmup_workflows(app, workflow_worker, workflow_stop), settings.STARTUP_WARMUP_TIMEOUT
    )
    warmups.start("cache", cache_service.initialize, settings.STARTUP_WARMUP_TIMEOUT)
    warmups.start("memory", memory_service.initialize, settings.STARTUP_WARMUP_TIMEOUT)
    warmups.start("langfuse", warmup_langfuse, settings.STARTUP_WARMUP_TIMEOUT)
    warmups.start("mcp", warmup_mcp_tools, settings.MCP_WARMUP_TIMEOUT)
    logger.info("application_ready", background_warmups=len(warmups.tasks))

    try:
        yield
    finally:
        workflow_stop.set()
        await warmups.close()
        app.state.workflow_registry = None
        reset_workflow_registry()
        await asyncio.gather(workflow_worker, return_exceptions=True)
        # Cleanup attempts are independent, even if another owner fails.
        cleanup = await asyncio.gather(
            shutdown_mcp_clients(),
            memory_service.close(),
            cache_service.close(),
            shutdown_langfuse_warmup(),
            return_exceptions=True,
        )
        for component, result in zip(("mcp", "memory", "cache", "langfuse"), cleanup, strict=True):
            if isinstance(result, BaseException):
                logger.exception(
                    "service_shutdown_failed",
                    component=component,
                    exc_info=(type(result), result, result.__traceback__),
                )
        pool = await get_shared_connection_pool(initialize=False)
        if pool is not None:
            await pool.close()
        logger.info("application_shutdown")


def _bootstrap_agent_workspaces() -> None:
    """Own the DB session and workspace bootstrap event loop in one worker."""

    async def bootstrap() -> None:
        try:
            with Session(database_service.engine) as db_session:
                await ensure_default_agent_app(db_session)
                await ensure_all_agent_workspaces(db_session)
        except Exception:
            logger.exception("agent_workspace_bootstrap_failed")

    asyncio.run(bootstrap())


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description=settings.DESCRIPTION,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    lifespan=lifespan,
)
app.add_middleware(WorkflowExecuteDeprecationMiddleware)

# Set up Prometheus metrics
setup_metrics(app)

# Add logging context middleware (must be added before other middleware to capture context)
app.add_middleware(LoggingContextMiddleware)

# Add custom metrics middleware
app.add_middleware(MetricsMiddleware)

# Add profiling middleware (DEBUG only — saves HTML to /tmp on slow requests)
if settings.DEBUG:
    app.add_middleware(ProfilingMiddleware)

# Add correlation ID middleware — must be outermost so request_id is set before all others
app.add_middleware(CorrelationIdMiddleware)

# Set up rate limiter exception handler (unified envelope output)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)  # pyright: ignore[reportArgumentType]


def _build_tool_resolver():
    """Build a sync tool_resolver callable for the workflow engine.

    Returns a callable ``(tool_names, mcp_server_names) -> list[BaseTool]`` that
    opens a short-lived DB session, loads builtin + MCP tools, and filters by
    the requested names/servers. Uses ``asyncio.run`` internally because MCP
    tool loading is async while the resolver is called from a sync context.
    """

    def _resolve(tool_names: list[str] | None, mcp_server_names: list[str] | None) -> list:
        with Session(database_service.engine) as session:
            catalog = asyncio.run(build_tool_catalog(session))
        tool_index: dict[str, ToolCatalogEntry] = {}
        server_tools: dict[str, list[ToolCatalogEntry]] = {}
        for entry in catalog:
            tool_index[entry["name"]] = entry
            server = entry.get("server")
            if server:
                server_tools.setdefault(server, []).append(entry)

        resolved: dict[str, ToolCatalogEntry] = {}
        if tool_names:
            for name in tool_names:
                if name in tool_index:
                    resolved[name] = tool_index[name]
        if mcp_server_names:
            for server_name in mcp_server_names:
                for entry in server_tools.get(server_name, []):
                    resolved[entry["name"]] = entry

        if not resolved:
            return []

        resolved_names = set(resolved.keys())
        with Session(database_service.engine) as session:
            mcp_tools = asyncio.run(get_mcp_tools(session))
        builtin_by_name = {t.name: t for t in builtin_tools}
        mcp_by_name = {t.name: t for t in mcp_tools}
        result = []
        for name in resolved_names:
            tool = builtin_by_name.get(name) or mcp_by_name.get(name)
            if tool is not None:
                result.append(tool)
        return result

    return _resolve


async def _load_workflow_registry(stop: Event) -> WorkflowRegistry:
    """Build the private registry in a lifespan-owned worker."""
    registry = WorkflowRegistry(
        max_nesting_depth=settings.WORKFLOW_SUBWORKFLOW_MAX_DEPTH,
        deps=NodeDeps(
            chat_model_factory=resolve_chat_model,
            tool_resolver=_build_tool_resolver(),
            callbacks=[langfuse_callback_handler] if settings.LANGFUSE_TRACING_ENABLED else None,
        ),
        recorder=DbRunRecorder(lambda: Session(database_service.engine)),
    )
    await run_in_threadpool(initialize_host_workflows, registry, stop.is_set)
    return registry


async def _warmup_workflows(app: FastAPI, worker: asyncio.Task[WorkflowRegistry], stop: Event) -> None:
    """Publish only a completed registry while keeping thread cleanup in the lifespan."""
    try:
        registry = await asyncio.shield(worker)
    except asyncio.CancelledError:
        stop.set()
        raise
    if not stop.is_set():
        app.state.workflow_registry = registry
        set_workflow_registry(registry)


@app.exception_handler(WorkflowUnavailableError)
async def workflow_unavailable_handler(request: Request, exc: WorkflowUnavailableError) -> JSONResponse:
    """Keep Workflow readiness failures in the normal HTTP error envelope."""
    return await http_exception_handler(request, HTTPException(status_code=503, detail=str(exc)))


# Add validation exception handler
app.add_exception_handler(RequestValidationError, validation_exception_handler)  # pyright: ignore[reportArgumentType]


# Envelope handlers for explicit HTTP errors and unexpected failures.
# Starlette resolves handlers by walking the raised exception's MRO class
# by class (most specific first), so the fastapi.HTTPException registration
# wins for business errors while the Starlette base-class registration is
# the fallback that catches router-level errors (unknown route 404, 405).
app.add_exception_handler(HTTPException, http_exception_handler)  # pyright: ignore[reportArgumentType]
app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # pyright: ignore[reportArgumentType]
app.add_exception_handler(Exception, unhandled_exception_handler)


# Set up CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API router
app.include_router(api_router, prefix=settings.API_V1_STR)


@app.get("/")
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["root"][0])
async def root(request: Request):
    """Root endpoint returning basic API information."""
    logger.info("root_endpoint_called")
    return {
        "name": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "status": "healthy",
        "environment": settings.ENVIRONMENT.value,
        "swagger_url": "/docs",
        "redoc_url": "/redoc",
    }


@app.get("/live", response_model=LivenessResponse)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["live"][0])
async def liveness(request: Request) -> LivenessResponse:
    """Report process liveness without probing any external dependency."""
    return LivenessResponse()


@app.get("/health")
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["health"][0])
async def health_check(request: Request) -> JSONResponse:
    """Health check endpoint with environment-specific information.

    Returns:
        JSONResponse: Health status payload, with HTTP 503 when the
        database is unreachable so load balancers can drop the instance.
    """
    logger.info("health_check_called")

    # Check database connectivity
    db_healthy = await database_service.health_check()

    response = {
        "status": "healthy" if db_healthy else "degraded",
        "version": settings.VERSION,
        "environment": settings.ENVIRONMENT.value,
        "components": {"api": "healthy", "database": "healthy" if db_healthy else "unhealthy"},
        "timestamp": datetime.now().isoformat(),
    }

    # If DB is unhealthy, set the appropriate status code
    status_code = status.HTTP_200_OK if db_healthy else status.HTTP_503_SERVICE_UNAVAILABLE

    return JSONResponse(content=response, status_code=status_code)

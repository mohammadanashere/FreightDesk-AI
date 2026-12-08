"""
FreightDesk AI — FastAPI application entry point.

Startup sequence:
1. Load and validate configuration
2. Configure structured logging
3. Load semantic entity registry
4. Register API routes
5. Register global error handlers
6. Start the server
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.errors import ConfigurationError, register_error_handlers
from app.core.logging_config import configure_logging, get_logger


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle."""
    log = get_logger("startup")

    # ── Startup ───────────────────────────────────────────────────────────────
    log.info("freightdesk_ai_starting", env=settings.app_env, version="0.1.0")

    # Validate configuration
    warnings = settings.validate_for_startup()
    for w in warnings:
        log.warning("config_warning", message=w)

    if settings.is_production() and warnings:
        raise ConfigurationError(
            "Production startup aborted due to configuration warnings. "
            "Fix all warnings before deploying."
        )

    # Load semantic entity registry
    from app.semantic.registry import registry  # noqa: PLC0415
    registry.load()

    # Load relationship registry
    from app.intelligence.relationships.loader import relationship_registry  # noqa: PLC0415
    relationship_registry.load()

    # Load financial metrics registry
    from app.intelligence.metrics_registry import metrics_registry  # noqa: PLC0415
    metrics_registry.load()

    # Build view baselines (from SQL files — no DB needed)
    from app.intelligence.views.view_inventory import (  # noqa: PLC0415
        build_baseline_from_sql_files, save_baselines, load_baselines, BASELINE_FILE
    )
    if not BASELINE_FILE.exists():
        baselines = build_baseline_from_sql_files()
        if baselines:
            save_baselines(baselines)
    else:
        log.info("view_baselines_already_exist", path=str(BASELINE_FILE))

    # Warm up LLM provider (don't fail startup if LLM is unavailable)
    try:
        from app.llm.factory import get_llm_provider  # noqa: PLC0415
        provider = get_llm_provider()
        log.info("llm_provider_ready", provider=provider.provider_name)
    except Exception as exc:
        log.warning("llm_provider_unavailable", error=str(exc))

    log.info(
        "freightdesk_ai_ready",
        host=settings.app_host,
        port=settings.app_port,
        db_enabled=settings.db_enabled,
    )

    yield  # Application is running

    # ── Shutdown ──────────────────────────────────────────────────────────────
    log.info("freightdesk_ai_shutting_down")
    if settings.db_enabled:
        from app.database.connection import close_all_connections  # noqa: PLC0415
        close_all_connections()
    log.info("freightdesk_ai_stopped")


def create_app() -> FastAPI:
    configure_logging()

    app = FastAPI(
        title="FreightDesk AI",
        description=(
            "Natural language ERP query service for freight forwarding professionals. "
            "Ask questions about bookings, jobs, containers, bills and customers."
        ),
        version="0.1.0",
        docs_url="/docs" if not settings.is_production() else None,
        redoc_url="/redoc" if not settings.is_production() else None,
        lifespan=lifespan,
    )

    # ── CORS ──────────────────────────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    # ── Routes ────────────────────────────────────────────────────────────────
    from app.api.routes.health import router as health_router  # noqa: PLC0415
    from app.api.routes.chat import router as chat_router  # noqa: PLC0415
    from app.api.routes.intelligence import router as intelligence_router  # noqa: PLC0415

    app.include_router(health_router)
    app.include_router(chat_router)
    app.include_router(intelligence_router)

    # ── Error handlers ────────────────────────────────────────────────────────
    register_error_handlers(app)

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=settings.app_env == "development",
        log_config=None,  # We use structlog, not uvicorn's default logging
    )

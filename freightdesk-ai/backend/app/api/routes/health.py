"""Health check endpoint."""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import settings
from app.database.allowlist import list_approved_views
from app.llm.factory import get_llm_provider
from app.query.session import session_store
from app.semantic.registry import registry

router = APIRouter()


class HealthResponse(BaseModel):
    status: str
    environment: str
    db_enabled: bool
    db_connected: bool
    llm_provider: str
    llm_available: bool
    entities_loaded: int
    approved_views: int
    active_sessions: int


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    # Test DB connection
    db_connected = False
    if settings.db_enabled:
        try:
            from app.database.gateway import execute_query  # noqa: PLC0415

            execute_query("SELECT 1 AS ping", referenced_views=[])
            db_connected = True
        except Exception:
            db_connected = False

    # LLM availability
    try:
        provider = get_llm_provider()
        llm_available = provider.is_available()
        llm_name = provider.provider_name
    except Exception:
        llm_available = False
        llm_name = "unavailable"

    return HealthResponse(
        status="ok",
        environment=settings.app_env,
        db_enabled=settings.db_enabled,
        db_connected=db_connected,
        llm_provider=llm_name,
        llm_available=llm_available,
        entities_loaded=len(registry.entity_names()),
        approved_views=len(list_approved_views()),
        active_sessions=session_store.session_count(),
    )

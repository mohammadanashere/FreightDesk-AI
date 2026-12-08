"""
Application-level exception types and global error handlers.

Principles:
- Never leak internal details (stack traces, SQL, table names) to the client.
- Always log the full detail server-side.
- Return a consistent JSON error envelope: { "error": true, "code": "...", "message": "..." }
"""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class FreightDeskError(Exception):
    """Base class for all application-level errors."""

    def __init__(
        self,
        message: str,
        code: str = "INTERNAL_ERROR",
        status_code: int = 500,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class ConfigurationError(FreightDeskError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="CONFIGURATION_ERROR", status_code=500)


class DatabaseUnavailableError(FreightDeskError):
    def __init__(self) -> None:
        super().__init__(
            "Database is not available or not yet configured.",
            code="DATABASE_UNAVAILABLE",
            status_code=503,
        )


class QueryForbiddenError(FreightDeskError):
    def __init__(self, reason: str = "Access denied.") -> None:
        super().__init__(reason, code="QUERY_FORBIDDEN", status_code=403)


class QueryValidationError(FreightDeskError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="QUERY_VALIDATION_ERROR", status_code=422)


class LLMUnavailableError(FreightDeskError):
    def __init__(self) -> None:
        super().__init__(
            "AI service is not available. Check LLM provider configuration.",
            code="LLM_UNAVAILABLE",
            status_code=503,
        )


class ClarificationRequired(FreightDeskError):
    """Raised when the query planner determines it cannot proceed without more info."""

    def __init__(self, question: str) -> None:
        super().__init__(question, code="CLARIFICATION_REQUIRED", status_code=200)
        self.clarification_question = question


def _error_body(code: str, message: str) -> dict:
    return {"error": True, "code": code, "message": message}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(FreightDeskError)
    async def handle_app_error(request: Request, exc: FreightDeskError) -> JSONResponse:
        from app.core.logging_config import get_logger

        log = get_logger("error_handler")
        log.warning(
            "application_error",
            code=exc.code,
            message=exc.message,
            path=str(request.url),
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(exc.code, exc.message),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        from app.core.logging_config import get_logger

        log = get_logger("error_handler")
        log.exception("unexpected_error", path=str(request.url))
        return JSONResponse(
            status_code=500,
            content=_error_body(
                "INTERNAL_ERROR",
                "An unexpected error occurred. Please try again.",
            ),
        )

"""
Application configuration.

All settings are loaded from environment variables (or a .env file).
Validation happens at startup — a misconfigured environment fails fast
with a clear error rather than failing silently at runtime.
"""
from __future__ import annotations

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ───────────────────────────────────────────────────────────
    app_env: Literal["development", "staging", "production"] = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    app_log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # Stored as a plain string in .env, parsed by the validator
    cors_origins_str: str = Field(
        default="http://localhost:5173,http://localhost:3000",
        alias="cors_origins",
    )

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.cors_origins_str.split(",") if o.strip()]

    # ── Database ──────────────────────────────────────────────────────────────
    db_enabled: bool = False  # False = DB calls skipped; use for frontend dev
    db_server: str = ""
    db_database: str = ""
    db_username: str = ""
    db_password: str = ""
    db_connection_string: str = ""  # Overrides individual fields when set
    db_driver: str = "ODBC Driver 17 for SQL Server"
    db_pool_size: int = Field(5, ge=1, le=50)
    db_max_overflow: int = Field(10, ge=0, le=100)
    db_connect_timeout: int = Field(30, ge=5, le=120)
    db_query_timeout_seconds: int = Field(30, ge=5, le=300)
    db_max_result_rows: int = Field(500, ge=1, le=5000)

    @property
    def effective_connection_string(self) -> str:
        """Return either the override string or one built from individual fields."""
        if self.db_connection_string:
            return self.db_connection_string
        return (
            f"DRIVER={{{self.db_driver}}};"
            f"SERVER={self.db_server};"
            f"DATABASE={self.db_database};"
            f"UID={self.db_username};"
            f"PWD={self.db_password};"
            f"Connect Timeout={self.db_connect_timeout};"
            # Enforce read-only at the connection level where the driver supports it
            "ApplicationIntent=ReadOnly;"
        )

    # ── LLM Provider ─────────────────────────────────────────────────────────
    llm_provider: Literal["gemini", "openai", "local"] = "gemini"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"

    local_llm_base_url: str = "http://localhost:11434"
    local_llm_model: str = "llama3.1"

    # ── Security ─────────────────────────────────────────────────────────────
    session_secret: str = "CHANGE_ME_BEFORE_PRODUCTION"
    session_ttl_minutes: int = Field(480, ge=5)

    def is_production(self) -> bool:
        return self.app_env == "production"

    def validate_for_startup(self) -> list[str]:
        """
        Return a list of configuration warnings.
        Warnings don't prevent startup in development; they do in production.
        """
        warnings: list[str] = []

        if self.session_secret == "CHANGE_ME_BEFORE_PRODUCTION":
            warnings.append("SESSION_SECRET is using the default placeholder value.")

        if self.db_enabled and not self.db_server and not self.db_connection_string:
            warnings.append(
                "DB_ENABLED=true but no database connection is configured. "
                "Set DB_SERVER / DB_DATABASE / DB_USERNAME / DB_PASSWORD "
                "or DB_CONNECTION_STRING."
            )

        if self.llm_provider == "gemini" and not self.gemini_api_key:
            warnings.append(
                "LLM_PROVIDER=gemini but GEMINI_API_KEY is not set. "
                "AI features will be unavailable."
            )

        if self.llm_provider == "openai" and not self.openai_api_key:
            warnings.append(
                "LLM_PROVIDER=openai but OPENAI_API_KEY is not set."
            )

        return warnings


# Module-level singleton — import this everywhere
settings = Settings()

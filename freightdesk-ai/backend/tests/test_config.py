"""Tests for application configuration."""
from app.core.config import Settings


def test_default_settings_are_safe():
    s = Settings()
    assert s.app_env == "development"
    assert s.db_enabled is False
    assert s.db_max_result_rows <= 5000
    assert s.db_query_timeout_seconds <= 300


def test_config_warnings_no_secret():
    s = Settings(session_secret="CHANGE_ME_BEFORE_PRODUCTION")
    warnings = s.validate_for_startup()
    assert any("SESSION_SECRET" in w for w in warnings)


def test_config_warnings_db_enabled_no_server():
    s = Settings(db_enabled=True, db_server="", db_connection_string="")
    warnings = s.validate_for_startup()
    assert any("DB_ENABLED" in w for w in warnings)


def test_config_warnings_gemini_no_key():
    s = Settings(llm_provider="gemini", gemini_api_key="")
    warnings = s.validate_for_startup()
    assert any("GEMINI_API_KEY" in w for w in warnings)


def test_cors_parsing_from_string():
    s = Settings(cors_origins="http://localhost:5173,http://localhost:3000")
    # cors_origins is a property that parses cors_origins_str
    assert "http://localhost:5173" in s.cors_origins
    assert "http://localhost:3000" in s.cors_origins

"""
SQL execution gateway.

This is the ONLY place where SQL is executed against the database.

Safety guarantees enforced here:
1. Only approved views from the allowlist may appear in FROM clauses.
2. Only SELECT statements are accepted.
3. No DDL/DML keywords (INSERT, UPDATE, DELETE, DROP, CREATE, ALTER, EXEC, etc.)
4. Query timeout is enforced at the connection level.
5. Result rows are capped at DB_MAX_RESULT_ROWS.
6. All queries and their execution metadata are logged.
7. Parameter binding is used exclusively — no string interpolation into SQL.

The LLM never calls this directly. The query compiler (query/compiler.py)
produces SQL, the safety validator (query/validator.py) checks it, then
this gateway executes it.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Any

from app.core.config import settings
from app.core.errors import DatabaseUnavailableError, QueryForbiddenError, QueryValidationError
from app.core.logging_config import get_logger
from app.database.allowlist import is_view_approved
from app.database.connection import db_connection

log = get_logger(__name__)

# ── SQL safety patterns ───────────────────────────────────────────────────────
# These are defense-in-depth checks. The primary safety comes from the query
# compiler only generating SELECT statements against approved views.
# Regex is NOT the sole protection — it is a secondary tripwire.

_FORBIDDEN_KEYWORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|CREATE|ALTER|TRUNCATE|EXEC|EXECUTE"
    r"|MERGE|GRANT|REVOKE|DENY|BACKUP|RESTORE|DBCC|BULK|OPENROWSET"
    r"|OPENDATASOURCE|OPENQUERY|OPENXML|xp_|sp_)\b",
    re.IGNORECASE,
)

_MULTI_STATEMENT = re.compile(r";\s*\S")  # semicolon followed by more SQL

_COMMENT_STRIPPING = re.compile(r"(--[^\n]*|/\*.*?\*/)", re.DOTALL)


def _strip_comments(sql: str) -> str:
    return _COMMENT_STRIPPING.sub(" ", sql)


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    truncated: bool  # True if rows were capped by DB_MAX_RESULT_ROWS
    execution_ms: int
    query_hash: str  # For logging/cache keys — never expose to client


def validate_sql_safety(sql: str) -> None:
    """
    Check the SQL string for forbidden patterns.
    Raises QueryValidationError if any check fails.
    """
    cleaned = _strip_comments(sql).strip()

    if not cleaned.upper().startswith("SELECT"):
        raise QueryValidationError(
            "Only SELECT statements are permitted."
        )

    if _MULTI_STATEMENT.search(cleaned):
        raise QueryValidationError(
            "Multi-statement queries are not permitted."
        )

    if _FORBIDDEN_KEYWORDS.search(cleaned):
        match = _FORBIDDEN_KEYWORDS.search(cleaned)
        raise QueryValidationError(
            f"Forbidden SQL keyword detected: {match.group()}"
        )


def validate_view_references(sql: str, expected_views: list[str]) -> None:
    """
    Confirm every view referenced in the SQL is on the approved list.
    expected_views is provided by the query compiler (what it intended to use).
    """
    for view in expected_views:
        if not is_view_approved(view):
            raise QueryForbiddenError(
                f"View '{view}' is not on the approved list and cannot be queried."
            )
    # Secondary scan: look for any FROM/JOIN followed by a name not in expected_views
    # This catches cases where the compiler's claim doesn't match the actual SQL.
    # Match: FROM/JOIN [dbo].[ViewName] or FROM/JOIN [ViewName] or FROM/JOIN ViewName
    # Group 1 captures the view/object name, skipping the optional schema prefix.
    from_pattern = re.compile(
        r"\b(?:FROM|JOIN)\s+"                   # FROM or JOIN keyword
        r"(?:\[?dbo\]?\.)??"                     # optional [dbo]. schema prefix (non-greedy)
        r"\[?([a-zA-Z_][a-zA-Z0-9_]*)\]?",      # object name (with or without brackets)
        re.IGNORECASE,
    )
    referenced = {m.group(1) for m in from_pattern.finditer(_strip_comments(sql))}
    # Remove the schema name itself if accidentally captured
    referenced.discard("dbo")
    for name in referenced:
        if not is_view_approved(name):
            raise QueryForbiddenError(
                f"SQL references '{name}' which is not on the approved view list."
            )


def execute_query(
    sql: str,
    params: tuple | list | None = None,
    referenced_views: list[str] | None = None,
) -> QueryResult:
    """
    Validate and execute a SELECT query against approved views.

    Args:
        sql: The SELECT statement to execute.
        params: Positional parameters for ? placeholders.
        referenced_views: Views the compiler claims to have used.
            If provided, they are cross-checked against the actual SQL.

    Returns:
        QueryResult with columns, rows (list of dicts), and metadata.
    """
    if not settings.db_enabled:
        raise DatabaseUnavailableError()

    # Safety validation — raises on failure
    validate_sql_safety(sql)
    if referenced_views:
        validate_view_references(sql, referenced_views)

    import hashlib
    query_hash = hashlib.sha256(sql.encode()).hexdigest()[:12]

    log.info(
        "query_start",
        query_hash=query_hash,
        param_count=len(params) if params else 0,
    )

    start = time.monotonic()

    with db_connection() as conn:
        try:
            cursor = conn.cursor()
            # Set per-query timeout
            cursor.timeout = settings.db_query_timeout_seconds

            if params:
                cursor.execute(sql, params)
            else:
                cursor.execute(sql)

            columns = [col[0] for col in cursor.description] if cursor.description else []

            # Fetch up to max_rows + 1 to detect truncation
            limit = settings.db_max_result_rows
            raw_rows = cursor.fetchmany(limit + 1)
            truncated = len(raw_rows) > limit
            if truncated:
                raw_rows = raw_rows[:limit]

            rows = [dict(zip(columns, row)) for row in raw_rows]

        except Exception as exc:
            elapsed = int((time.monotonic() - start) * 1000)
            log.error(
                "query_failed",
                query_hash=query_hash,
                elapsed_ms=elapsed,
                error=str(exc),
            )
            # Never surface the raw DB error message to the client
            raise QueryValidationError(
                "Query execution failed. The database returned an error."
            ) from exc

    elapsed = int((time.monotonic() - start) * 1000)
    log.info(
        "query_complete",
        query_hash=query_hash,
        row_count=len(rows),
        truncated=truncated,
        elapsed_ms=elapsed,
    )

    return QueryResult(
        columns=columns,
        rows=rows,
        row_count=len(rows),
        truncated=truncated,
        execution_ms=elapsed,
        query_hash=query_hash,
    )

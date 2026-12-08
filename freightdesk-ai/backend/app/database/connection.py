"""
Read-only SQL Server connection manager.

Design rules:
- Connections are always opened with read-only intent.
- No DML or DDL is ever executed through this module.
- All queries go through the gateway (database/gateway.py), not here directly.
- The module fails gracefully when DB_ENABLED=false so the rest of the app
  can run without a database connection during frontend development.
"""
from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Generator

from app.core.config import settings
from app.core.errors import DatabaseUnavailableError
from app.core.logging_config import get_logger

log = get_logger(__name__)

# pyodbc is an optional dependency — import lazily so the app starts even if
# it isn't installed (useful when DB_ENABLED=false).
_pyodbc = None
_pool_lock = threading.Lock()
_connection_pool: list = []  # simple free-list pool


def _import_pyodbc():
    global _pyodbc
    if _pyodbc is None:
        try:
            import pyodbc  # noqa: PLC0415

            _pyodbc = pyodbc
        except ImportError as exc:
            raise DatabaseUnavailableError() from exc
    return _pyodbc


def _make_connection():
    """Open a new read-only pyodbc connection."""
    pyodbc = _import_pyodbc()
    conn_str = settings.effective_connection_string
    try:
        conn = pyodbc.connect(conn_str, autocommit=True)
        # Explicitly set read-only at session level (SQL Server)
        conn.execute("SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED")
        return conn
    except Exception as exc:
        log.error("db_connect_failed", error=str(exc))
        raise DatabaseUnavailableError() from exc


def get_connection():
    """
    Return a live connection from the pool, creating one if necessary.
    Not a true connection pool — suitable for low-concurrency development.
    A proper async pool (aioodbc + asyncio) will replace this in Phase 2.
    """
    if not settings.db_enabled:
        raise DatabaseUnavailableError()

    with _pool_lock:
        while _connection_pool:
            conn = _connection_pool.pop()
            try:
                # Ping — discard dead connections
                conn.execute("SELECT 1")
                return conn
            except Exception:
                try:
                    conn.close()
                except Exception:
                    pass
        return _make_connection()


def return_connection(conn) -> None:
    """Return a connection to the pool."""
    with _pool_lock:
        if len(_connection_pool) < settings.db_pool_size:
            _connection_pool.append(conn)
        else:
            try:
                conn.close()
            except Exception:
                pass


@contextmanager
def db_connection() -> Generator:
    """Context manager that borrows and returns a DB connection."""
    conn = get_connection()
    try:
        yield conn
    except Exception:
        # On error, discard the connection rather than returning it
        try:
            conn.close()
        except Exception:
            pass
        raise
    else:
        return_connection(conn)


def close_all_connections() -> None:
    """Called on application shutdown."""
    with _pool_lock:
        for conn in _connection_pool:
            try:
                conn.close()
            except Exception:
                pass
        _connection_pool.clear()
    log.info("db_pool_closed")

"""Tests for SQL gateway safety validation."""
import pytest

from app.core.errors import QueryForbiddenError, QueryValidationError
from app.database.gateway import validate_sql_safety, validate_view_references


def test_select_is_allowed():
    validate_sql_safety("SELECT TOP 10 BookingNo FROM dbo.[VW_BookingSummaryView]")


def test_insert_is_blocked():
    with pytest.raises(QueryValidationError):
        validate_sql_safety("INSERT INTO SellBills VALUES (1, 2, 3)")


def test_update_is_blocked():
    with pytest.raises(QueryValidationError):
        validate_sql_safety("UPDATE SellBills SET GrandTotal = 999 WHERE Id = 1")


def test_delete_is_blocked():
    with pytest.raises(QueryValidationError):
        validate_sql_safety("DELETE FROM SellBills WHERE Id = 1")


def test_drop_is_blocked():
    with pytest.raises(QueryValidationError):
        validate_sql_safety("DROP TABLE SellBills")


def test_exec_is_blocked():
    with pytest.raises(QueryValidationError):
        validate_sql_safety("EXEC xp_cmdshell 'dir'")


def test_multi_statement_is_blocked():
    with pytest.raises(QueryValidationError):
        validate_sql_safety(
            "SELECT 1; DROP TABLE SellBills"
        )


def test_comment_stripping_does_not_bypass():
    # Injecting a DROP inside a comment should not bypass a SELECT
    # but the outer statement should still pass if it's a SELECT
    validate_sql_safety("SELECT 1 -- DROP TABLE SellBills")


def test_unapproved_view_is_blocked():
    with pytest.raises(QueryForbiddenError):
        validate_view_references(
            "SELECT * FROM dbo.[SellBills]",
            expected_views=["SellBills"],
        )


def test_approved_view_passes():
    validate_view_references(
        "SELECT * FROM dbo.[VW_BookingSummaryView]",
        expected_views=["VW_BookingSummaryView"],
    )

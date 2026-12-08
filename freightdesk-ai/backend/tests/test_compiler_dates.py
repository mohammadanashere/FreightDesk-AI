"""Tests for the query compiler — date resolution and new features."""
import pytest
from datetime import date, timedelta
from app.query.compiler import _resolve_date, QueryCompiler, compiler


@pytest.fixture(autouse=True)
def load_registries():
    """Load all registries the compiler depends on."""
    from app.semantic.registry import registry
    from app.intelligence.metrics_registry import metrics_registry
    registry.load()
    metrics_registry.load()


def test_iso_date_passthrough():
    assert _resolve_date("2024-06-15") == "2024-06-15"


def test_this_month_resolves_to_first_of_month():
    result = _resolve_date("this month")
    today = date.today()
    expected = today.replace(day=1).isoformat()
    assert result == expected


def test_last_month_resolves_to_prev_month_first():
    result = _resolve_date("last month")
    today = date.today()
    first_this = today.replace(day=1)
    last_month_last = first_this - timedelta(days=1)
    expected_first = last_month_last.replace(day=1).isoformat()
    assert result == expected_first


def test_this_year_resolves_to_jan_first():
    result = _resolve_date("this year")
    assert result == f"{date.today().year}-01-01"


def test_last_30_days_resolves_correctly():
    result = _resolve_date("last 30 days")
    expected = (date.today() - timedelta(days=30)).isoformat()
    assert result == expected


def test_today_resolves():
    result = _resolve_date("today")
    assert result == date.today().isoformat()


def test_unknown_string_passthrough():
    result = _resolve_date("some random string")
    assert result == "some random string"


def test_empty_string_passthrough():
    assert _resolve_date("") == ""


def test_default_order_added_for_dsr(monkeypatch):
    """When sort_by is empty and view is vw_DSRReport, default ORDER BY is added."""
    from app.database.allowlist import APPROVED_VIEWS
    # Build a minimal plan that routes to vw_DSRReport
    plan = {
        "entity": "SalesBill",
        "intent": "sales_list",
        "filters": {},
        "requested_fields": ["BillNo", "BillDate", "GrandTotal"],
        "aggregations": [],
        "group_by": [],
        "sort_by": [],
        "limit": 10,
        "user_country": "India",
    }
    result = compiler.compile(plan)
    assert "ORDER BY BillDate DESC" in result.sql


def test_no_default_order_when_sort_by_explicit():
    plan = {
        "entity": "Booking",
        "intent": "booking_status",
        "filters": {"booking_no": "BK001"},
        "requested_fields": [],
        "aggregations": [],
        "group_by": [],
        "sort_by": [{"field": "BookingDate", "desc": False}],
        "limit": 10,
        "user_country": "India",
    }
    result = compiler.compile(plan)
    assert "ORDER BY BookingDate ASC" in result.sql
    # Should not have the default order too
    assert result.sql.count("ORDER BY") == 1


def test_user_country_always_in_params_for_scoped_view():
    # VW_BookingSummaryView (the primary view) is office_scoped
    # booking_status routes to VW_BookingSummary (not scoped) — use booking_detail instead
    plan = {
        "entity": "Booking",
        "intent": "shipment_list",   # doesn't match a summary shortcut → uses primary view
        "filters": {},
        "requested_fields": [],
        "aggregations": [],
        "group_by": [],
        "sort_by": [],
        "limit": 10,
        "user_country": "India",
    }
    result = compiler.compile(plan)
    # Primary view VW_BookingSummaryView is office_scoped=True
    assert "India" in result.params
    assert "UserCountry = ?" in result.sql


def test_date_filter_resolved_in_sql():
    plan = {
        "entity": "SalesBill",
        "intent": "sales_list",
        "filters": {"date_from": "this month"},
        "requested_fields": [],
        "aggregations": [],
        "group_by": [],
        "sort_by": [],
        "limit": 10,
        "user_country": "India",
    }
    result = compiler.compile(plan)
    expected_date = date.today().replace(day=1).isoformat()
    assert expected_date in result.params

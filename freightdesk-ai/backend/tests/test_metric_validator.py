"""Tests for the metric validator."""
import pytest
from app.intelligence.metrics_registry import MetricsRegistry
from app.query.metric_validator import validate_plan_metrics, plan_uses_candidate_metric


@pytest.fixture(autouse=True)
def load_metrics():
    from app.intelligence.metrics_registry import metrics_registry
    metrics_registry.load()


def test_overdue_intent_is_blocked():
    plan = {"intent": "overdue_list", "entity": "Outstanding", "aggregations": []}
    ok, msg = validate_plan_metrics(plan)
    assert ok is False
    assert len(msg) > 20


def test_booking_status_is_allowed():
    plan = {"intent": "booking_status", "entity": "Booking", "aggregations": []}
    ok, msg = validate_plan_metrics(plan)
    assert ok is True
    assert msg == ""


def test_sales_total_candidate_is_allowed():
    plan = {"intent": "sales_total", "entity": "SalesBill", "aggregations": []}
    ok, msg = validate_plan_metrics(plan)
    assert ok is True


def test_blocked_aggregation_field():
    plan = {
        "intent": "general_question",
        "entity": None,
        "aggregations": [{"function": "SUM", "field": "overdue_amount"}],
    }
    ok, msg = validate_plan_metrics(plan)
    assert ok is False
    assert "overdue" in msg.lower() or "cannot" in msg.lower()


def test_blocked_message_is_informative():
    plan = {"intent": "overdue_list", "aggregations": []}
    _, msg = validate_plan_metrics(plan)
    assert "pending" in msg.lower() or "not" in msg.lower() or "cannot" in msg.lower()


def test_candidate_metric_flagged():
    plan = {"intent": "sales_total", "entity": "SalesBill"}
    assert plan_uses_candidate_metric(plan) is True


def test_non_financial_intent_not_flagged():
    plan = {"intent": "booking_status", "entity": "Booking"}
    assert plan_uses_candidate_metric(plan) is False

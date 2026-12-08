"""
Metric validator.

Called between the planner and compiler to block queries that require
financial metrics with UNCONFIRMED or BLOCKED status.

Rules:
- BLOCKED / UNCONFIRMED intent or aggregation field → refuse, return message
- CANDIDATE → allow, but the formatter must add a caveat
- APPROVED → allow silently

This is a pure function — no DB, no LLM, no side effects.
"""
from __future__ import annotations

from app.intelligence.metrics_registry import metrics_registry

# Map plan intents to metric names they imply
_INTENT_TO_METRIC: dict[str, str] = {
    "overdue_list": "overdue_amount",
    "overdue_amount": "overdue_amount",
    "ytd_revenue": "total_revenue_ytd",
    "year_to_date": "total_revenue_ytd",
}

# Aggregation field names that map to blocked metrics
_FIELD_TO_METRIC: dict[str, str] = {
    "overdue": "overdue_amount",
    "overdue_amount": "overdue_amount",
    "ytd": "total_revenue_ytd",
    "ytd_revenue": "total_revenue_ytd",
}


def validate_plan_metrics(plan: dict) -> tuple[bool, str]:
    """
    Validate that the plan does not require a blocked financial metric.

    Returns:
        (True, "")          — plan is allowed
        (False, message)    — plan is blocked; message explains why
    """
    intent = (plan.get("intent") or "").lower()
    aggregations = plan.get("aggregations") or []

    # Check intent
    if intent in _INTENT_TO_METRIC:
        metric_name = _INTENT_TO_METRIC[intent]
        metric = metrics_registry.get(metric_name)
        if metric and metric.is_blocked:
            return False, metric.blocked_message()

    # Check aggregation fields
    for agg in aggregations:
        field = (agg.get("field") or "").lower()
        if field in _FIELD_TO_METRIC:
            metric_name = _FIELD_TO_METRIC[field]
            metric = metrics_registry.get(metric_name)
            if metric and metric.is_blocked:
                return False, metric.blocked_message()

    return True, ""


def plan_uses_candidate_metric(plan: dict) -> bool:
    """Return True if the plan uses any CANDIDATE metric (needs caveat)."""
    entity_name = plan.get("entity", "")
    if not entity_name:
        return False
    from app.semantic.registry import registry  # noqa: PLC0415
    entity = registry.get(entity_name)
    if entity and entity.financial_formula_status == "CANDIDATE":
        return True
    # Also check aggregation intents
    intent = (plan.get("intent") or "").lower()
    financial_intents = {
        "sales_total", "sales_list", "outstanding_list",
        "profit_loss", "receipt_list", "purchase_total",
    }
    return intent in financial_intents

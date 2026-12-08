"""Tests for the financial metrics registry."""
import pytest
from app.intelligence.metrics_registry import MetricsRegistry


@pytest.fixture
def registry():
    r = MetricsRegistry()
    r.load()
    return r


def test_registry_loads(registry):
    assert len(registry.all_metrics()) > 0


def test_overdue_is_blocked(registry):
    """Overdue metric must be UNCONFIRMED — business definition not approved."""
    m = registry.get("overdue_amount")
    assert m is not None
    assert m.is_blocked, "Overdue metric must be blocked until defined"
    assert not m.is_computable


def test_candidate_metrics_require_caveat(registry):
    for m in registry.all_metrics():
        if m.status == "CANDIDATE":
            assert m.requires_caveat
            assert len(m.caveats) > 0, f"{m.name} is CANDIDATE but has no caveats"


def test_blocked_metric_message(registry):
    m = registry.get("overdue_amount")
    msg = m.blocked_message()
    assert len(msg) > 20
    assert "cannot" in msg.lower() or "not" in msg.lower()


def test_gross_sale_excludes_drafts(registry):
    m = registry.get("gross_sale_amount")
    assert m is not None
    assert m.includes_draft is False
    assert m.includes_nullified is False


def test_computable_metrics_have_source_view(registry):
    for m in registry.computable_metrics():
        assert m.source_view, f"Computable metric {m.name} has no source_view"

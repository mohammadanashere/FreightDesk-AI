"""Tests for the semantic entity registry."""
import pytest
from pathlib import Path

from app.semantic.registry import SemanticRegistry


@pytest.fixture
def loaded_registry():
    reg = SemanticRegistry()
    reg.load()
    return reg


def test_registry_loads_entities(loaded_registry):
    names = loaded_registry.entity_names()
    assert "Booking" in names
    assert "ShipmentJob" in names
    assert "SalesBill" in names


def test_entity_has_primary_view(loaded_registry):
    booking = loaded_registry.get("Booking")
    assert booking is not None
    assert booking.primary_view == "VW_BookingSummaryView"


def test_entity_access_control(loaded_registry):
    booking = loaded_registry.get("Booking")
    assert booking.access_control.get("office_scoped") is True


def test_entity_llm_context_is_readable(loaded_registry):
    booking = loaded_registry.get("Booking")
    context = booking.to_llm_context()
    assert "Booking" in context
    assert "VW_BookingSummaryView" in context
    assert "UserCountry" in context


def test_find_by_booking_question(loaded_registry):
    results = loaded_registry.find_by_question("What is the status of booking BK001234?")
    assert len(results) > 0
    names = [e.name for e in results]
    assert "Booking" in names


def test_sales_entity_financial_formula_is_candidate(loaded_registry):
    sales = loaded_registry.get("SalesBill")
    assert sales is not None
    assert sales.financial_formula_status == "CANDIDATE"

"""Tests for the database allowlist."""
from app.database.allowlist import (
    get_approved_view,
    is_view_approved,
    list_approved_views,
)


def test_approved_views_are_present():
    views = list_approved_views()
    assert "VW_BookingSummaryView" in views
    assert "vw_DSRReport" in views
    assert "vw_AllSaleBills" in views
    assert "vw_ShipmentJobs_ImportExport" in views


def test_unknown_view_not_approved():
    assert is_view_approved("raw_tables_SellBills") is False
    assert is_view_approved("SellBills") is False
    assert is_view_approved("M_Parties") is False


def test_view_definition_has_required_fields():
    vd = get_approved_view("VW_BookingSummaryView")
    assert vd is not None
    assert vd.name == "VW_BookingSummaryView"
    assert vd.office_scoped is True
    assert "UserCountry" in vd.required_filters


def test_allsalebills_has_hazard_note():
    vd = get_approved_view("vw_AllSaleBills")
    assert vd is not None
    assert "HAZARD" in vd.notes or "CRITICAL" in vd.notes


def test_dsreport_has_candidate_formula():
    vd = get_approved_view("vw_DSRReport")
    assert vd is not None
    assert vd.financial_formula == "CANDIDATE"

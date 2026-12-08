"""Tests for view inventory and baseline system."""
import pytest
from pathlib import Path

from app.intelligence.views.view_inventory import (
    build_baseline_from_sql_files,
    get_view_hazards,
    _hash_sql,
    SQL_FILES_DIR,
)


def test_sql_files_dir_exists():
    assert SQL_FILES_DIR.exists(), f"SQL files dir not found: {SQL_FILES_DIR}"


def test_baselines_built_from_sql_files():
    baselines = build_baseline_from_sql_files()
    assert len(baselines) > 0, "No baselines built from SQL files"


def test_all_key_views_have_baselines():
    baselines = build_baseline_from_sql_files()
    key_views = [
        "VW_BookingSummaryView",
        "vw_DSRReport",
        "vw_FLOutstanding",
        "vw_SalesBillOutstandingIndividual",
        "vw_ProfitAndLossReport",
        "vw_ShipmentJobs_ImportExport",
    ]
    for v in key_views:
        assert v in baselines, f"Missing baseline for {v}"


def test_hash_is_deterministic():
    sql = "SELECT * FROM dbo.[VW_BookingSummaryView] WHERE UserCountry = ?"
    h1 = _hash_sql(sql)
    h2 = _hash_sql(sql)
    assert h1 == h2


def test_hash_ignores_whitespace():
    sql1 = "SELECT   *   FROM   dbo.[VW_BookingSummaryView]"
    sql2 = "SELECT * FROM dbo.[VW_BookingSummaryView]"
    assert _hash_sql(sql1) == _hash_sql(sql2)


def test_known_hazards_for_allsalebills():
    hazards = get_view_hazards("vw_AllSaleBills")
    assert len(hazards) > 0
    assert any("IsDeleted" in h or "HAZARD" in h or "CRITICAL" in h.upper() for h in hazards)


def test_known_hazards_for_dsreport():
    hazards = get_view_hazards("vw_DSRReport")
    assert len(hazards) >= 2
    assert any("UserCountry" in h for h in hazards)


def test_baselines_have_hashes():
    baselines = build_baseline_from_sql_files()
    for name, b in baselines.items():
        assert len(b.sql_hash) == 64, f"{name} hash is not SHA-256"
        assert b.line_count > 0

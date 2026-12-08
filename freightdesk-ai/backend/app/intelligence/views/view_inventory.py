"""
View inventory and change-detection system.

Tracks the SQL definition hash of every approved view.
When the DB is connected, this module can compare the stored hash against
the live view definition and alert when a view has changed.

Why this matters:
  The ERP views change regularly (last-modified dates in viewinfo.xlsx span
  months). If vw_SalesBillOutstandingIndividual changes its outstanding formula
  and we don't detect it, our query planner will produce wrong answers with
  no warning.

Without DB:
  We pre-seed the inventory from the .sql files in the infomation/ folder.
  This gives us a baseline to compare against when DB access arrives.

With DB:
  SELECT name, modify_date, OBJECT_DEFINITION(object_id) FROM sys.views
  WHERE name IN (...approved views...)
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

from app.core.logging_config import get_logger

log = get_logger(__name__)

# Path to the SQL files from the Phase 0 audit
# They live in the workspace root's infomation/ folder, not inside the app
SQL_FILES_DIR = Path(__file__).parents[4] / "infomation"
# Fallback: if running from a different working directory structure
if not SQL_FILES_DIR.exists():
    SQL_FILES_DIR = Path(__file__).parents[3] / "infomation"
if not SQL_FILES_DIR.exists():
    # Try relative to workspace root
    SQL_FILES_DIR = Path("c:/Users/moham/OneDrive/Desktop/freight forwarder/infomation")

# Where we persist the baseline hashes
BASELINE_FILE = Path(__file__).parent / "view_baselines.json"


@dataclass
class ViewBaseline:
    view_name: str
    sql_hash: str           # SHA-256 of the view SQL definition
    source: str             # "sql_file" | "db_live"
    recorded_at: str        # ISO timestamp
    line_count: int
    known_hazards: list[str]


KNOWN_HAZARDS: dict[str, list[str]] = {
    "vw_AllSaleBills": [
        "Does not filter IsDeleted or IsNullified — always filter on outer query.",
    ],
    "vw_DSRReport": [
        "UserCountry is a column, not a filter — always add WHERE UserCountry = ?",
        "IsNullified is exposed but not filtered — always add WHERE IsNullified = 0",
        "PaymentStatus and PaidAmount columns are always NULL in this view.",
    ],
    "vw_ProfitAndLossReport": [
        "Only converts USD currency — LKR and EUR treated at face value.",
        "AirDebitNotes has no IsFinalized flag: all live air debit notes deducted.",
        "No UserCountry filter inside view — returns all offices.",
    ],
    "vw_FLOutstanding": [
        "Only includes IsDuebill=1 bills — Proforma bills excluded.",
        "Currency not converted — do not sum BuyCurrency ≠ SellCurrency rows.",
        "Share split assumes CCL/BL = 60/40, all others = 50/50.",
    ],
    "vw_AllOutstanding": [
        "Inherits all hazards from vw_FLOutstanding and vw_AirOutstanding.",
        "Mixed currency rows — sum only within a single currency.",
    ],
}


def _hash_sql(sql: str) -> str:
    """SHA-256 of normalised SQL (strip whitespace to reduce noise from formatting)."""
    normalised = " ".join(sql.split())
    return hashlib.sha256(normalised.encode()).hexdigest()


def build_baseline_from_sql_files() -> dict[str, ViewBaseline]:
    """
    Read the .sql files from the Phase 0 audit and record their hashes.
    This gives us a baseline to detect future changes when DB access arrives.
    """
    from datetime import datetime, timezone

    baselines: dict[str, ViewBaseline] = {}

    if not SQL_FILES_DIR.exists():
        log.warning("sql_files_dir_not_found", path=str(SQL_FILES_DIR))
        return baselines

    for sql_file in sorted(SQL_FILES_DIR.glob("*.sql")):
        view_name = sql_file.stem  # filename without .sql extension
        try:
            sql = sql_file.read_text(encoding="utf-8", errors="replace")
            baseline = ViewBaseline(
                view_name=view_name,
                sql_hash=_hash_sql(sql),
                source="sql_file",
                recorded_at=datetime.now(timezone.utc).isoformat(),
                line_count=len(sql.splitlines()),
                known_hazards=KNOWN_HAZARDS.get(view_name, []),
            )
            baselines[view_name] = baseline
        except Exception as exc:
            log.error("baseline_read_failed", file=str(sql_file), error=str(exc))

    log.info("view_baselines_built", count=len(baselines))
    return baselines


def save_baselines(baselines: dict[str, ViewBaseline]) -> None:
    data = {k: asdict(v) for k, v in baselines.items()}
    BASELINE_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    log.info("view_baselines_saved", path=str(BASELINE_FILE))


def load_baselines() -> dict[str, ViewBaseline]:
    if not BASELINE_FILE.exists():
        return {}
    try:
        raw = json.loads(BASELINE_FILE.read_text(encoding="utf-8"))
        return {k: ViewBaseline(**v) for k, v in raw.items()}
    except Exception as exc:
        log.error("view_baselines_load_failed", error=str(exc))
        return {}


def check_view_changed(
    view_name: str,
    live_sql: str,
    baselines: Optional[dict[str, ViewBaseline]] = None,
) -> bool:
    """
    Return True if the live SQL hash differs from the stored baseline.
    Call this after fetching OBJECT_DEFINITION() from the DB.
    """
    if baselines is None:
        baselines = load_baselines()
    baseline = baselines.get(view_name)
    if not baseline:
        log.warning("view_no_baseline", view=view_name)
        return True  # Treat unknown as changed (safe default)
    live_hash = _hash_sql(live_sql)
    changed = live_hash != baseline.sql_hash
    if changed:
        log.warning(
            "view_definition_changed",
            view=view_name,
            stored_hash=baseline.sql_hash[:12],
            live_hash=live_hash[:12],
        )
    return changed


def get_view_hazards(view_name: str) -> list[str]:
    """Return known hazards for a view (used in response metadata)."""
    return KNOWN_HAZARDS.get(view_name, [])

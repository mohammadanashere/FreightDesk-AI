"""
Data quality check definitions.

These checks run against the live database to validate:
  1. Relationship integrity (orphan rows, null rates)
  2. Financial formula consistency (view vs expected business result)
  3. Deletion rule effectiveness (IsDeleted rows still appearing)

Each check is defined as a SQL query that returns a result set.
The result is interpreted by the checker, not the LLM.

Status values:
  PENDING    — not yet run
  PASS       — check passed within tolerance
  WARN       — check passed but tolerance was close
  FAIL       — check failed, needs investigation
  SKIP       — check skipped (requires DB access)
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class QualityCheck:
    id: str
    name: str
    description: str
    sql: str
    relationship_id: str | None   # Links back to relationship registry
    expected_condition: str       # Human-readable pass condition
    severity: str                 # CRITICAL | HIGH | MEDIUM | LOW
    status: str = "PENDING"
    last_result: Any = None
    last_run: str | None = None


# ── Relationship integrity checks ─────────────────────────────────────────────

QUALITY_CHECKS: list[QualityCheck] = [

    QualityCheck(
        id="QC001",
        name="job_booking_orphan_rate",
        description="Job_Booking rows where BookingId does not exist in BK_MasterBookings",
        relationship_id="R001",
        severity="HIGH",
        expected_condition="Orphan rate < 1%",
        sql="""
SELECT
    COUNT(*) AS total_jobs,
    SUM(CASE WHEN b.Id IS NULL THEN 1 ELSE 0 END) AS orphan_count,
    CAST(
        100.0 * SUM(CASE WHEN b.Id IS NULL THEN 1 ELSE 0 END)
        / NULLIF(COUNT(*), 0)
    AS DECIMAL(5,2)) AS orphan_pct
FROM dbo.Job_Booking j
LEFT JOIN dbo.BK_MasterBookings b ON b.Id = j.BookingId
WHERE j.IsDeleted = 0
""",
    ),

    QualityCheck(
        id="QC002",
        name="sell_bills_null_party_rate",
        description="SellBills rows where PartyId is NULL or points to deleted party",
        relationship_id="R007",
        severity="HIGH",
        expected_condition="NULL party rate < 2%",
        sql="""
SELECT
    COUNT(*) AS total_bills,
    SUM(CASE WHEN b.PartyId IS NULL THEN 1 ELSE 0 END) AS null_party,
    SUM(CASE WHEN b.PartyId IS NOT NULL AND p.Id IS NULL THEN 1 ELSE 0 END) AS orphan_party
FROM dbo.SellBills b
LEFT JOIN dbo.M_Parties p ON p.Id = b.PartyId AND p.IsDeleted = 0
WHERE b.IsDeleted = 0 AND ISNULL(b.IsNullified, 0) = 0
""",
    ),

    QualityCheck(
        id="QC003",
        name="receivables_null_sell_bill_rate",
        description="Recievables rows where SellBillId is NULL (affects outstanding calc)",
        relationship_id="R011",
        severity="MEDIUM",
        expected_condition="NULL SellBillId rate < 5% (some are opening balances)",
        sql="""
SELECT
    COUNT(*) AS total_receivables,
    SUM(CASE WHEN SellBillId IS NULL THEN 1 ELSE 0 END) AS null_bill_id,
    SUM(CASE WHEN IsOpeningBalance = 1 THEN 1 ELSE 0 END) AS opening_balance_rows
FROM dbo.Recievables
WHERE IsDeleted = 0
""",
    ),

    QualityCheck(
        id="QC004",
        name="hbl_multiple_per_booking",
        description="Bookings with more than one active HBL (expect rare in export)",
        relationship_id="R004",
        severity="MEDIUM",
        expected_condition="< 5% of bookings have multiple HBLs",
        sql="""
SELECT
    COUNT(DISTINCT BookingId) AS bookings_with_hbl,
    SUM(CASE WHEN hbl_count > 1 THEN 1 ELSE 0 END) AS multi_hbl_bookings,
    CAST(
        100.0 * SUM(CASE WHEN hbl_count > 1 THEN 1 ELSE 0 END)
        / NULLIF(COUNT(DISTINCT BookingId), 0)
    AS DECIMAL(5,2)) AS multi_hbl_pct
FROM (
    SELECT BookingId, COUNT(*) AS hbl_count
    FROM dbo.ME_HouseBillOfLading
    WHERE IsDeleted = 0
    GROUP BY BookingId
) h
""",
    ),

    QualityCheck(
        id="QC005",
        name="credit_notes_unfinalized_proportion",
        description="Credit notes that are not finalized — excluded from outstanding calc",
        relationship_id="R012",
        severity="LOW",
        expected_condition="Informational — no pass/fail threshold",
        sql="""
SELECT
    COUNT(*) AS total_cn,
    SUM(CASE WHEN IsFinalized = 1 THEN 1 ELSE 0 END) AS finalized,
    SUM(CASE WHEN IsFinalized = 0 THEN 1 ELSE 0 END) AS draft,
    SUM(CASE WHEN IsDeleted  = 1 THEN 1 ELSE 0 END) AS deleted
FROM dbo.CreditNotes
""",
    ),

    QualityCheck(
        id="QC006",
        name="sell_bill_currency_distribution",
        description="Distribution of GlobalCurrency values in SellBills",
        relationship_id=None,
        severity="MEDIUM",
        expected_condition="Informational — reveals multi-currency exposure",
        sql="""
SELECT
    ISNULL(NULLIF(LTRIM(RTRIM(GlobalCurrency)), ''), '(blank=local)') AS currency,
    UserCountry,
    COUNT(*) AS bill_count,
    SUM(GrandTotal) AS total_amount
FROM dbo.SellBills
WHERE IsDeleted = 0 AND ISNULL(IsNullified, 0) = 0
GROUP BY GlobalCurrency, UserCountry
ORDER BY bill_count DESC
""",
    ),

    QualityCheck(
        id="QC007",
        name="snapshot_age",
        description="How old is the data in this DB copy",
        relationship_id=None,
        severity="HIGH",
        expected_condition="Most recent record within 3 days (expected for DEV copy)",
        sql="""
SELECT
    'SellBills'       AS source_table,
    MAX(CreatedAt)    AS latest_record,
    MIN(CreatedAt)    AS oldest_record,
    DATEDIFF(DAY, MAX(CreatedAt), GETDATE()) AS days_since_latest
FROM dbo.SellBills WHERE IsDeleted = 0
UNION ALL
SELECT
    'BK_MasterBookings',
    MAX(CreatedAt),
    MIN(CreatedAt),
    DATEDIFF(DAY, MAX(CreatedAt), GETDATE())
FROM dbo.BK_MasterBookings WHERE IsDeleted = 0
UNION ALL
SELECT
    'Recievables',
    MAX(CreatedAt),
    MIN(CreatedAt),
    DATEDIFF(DAY, MAX(CreatedAt), GETDATE())
FROM dbo.Recievables WHERE IsDeleted = 0
""",
    ),

    QualityCheck(
        id="QC008",
        name="job_no_uniqueness",
        description="Verify JobNo is unique within UserCountry (not globally unique)",
        relationship_id="RC001",
        severity="CRITICAL",
        expected_condition="JobNo is unique within UserCountry — duplicates indicate RC001 is unsafe",
        sql="""
SELECT
    UserCountry,
    JobNo,
    COUNT(*) AS occurrence_count
FROM dbo.Job_Booking
WHERE IsDeleted = 0 AND JobNo IS NOT NULL
GROUP BY UserCountry, JobNo
HAVING COUNT(*) > 1
ORDER BY occurrence_count DESC
""",
    ),

]


def get_check(check_id: str) -> QualityCheck | None:
    return next((c for c in QUALITY_CHECKS if c.id == check_id), None)


def checks_for_relationship(rel_id: str) -> list[QualityCheck]:
    return [c for c in QUALITY_CHECKS if c.relationship_id == rel_id]

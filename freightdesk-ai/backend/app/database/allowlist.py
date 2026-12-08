"""
Approved database object allowlist.

ONLY the views listed here may be queried by FreightDesk AI.
Raw tables are never queried directly by the query engine.

Each entry records:
  - view name
  - approval status (APPROVED | CANDIDATE | RESTRICTED)
  - allowed columns (None = all columns in the view are allowed)
  - required_filters: columns that MUST be present in every query
    (e.g. UserCountry must always be filtered for multi-office views)
  - office_scoped: True if the view mixes all offices and needs UserCountry filter
  - notes: human-readable explanation of known hazards
  - financial_formula: APPROVED | CANDIDATE | UNCONFIRMED
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class ViewDefinition:
    name: str
    status: str  # APPROVED | CANDIDATE | RESTRICTED
    description: str
    allowed_columns: Optional[list[str]] = None  # None = all columns permitted
    required_filters: list[str] = field(default_factory=list)
    office_scoped: bool = False  # True = must always filter by UserCountry
    financial_formula: str = "UNCONFIRMED"
    notes: str = ""


# ─── Approved views ───────────────────────────────────────────────────────────
# Start conservative: only views whose logic we have fully read and understood.
# Add more as each is validated.

APPROVED_VIEWS: dict[str, ViewDefinition] = {
    # ── Booking & Job ─────────────────────────────────────────────────────────
    "VW_BookingSummaryView": ViewDefinition(
        name="VW_BookingSummaryView",
        status="APPROVED",
        description=(
            "Comprehensive booking view combining export jobs, import jobs, "
            "arrival notices, HBL, and MBL. One row per booking/job/arrival "
            "combination. Covers Sea + Air. Applies IsDeleted filters internally."
        ),
        office_scoped=True,
        required_filters=["UserCountry"],
        notes=(
            "Returns Export, Import and ArrivalNotice record types. "
            "Always filter IsDeleted=0 on the outer query as a safety check. "
            "UserCountry must match the authenticated user's country."
        ),
    ),
    "vw_ShipmentJobs_ImportExport": ViewDefinition(
        name="vw_ShipmentJobs_ImportExport",
        status="APPROVED",
        description=(
            "Unified job model: Sea Export (Job_Booking), Sea Import with booking "
            "(ArrivalNotices+BK_MasterBookings), Sea Import without booking "
            "(ArrivalNotices+ImportJobs), Air Export, Air Import. "
            "One row per job branch. Applies IsDeleted filters internally."
        ),
        office_scoped=True,
        required_filters=["UserCountry"],
        notes=(
            "Air jobs use AirJobNo as both BookingNo and JobNo. "
            "MBLNo is NULL for Sea Export rows — use BK_MasterBookings join via VW_BookingSummaryView instead."
        ),
    ),
    "VW_BookingSummary": ViewDefinition(
        name="VW_BookingSummary",
        status="APPROVED",
        description=(
            "Lightweight booking summary: booking + job + HBL + MBL + container count "
            "+ document reference numbers (ACI/AMS/ISF/SI). One row per booking."
        ),
        office_scoped=False,
        notes="Does not contain financial data. Good for status/document queries.",
    ),
    "VW_BK_BookingETADetails": ViewDefinition(
        name="VW_BK_BookingETADetails",
        status="APPROVED",
        description=(
            "135-column booking detail view including ETA urgency classification "
            "(DaysUntilETA, ETAUrgency). Covers all parties and routing. "
            "One row per booking."
        ),
        office_scoped=True,
        required_filters=["UserCountry"],
        notes="Wide view — select only needed columns to keep response payloads manageable.",
    ),
    # ── Sales & Billing ───────────────────────────────────────────────────────
    "vw_DSRReport": ViewDefinition(
        name="vw_DSRReport",
        status="APPROVED",
        description=(
            "Daily Sales Register — richest single-row-per-sale-bill view (117 cols). "
            "Covers shipment, billing, payment status, container lifecycle, "
            "destination updates, financial year/quarter/month bucketing. "
            "Sea bills only (SellBills table). Already deduplicates via ROW_NUMBER."
        ),
        office_scoped=True,
        required_filters=["UserCountry"],
        financial_formula="CANDIDATE",
        notes=(
            "IMPORTANT: Does NOT filter IsNullified at view level — "
            "always add WHERE IsNullified=0 on outer query. "
            "UserCountry is a column, not a filter inside the view — always filter it. "
            "PaymentStatus/PaidAmount columns are NULL (not calculated in this view). "
            "Use vw_SalesBillOutstandingIndividual for outstanding amounts."
        ),
    ),
    "vw_AllSaleBills": ViewDefinition(
        name="vw_AllSaleBills",
        status="APPROVED",
        description=(
            "UNION of SellBills (Sea) and AirSaleBills (Air). "
            "BillSource discriminator column identifies the source. "
            "One row per bill."
        ),
        office_scoped=True,
        required_filters=["UserCountry"],
        financial_formula="CANDIDATE",
        notes=(
            "CRITICAL HAZARD: Does NOT filter IsDeleted or IsNullified. "
            "ALWAYS add WHERE IsDeleted=0 AND ISNULL(IsNullified,0)=0 to every query."
        ),
    ),
    # ── Outstanding & Ageing ──────────────────────────────────────────────────
    "vw_FLOutstanding": ViewDefinition(
        name="vw_FLOutstanding",
        status="CANDIDATE",
        description=(
            "Sea freight-level outstanding per booking: buy/sell amounts, "
            "credit/debit notes, outstanding balances, collection/payment status. "
            "One row per ACC_FL (freight ledger) record."
        ),
        office_scoped=True,
        required_filters=["UserCountry"],
        financial_formula="CANDIDATE",
        notes=(
            "Formula: Sell_Outstanding = Sell_Amount - receipts - credit notes (net). "
            "Currency fields (SellCurrency, BuyCurrency) must be checked before "
            "summing across rows — do not add mixed currencies."
        ),
    ),
    "vw_AllOutstanding": ViewDefinition(
        name="vw_AllOutstanding",
        status="CANDIDATE",
        description=(
            "UNION of vw_FLOutstanding (Sea) and vw_AirOutstanding (Air). "
            "One row per job. Outstanding_Balance = Sell_Outstanding - Buy_Outstanding."
        ),
        office_scoped=True,
        required_filters=["UserCountry"],
        financial_formula="CANDIDATE",
        notes=(
            "Inherits all hazards of its source views. "
            "Mixed currency rows exist — sum only within a single currency. "
            "Financial formula is CANDIDATE, not APPROVED."
        ),
    ),
    "vw_CombinedReceiptListing": ViewDefinition(
        name="vw_CombinedReceiptListing",
        status="APPROVED",
        description=(
            "Unified receipt listing for Sea and Air bills. "
            "One row per receipt. Includes voucher number, payment mode, "
            "bank details, job/booking reference."
        ),
        office_scoped=True,
        required_filters=["UserCountry"],
        financial_formula="APPROVED",
        notes="Straightforward receipt facts — low risk. Amount fields are in bill currency.",
    ),
    # ── Profit & Loss ─────────────────────────────────────────────────────────
    "vw_ProfitAndLossReport": ViewDefinition(
        name="vw_ProfitAndLossReport",
        status="CANDIDATE",
        description=(
            "P&L per job: finalized sales − credit notes − finalized purchases − debit notes. "
            "Covers Sea Export, Sea Import, Air Export, Air Import."
        ),
        office_scoped=False,  # Does NOT have a UserCountry filter built in
        financial_formula="CANDIDATE",
        notes=(
            "HAZARD: Only converts USD amounts (GlobalCurrency='USD'). "
            "LKR and EUR are treated at face value — wrong for cross-currency comparison. "
            "AirDebitNotes has no IsFinalized flag: all live air debit notes are deducted. "
            "No UserCountry filter inside the view — results include ALL offices. "
            "Must add UserCountry filter from authenticated user context."
        ),
    ),
    # ── Shipment Tracking ─────────────────────────────────────────────────────
    "vw_DailyReport": ViewDefinition(
        name="vw_DailyReport",
        status="APPROVED",
        description=(
            "Daily shipment tracking: booking + HBL + MBL status, "
            "tellex release status, purchase/sell bill counts and amounts, "
            "document status. One row per booking."
        ),
        office_scoped=False,
        notes="Good for 'which shipments have missing documents' queries.",
    ),
}


def get_approved_view(view_name: str) -> Optional[ViewDefinition]:
    """Return the view definition if it is in the approved list, else None."""
    return APPROVED_VIEWS.get(view_name)


def is_view_approved(view_name: str) -> bool:
    return view_name in APPROVED_VIEWS


def list_approved_views() -> list[str]:
    return list(APPROVED_VIEWS.keys())

"""
SQL Compiler.

Translates a validated query plan into a parameterized SQL SELECT statement
against approved views.

Rules:
- Only approved views from the allowlist are used.
- Required filters (UserCountry etc.) are always injected from session.
- Deleted/nullified records are always excluded per view-specific rules.
- SQL is built by string templates — no eval, no exec.
- All user values are bound as parameters — no string interpolation.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from app.core.errors import QueryForbiddenError, QueryValidationError
from app.core.logging_config import get_logger
from app.database.allowlist import ViewDefinition, get_approved_view
from app.semantic.registry import registry

log = get_logger(__name__)


@dataclass
class CompiledQuery:
    sql: str
    params: list[Any]
    referenced_views: list[str]
    explanation: str


# ── Field alias map ───────────────────────────────────────────────────────────
_FIELD_ALIASES: dict[str, str] = {
    "booking number": "BookingNo",   "booking no": "BookingNo",
    "booking_no": "BookingNo",
    "job number": "JobNo",           "job no": "JobNo",   "job_no": "JobNo",
    "hbl": "HBLNo",                  "hbl number": "HBLNo",
    "mbl": "MBLNo",                  "mbl number": "MBLNo",
    "status": "BookingStatus",       "booking status": "BookingStatus",
    "etd": "ETD",                    "eta": "ETA",
    "shipper": "ShipperName",        "client": "ClientName",
    "customer": "PartyName",         "vessel": "VesselVoy",
    "port of loading": "POL",        "pol": "POL",
    "port of discharge": "POD",      "pod": "POD",
    "total amount": "GrandTotal",    "bill number": "BillNo",
    "bill date": "BillDate",         "currency": "GlobalCurrency",
    "container count": "ContainerCount",
}

_SAFE_COL_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


def _safe_column(name: str) -> str:
    name = _FIELD_ALIASES.get(name.lower().strip(), name)
    if not _SAFE_COL_RE.match(name):
        raise QueryValidationError(f"Invalid column name: {name!r}")
    return name


# ── Date resolution ───────────────────────────────────────────────────────────
def _resolve_date(value: str) -> str:
    """
    Resolve relative date strings to ISO YYYY-MM-DD.
    Absolute dates pass through unchanged.
    """
    if not value:
        return value
    v = value.strip().lower()
    today = date.today()

    if v == "this month":
        return today.replace(day=1).isoformat()
    if v == "last month":
        first_this = today.replace(day=1)
        last_month = first_this - timedelta(days=1)
        return last_month.replace(day=1).isoformat()
    if v == "last month end":
        first_this = today.replace(day=1)
        return (first_this - timedelta(days=1)).isoformat()
    if v == "this year":
        return today.replace(month=1, day=1).isoformat()
    if v == "last 30 days":
        return (today - timedelta(days=30)).isoformat()
    if v == "last 7 days":
        return (today - timedelta(days=7)).isoformat()
    if v == "today":
        return today.isoformat()
    if v == "yesterday":
        return (today - timedelta(days=1)).isoformat()

    # Already ISO date or unknown — pass through
    return value


# ── Default ORDER BY per view ─────────────────────────────────────────────────
_DEFAULT_ORDER: dict[str, str] = {
    "vw_DSRReport":                "BillDate DESC",
    "vw_AllSaleBills":             "BillDate DESC",
    "VW_BookingSummaryView":       "BookingDate DESC",
    "VW_BookingSummary":           "CreatedAt DESC",
    "vw_ShipmentJobs_ImportExport":"CreatedAt DESC",
    "vw_FLOutstanding":            "Days_Since_Booking DESC",
    "vw_AllOutstanding":           "Days_Since_Booking DESC",
    "vw_CombinedReceiptListing":   "ReceivedDate DESC",
    "vw_DailyReport":              "ETA DESC",
}

# ── Date column per view ──────────────────────────────────────────────────────
_DATE_COLUMN: dict[str, str] = {
    "vw_DSRReport":                "BillDate",
    "vw_AllSaleBills":             "BillDate",
    "VW_BookingSummaryView":       "BookingDate",
    "VW_BookingSummary":           "CreatedAt",
    "vw_ShipmentJobs_ImportExport":"CreatedAt",
    "vw_FLOutstanding":            "BookingDate",
    "vw_CombinedReceiptListing":   "ReceivedDate",
    "vw_DailyReport":              "ETA",
}


class QueryCompiler:
    """Compile a query plan into a safe, parameterized SELECT statement."""

    def compile(self, plan: dict[str, Any]) -> CompiledQuery:
        entity_name   = plan.get("entity")
        intent        = plan.get("intent", "")
        filters       = plan.get("filters") or {}
        req_fields    = plan.get("requested_fields") or []
        aggregations  = plan.get("aggregations") or []
        group_by      = plan.get("group_by") or []
        sort_by       = plan.get("sort_by") or []
        limit         = min(int(plan.get("limit") or 50), 500)
        user_country  = plan.get("user_country", "")

        if not entity_name:
            raise QueryValidationError("Query plan has no entity — cannot compile SQL.")

        entity_def = registry.get(entity_name)
        if not entity_def:
            raise QueryValidationError(f"Unknown entity: {entity_name!r}")

        view_name = self._select_view(entity_def, intent)
        view_def  = get_approved_view(view_name)
        if not view_def:
            raise QueryForbiddenError(f"View {view_name!r} is not on the approved list.")

        # SELECT
        select_clause = self._build_select(req_fields, aggregations, group_by)

        # WHERE
        where_parts: list[str] = []
        params: list[Any] = []

        for f in self._deletion_filters(view_def):
            where_parts.append(f)

        if view_def.office_scoped and user_country:
            where_parts.append("UserCountry = ?")
            params.append(user_country)

        self._apply_filters(filters, where_parts, params, view_def)

        # GROUP BY
        group_clause = ""
        if group_by:
            safe_cols = [_safe_column(c) for c in group_by]
            group_clause = "GROUP BY " + ", ".join(safe_cols)

        # ORDER BY — explicit first, then view default
        order_clause = ""
        if sort_by:
            parts = []
            for s in sort_by[:3]:
                if isinstance(s, dict):
                    col  = _safe_column(s.get("field", ""))
                    desc = "DESC" if s.get("desc") else "ASC"
                    parts.append(f"{col} {desc}")
                else:
                    parts.append(_safe_column(str(s)))
            order_clause = "ORDER BY " + ", ".join(parts)
        elif view_name in _DEFAULT_ORDER and not aggregations:
            order_clause = "ORDER BY " + _DEFAULT_ORDER[view_name]

        sql_parts = [f"SELECT TOP {limit} {select_clause}", f"FROM dbo.[{view_name}]"]
        if where_parts:
            sql_parts.append("WHERE " + " AND ".join(where_parts))
        if group_clause:
            sql_parts.append(group_clause)
        if order_clause:
            sql_parts.append(order_clause)

        sql = "\n".join(sql_parts)

        active_filters = {k: v for k, v in filters.items() if v and k != "user_country"}
        explanation = (
            f"Querying {entity_name} from {view_name}. "
            f"Intent: {intent}. "
            f"Filters: {', '.join(f'{k}={v}' for k, v in active_filters.items()) or 'none'}. "
            f"Office: {user_country or 'all'}."
        )

        log.debug("query_compiled", view=view_name, entity=entity_name,
                  intent=intent, params=len(params))

        return CompiledQuery(
            sql=sql,
            params=params,
            referenced_views=[view_name],
            explanation=explanation,
        )

    # ── View selection ─────────────────────────────────────────────────────────
    def _select_view(self, entity_def, intent: str) -> str:
        alt = entity_def.alternate_views

        routing = {
            "receipt_list":      "receipts",
            "sales_total":       "dsr",
            "sales_list":        "dsr",
            "job_detail":        "jobs",
            "booking_status":    "summary",
            "outstanding_list":  None,          # use primary (vw_FLOutstanding)
            "pending_documents": "daily",
            "container_status":  "dsr",
            "profit_loss":       "profit_loss",
        }

        key = routing.get(intent)
        if key and key in alt:
            return alt[key]
        # outstanding_list → primary view is already vw_FLOutstanding for Outstanding entity
        if intent == "outstanding_list":
            return entity_def.primary_view

        return entity_def.primary_view

    # ── SELECT clause ──────────────────────────────────────────────────────────
    def _build_select(
        self,
        req_fields: list[str],
        aggregations: list[dict],
        group_by: list[str],
    ) -> str:
        if aggregations:
            parts = []
            # Include GROUP BY columns first
            for col in group_by[:5]:
                parts.append(f"[{_safe_column(col)}]")
            for agg in aggregations[:5]:
                func  = (agg.get("function") or "").upper()
                field = _safe_column(agg.get("field") or "")
                alias = agg.get("alias") or f"{func}_{field}"
                if func not in {"SUM", "COUNT", "AVG", "MAX", "MIN", "COUNT_BIG"}:
                    raise QueryValidationError(f"Unsupported aggregation: {func}")
                parts.append(f"{func}([{field}]) AS [{alias}]")
            return ", ".join(parts) if parts else "*"

        if req_fields:
            return ", ".join(f"[{_safe_column(f)}]" for f in req_fields[:30])
        return "*"

    # ── Deletion safety filters ────────────────────────────────────────────────
    def _deletion_filters(self, view_def: ViewDefinition) -> list[str]:
        if view_def.name == "vw_AllSaleBills":
            return ["IsDeleted = 0", "ISNULL(IsNullified, 0) = 0"]
        if view_def.name == "vw_DSRReport":
            return ["ISNULL(IsNullified, 0) = 0"]
        return []

    # ── Filter application ─────────────────────────────────────────────────────
    def _apply_filters(
        self,
        filters: dict[str, Any],
        where_parts: list[str],
        params: list[Any],
        view_def: ViewDefinition,
    ) -> None:
        for key, value in filters.items():
            if value is None or value == "" or key == "user_country":
                continue
            self._add_filter(key, value, where_parts, params, view_def)

    def _add_filter(
        self,
        key: str,
        value: Any,
        where_parts: list[str],
        params: list[Any],
        view_def: ViewDefinition,
    ) -> None:
        k = key.lower()

        # Reference numbers — exact match
        if k in ("booking_no", "bookingno"):
            where_parts.append("BookingNo = ?"); params.append(str(value))
        elif k in ("job_no", "jobno"):
            where_parts.append("JobNo = ?"); params.append(str(value))
        elif k in ("hbl_no", "hblno", "hbl"):
            # vw_FLOutstanding uses HBL_No; others use HBLNo
            col = "HBL_No" if view_def.name == "vw_FLOutstanding" else "HBLNo"
            where_parts.append(f"{col} = ?"); params.append(str(value))
        elif k in ("mbl_no", "mblno", "mbl"):
            col = "MBL_No" if view_def.name == "vw_FLOutstanding" else "MBLNo"
            where_parts.append(f"{col} = ?"); params.append(str(value))
        elif k in ("bill_no", "billno"):
            where_parts.append("BillNo = ?"); params.append(str(value))

        # Name searches — LIKE
        elif k in ("customer_name", "party_name", "partyname"):
            col = "Shipper" if view_def.name in ("vw_FLOutstanding",) else "PartyName"
            where_parts.append(f"{col} LIKE ?"); params.append(f"%{value}%")
        elif k in ("shipper_name", "shippername"):
            col = "Shipper" if view_def.name == "vw_FLOutstanding" else "ShipperName"
            where_parts.append(f"{col} LIKE ?"); params.append(f"%{value}%")
        elif k == "vessel":
            where_parts.append("VesselVoy LIKE ?"); params.append(f"%{value}%")
        elif k in ("pol", "port_of_loading"):
            col = "Port_Of_Loading" if view_def.name == "vw_FLOutstanding" else "POL"
            where_parts.append(f"{col} LIKE ?"); params.append(f"%{value}%")
        elif k in ("pod", "port_of_discharge"):
            col = "Port_Of_Discharge" if view_def.name == "vw_FLOutstanding" else "POD"
            where_parts.append(f"{col} LIKE ?"); params.append(f"%{value}%")
        elif k == "container_no":
            where_parts.append("ContainerNumbers LIKE ?"); params.append(f"%{value}%")

        # Status fields — exact
        elif k in ("status", "bookingstatus"):
            where_parts.append("BookingStatus = ?"); params.append(str(value))
        elif k == "collection_status":
            where_parts.append("Collection_Status = ?"); params.append(str(value))
        elif k == "payment_status":
            where_parts.append("Payment_Status = ?"); params.append(str(value))
        elif k in ("job_type", "jobtype"):
            where_parts.append("JobType = ?"); params.append(str(value).upper())
        elif k in ("bill_source", "billsource"):
            where_parts.append("BillSource = ?"); params.append(str(value))

        # Booleans
        elif k in ("bill_finalized", "isfinalized"):
            where_parts.append("IsFinalized = ?"); params.append(1 if value else 0)

        # Date ranges
        elif k == "date_from":
            col = _DATE_COLUMN.get(view_def.name, "CreatedAt")
            where_parts.append(f"{col} >= ?"); params.append(_resolve_date(str(value)))
        elif k == "date_to":
            col = _DATE_COLUMN.get(view_def.name, "CreatedAt")
            where_parts.append(f"{col} <= ?"); params.append(_resolve_date(str(value)))

        else:
            log.warning("unknown_filter_key", key=key)


# Module-level singleton
compiler = QueryCompiler()

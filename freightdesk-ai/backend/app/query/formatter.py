"""
Result formatter.

Takes a QueryResult and query plan and produces a structured response payload:
  {
    "type":     "table" | "summary" | "single_value" | "narrative" | ...,
    "text":     "Natural language answer",
    "table":    { "columns": [...], "rows": [...] } | null,
    "metadata": { entity, intent, row_count, truncated, execution_ms,
                  data_note, snapshot_note }
  }

The LLM writes the narrative text; structured data is kept separate so the
frontend can render tables and charts independently.
"""
from __future__ import annotations

from typing import Any, Optional

from app.core.errors import LLMUnavailableError
from app.core.logging_config import get_logger
from app.database.gateway import QueryResult
from app.llm.base import LLMMessage
from app.llm.factory import get_llm_provider

log = get_logger(__name__)

# Data snapshot note — always shown
SNAPSHOT_NOTE = (
    "Data from ERP snapshot. Operational data may be up to 2–3 days old."
)

_FORMATTER_SYSTEM = """\
You are the response formatting module of FreightDesk AI — a business \
intelligence assistant for a freight forwarding company.

You receive a user question, context about the query, and actual database \
results. Write a clear, concise, professional natural-language answer.

Rules:
- Summarise what was found. Do not list every field if a full table is provided.
- For financial amounts, always mention the currency.
- If results were truncated, say so and suggest narrowing the filter.
- If the result is empty, say clearly that no matching records were found \
  and suggest checking the filters.
- Never invent data not present in the results.
- If explanation_requested is true, explain the calculation methodology \
  (what was included/excluded, date range, currency).
- Match the detail level to the user's role:
    Operations/Booking/Docs → focus on shipment and document details.
    Accounts/Finance        → focus on amounts, currencies, payment status.
    Management              → focus on trends, totals, and anomalies.
    Sales                   → focus on customer names and revenue.
"""


async def format_response(
    question: str,
    plan: dict[str, Any],
    result: Optional[QueryResult],
    compiler_explanation: str = "",
    error_message: Optional[str] = None,
    user_role: Optional[str] = None,
) -> dict[str, Any]:
    """Produce the final response payload."""
    response_format = plan.get("response_format", "table")

    # ── Blocked / error ───────────────────────────────────────────────────────
    if error_message:
        return {
            "type": "error",
            "text": error_message,
            "table": None,
            "metadata": {
                "entity": plan.get("entity"),
                "data_note": "Query failed.",
                "snapshot_note": SNAPSHOT_NOTE,
            },
        }

    if plan.get("unsupported_reason"):
        return {
            "type": "narrative",
            "text": plan["unsupported_reason"],
            "table": None,
            "metadata": {
                "data_note": "Question not supported with current data models.",
                "snapshot_note": SNAPSHOT_NOTE,
            },
        }

    # ── No DB (demo mode) ─────────────────────────────────────────────────────
    if result is None:
        return {
            "type": response_format,
            "text": _demo_response(plan, question),
            "table": None,
            "metadata": {
                "entity": plan.get("entity"),
                "data_note": (
                    "⚠️ Database is not connected. "
                    "This response describes what would be retrieved."
                ),
                "snapshot_note": SNAPSHOT_NOTE,
            },
        }

    # ── Table payload ─────────────────────────────────────────────────────────
    table_payload = None
    if result.rows:
        table_payload = {"columns": result.columns, "rows": result.rows}

    # ── Data notes ────────────────────────────────────────────────────────────
    notes: list[str] = []
    if result.truncated:
        notes.append(
            f"Results capped at {result.row_count} rows. "
            "Use a more specific filter to see all records."
        )
    if _uses_candidate_formula(plan):
        notes.append(
            "⚠️ Financial figures use a CANDIDATE formula "
            "not yet validated by the business owner."
        )
    if _has_mixed_currencies(result):
        notes.append(
            "⚠️ Results contain multiple currencies. "
            "Totals across currencies are not meaningful."
        )

    # ── Narrative ─────────────────────────────────────────────────────────────
    narrative = await _generate_narrative(
        question, plan, result, compiler_explanation, user_role
    )

    return {
        "type": response_format,
        "text": narrative,
        "table": table_payload,
        "metadata": {
            "entity": plan.get("entity"),
            "intent": plan.get("intent"),
            "row_count": result.row_count,
            "truncated": result.truncated,
            "execution_ms": result.execution_ms,
            "data_note": " | ".join(notes) if notes else "",
            "snapshot_note": SNAPSHOT_NOTE,
        },
    }


async def _generate_narrative(
    question: str,
    plan: dict[str, Any],
    result: QueryResult,
    explanation: str,
    user_role: Optional[str],
) -> str:
    if not result.rows:
        entity = plan.get("entity", "records")
        active_filters = {
            k: v for k, v in (plan.get("filters") or {}).items()
            if v and k != "user_country"
        }
        filter_desc = (
            ", ".join(f"{k}={v}" for k, v in active_filters.items())
            if active_filters else "none"
        )
        return (
            f"No {entity} records found matching your query. "
            f"Filters applied: {filter_desc}. "
            "Check that the values are correct and the records exist."
        )

    sample = result.rows[:8]
    data_summary = f"{result.row_count} record(s)"
    if result.truncated:
        data_summary += " (truncated — more exist)"

    prompt_parts = [
        f"User role: {user_role or 'not specified'}",
        f"User asked: {question}",
        f"Query details: {explanation}",
        f"Results: {data_summary}",
        f"Sample data (first {len(sample)} rows):",
        _rows_to_text(sample, result.columns[:12]),
        "",
        "Write a brief, professional response summarising the findings. "
        "If this is a single-record lookup, describe it conversationally. "
        "If this is a list or aggregate, summarise key counts and notable items. "
        "Do not reproduce every field — the full table is shown separately.",
    ]

    if plan.get("explanation_requested"):
        prompt_parts.append(
            "\nAlso explain how this result was calculated: what was included, "
            "excluded, the date range, and the currency used."
        )

    try:
        provider = get_llm_provider()
        response = await provider.complete(
            [
                LLMMessage(role="system", content=_FORMATTER_SYSTEM),
                LLMMessage(role="user", content="\n".join(prompt_parts)),
            ],
            temperature=0.2,
            max_tokens=512,
        )
        return response.content
    except LLMUnavailableError:
        return _plain_summary(result)


def _rows_to_text(rows: list[dict], columns: list[str]) -> str:
    if not rows:
        return "(empty)"
    lines = []
    for row in rows[:5]:
        parts = [f"{c}: {row.get(c, '')}" for c in columns if c in row]
        lines.append(", ".join(parts))
    return "\n".join(lines)


def _plain_summary(result: QueryResult) -> str:
    if result.row_count == 1:
        row = result.rows[0]
        parts = [f"{k}: {v}" for k, v in row.items() if v is not None][:8]
        return "Found 1 record: " + ", ".join(parts)
    return f"Found {result.row_count} records. See table below for details."


def _demo_response(plan: dict[str, Any], question: str) -> str:
    entity = plan.get("entity", "data")
    intent = plan.get("intent", "")
    active = {
        k: v for k, v in (plan.get("filters") or {}).items()
        if v and k != "user_country"
    }
    filter_desc = (
        " with filters: " + ", ".join(f"{k}={v}" for k, v in active.items())
        if active else ""
    )
    return (
        f"I understood your question about **{entity}** (intent: {intent}){filter_desc}. "
        "When the database is connected, I would retrieve the matching records "
        "and present them here. "
        "To enable database queries, set DB_ENABLED=true and provide connection "
        "details in backend/.env."
    )


def _uses_candidate_formula(plan: dict[str, Any]) -> bool:
    from app.semantic.registry import registry  # noqa: PLC0415
    entity = registry.get(plan.get("entity") or "")
    if entity and entity.financial_formula_status == "CANDIDATE":
        return True
    financial_intents = {
        "sales_total", "outstanding_list", "profit_loss", "sales_list",
    }
    return (plan.get("intent") or "") in financial_intents


def _has_mixed_currencies(result: QueryResult) -> bool:
    """Return True if rows contain more than one distinct non-empty currency value."""
    currency_cols = [
        c for c in result.columns
        if "currency" in c.lower() or c in ("SellCurrency", "BuyCurrency", "GlobalCurrency")
    ]
    if not currency_cols:
        return False
    for col in currency_cols:
        values = {
            str(row.get(col) or "").strip().upper()
            for row in result.rows
            if row.get(col)
        }
        values.discard("")
        if len(values) > 1:
            return True
    return False

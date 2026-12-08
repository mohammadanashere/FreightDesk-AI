"""
Query Planner.

Takes a user question + conversation history and produces a structured
QueryPlan — a JSON object the LLM generates describing what data to fetch.

The LLM is NEVER asked to write SQL directly. It produces an intent plan.
The compiler (query/compiler.py) translates the plan into safe SQL.
"""
from __future__ import annotations

import json
import re
from typing import Any, Optional

from app.core.errors import ClarificationRequired, LLMUnavailableError
from app.core.logging_config import get_logger
from app.llm.base import LLMMessage
from app.llm.factory import get_llm_provider
from app.query.session import ConversationTurn
from app.semantic.registry import registry

log = get_logger(__name__)

# ── Entity quick-reference (injected into every prompt) ───────────────────────
_ENTITY_DESCRIPTIONS = {
    "Booking":     "Master booking record — status, ETD/ETA, vessel, parties, HBL/MBL numbers.",
    "ShipmentJob": "Operational export/import job — container dates, IGM, DO, cargo details.",
    "Container":   "Container numbers, types, seal numbers, gate-in/loading/return dates.",
    "SalesBill":   "Customer invoice — bill number, amount, currency, finalization status.",
    "PurchaseBill":"Vendor invoice — purchase cost, payment status, debit notes.",
    "Outstanding": "Unpaid receivables and payables — sell/buy outstanding, collection status.",
    "Party":       "Customer, vendor, shipper, consignee, overseas agent master data.",
}

# ── System prompt ─────────────────────────────────────────────────────────────
_PLANNER_SYSTEM_PROMPT = """\
You are the query planning module of FreightDesk AI — a business intelligence \
assistant for a freight forwarding company.

Your only job is to convert the user's natural-language question into a \
structured JSON query plan. Do NOT write SQL, invent data, or answer the \
question yourself.

## User context
Role: {user_role}
Office / country: {user_country}

## Available business entities
{entity_list}

## Full entity context
{entity_context}

## Financial metric rules
- CANDIDATE metrics (sales totals, outstanding, profit): compute them BUT the \
  response must include a caveat that the formula is not yet fully validated.
- BLOCKED metrics — overdue_amount, total_revenue_ytd: DO NOT plan a query. \
  Set entity=null, aggregations=[], and set unsupported_reason explaining the \
  metric cannot be calculated yet because the business definition is pending.

## Conversation context (last turns)
{conversation_summary}

## Follow-up resolution
If the question uses pronouns ("it", "that booking", "same customer", "the \
previous job") or implicit references, resolve them from the conversation \
context above before filling filters. Never leave a resolvable reference as null.

## Filter rules
- Never set user_country — it is always injected by the backend.
- Dates: use ISO format YYYY-MM-DD, or relative strings: \
  "this month", "last month", "this year", "last 30 days", "last 7 days".
- For partial name searches use the full name the user provided; the backend \
  will apply LIKE automatically.

## Intent types
booking_status    – status/detail of a specific booking
job_detail        – full information about a job
document_lookup   – HBL, MBL, ACI, AMS, ISF reference numbers
container_status  – container numbers, types, operational dates
customer_lookup   – customer/party information and history
sales_total       – sales totals, monthly/periodic summaries
sales_list        – list of sales bills with filters
outstanding_list  – unpaid receivables or payables
receipt_list      – payment receipt history
profit_loss       – per-job or period profit/loss
shipment_list     – list of shipments matching filters
pending_documents – shipments missing HBL, MBL or other documents
general_question  – question the system cannot map to a specific entity

## Response format hints
Single record lookup      → "single_value" or "narrative"
List of records           → "table"
Aggregated totals         → "summary"
Trend / period comparison → "summary" with explanation_requested: true
Clarification needed      → set clarification_needed: true

## Output schema (JSON only — no markdown, no prose)
{{
  "intent": "<intent type>",
  "entity": "<entity name or null>",
  "action": "lookup|list|aggregate|compare",
  "filters": {{
    "booking_no": null,
    "job_no": null,
    "hbl_no": null,
    "mbl_no": null,
    "bill_no": null,
    "customer_name": null,
    "shipper_name": null,
    "vessel": null,
    "pol": null,
    "pod": null,
    "container_no": null,
    "collection_status": null,
    "payment_status": null,
    "date_from": null,
    "date_to": null,
    "status": null,
    "bill_finalized": null,
    "job_type": null,
    "bill_source": null,
    "user_country": null
  }},
  "requested_fields": [],
  "aggregations": [],
  "group_by": [],
  "sort_by": [],
  "limit": 50,
  "currency_filter": null,
  "clarification_needed": false,
  "clarification_question": null,
  "unsupported_reason": null,
  "response_format": "table",
  "explanation_requested": false
}}
"""


def _build_entity_list() -> str:
    lines = []
    for name, desc in _ENTITY_DESCRIPTIONS.items():
        lines.append(f"- {name}: {desc}")
    return "\n".join(lines)


def _build_conversation_summary(history: list[ConversationTurn]) -> str:
    if not history:
        return "(no previous turns)"
    recent = history[-3:]
    lines = []
    for i, turn in enumerate(recent, 1):
        q = turn.user_message[:80].replace("\n", " ")
        a = turn.assistant_message[:60].replace("\n", " ")
        entity = f" [{turn.entity}]" if turn.entity else ""
        lines.append(f"Turn {i}{entity}: Q: {q!r} → A: {a!r}")
    return "\n".join(lines)


def _extract_json(text: str) -> dict:
    """Extract JSON from LLM output, tolerating surrounding prose."""
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fence:
        try:
            return json.loads(fence.group(1))
        except json.JSONDecodeError:
            pass
    brace = re.search(r"\{.*\}", text, re.DOTALL)
    if brace:
        try:
            return json.loads(brace.group(0))
        except json.JSONDecodeError:
            pass
    raise ValueError(f"Could not extract JSON from LLM response: {text[:200]}")


def _build_messages(
    question: str,
    history: list[ConversationTurn],
    entity_context: str,
    user_role: str,
    user_country: str,
) -> list[LLMMessage]:
    system = _PLANNER_SYSTEM_PROMPT.format(
        user_role=user_role or "not specified",
        user_country=user_country or "not specified",
        entity_list=_build_entity_list(),
        entity_context=entity_context,
        conversation_summary=_build_conversation_summary(history),
    )
    messages = [LLMMessage(role="system", content=system)]
    messages.append(LLMMessage(role="user", content=question))
    return messages


async def create_query_plan(
    question: str,
    history: list[ConversationTurn],
    user_country: str,
    user_role: Optional[str] = None,
) -> dict[str, Any]:
    """
    Convert a user question into a structured query plan.

    Returns a validated plan dict. Raises ClarificationRequired if the LLM
    determines it cannot proceed without more information.
    """
    candidates = registry.find_by_question(question)
    if not candidates:
        candidates = registry.all_entities()

    entity_context = registry.to_llm_context(
        [e.name for e in candidates] if len(candidates) <= 3 else None
    )

    messages = _build_messages(
        question, history, entity_context,
        user_role or "not specified", user_country or "not specified",
    )
    provider = get_llm_provider()

    log.info(
        "planner_start",
        question_preview=question[:80],
        candidate_entities=[e.name for e in candidates],
        provider=provider.provider_name,
        user_role=user_role,
    )

    response = await provider.complete(messages, temperature=0.05, max_tokens=1024)

    try:
        plan = _extract_json(response.content)
    except ValueError as exc:
        log.error("planner_json_parse_failed", raw=response.content[:300], error=str(exc))
        plan = {
            "intent": "general_question",
            "entity": None,
            "unsupported_reason": "I could not interpret that question. Please rephrase and try again.",
            "response_format": "narrative",
        }

    # Always overwrite user_country — never trust the LLM
    plan["user_country"] = user_country

    if plan.get("clarification_needed") and plan.get("clarification_question"):
        raise ClarificationRequired(plan["clarification_question"])

    log.info(
        "planner_complete",
        intent=plan.get("intent"),
        entity=plan.get("entity"),
        needs_clarification=plan.get("clarification_needed", False),
        filter_count=len([v for v in (plan.get("filters") or {}).values() if v]),
    )

    return plan

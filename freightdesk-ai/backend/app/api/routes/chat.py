"""
Chat API endpoints.

POST /api/chat/session        — Create a new conversation session
POST /api/chat/message        — Send a message and get a response
DELETE /api/chat/session/{id} — End a session
GET  /api/chat/session/{id}   — Get session history
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.core.errors import (
    ClarificationRequired,
    DatabaseUnavailableError,
    LLMUnavailableError,
    QueryForbiddenError,
    QueryValidationError,
)
from app.core.logging_config import get_logger
from app.database.gateway import execute_query
from app.query.compiler import compiler
from app.query.formatter import format_response
from app.query.metric_validator import validate_plan_metrics
from app.query.planner import create_query_plan
from app.query.session import ConversationTurn, UserSession, session_store

log = get_logger(__name__)

router = APIRouter(prefix="/api/chat")


# ── Request / Response models ─────────────────────────────────────────────────

class CreateSessionRequest(BaseModel):
    user_country: str = Field(
        "",
        description=(
            "The authenticated user's country/office. "
            "In production this comes from the ERP auth token, not user input."
        ),
    )
    user_role: Optional[str] = None
    user_id: Optional[str] = None


class CreateSessionResponse(BaseModel):
    session_id: str
    message: str


class MessageRequest(BaseModel):
    session_id: str
    message: str = Field(..., min_length=1, max_length=2000)


class TablePayload(BaseModel):
    columns: list[str]
    rows: list[dict[str, Any]]


class MessageResponse(BaseModel):
    type: str  # table | summary | single_value | narrative | clarification | error
    text: str
    table: Optional[TablePayload] = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    snapshot_note: str = ""
    session_id: str


class SessionHistoryResponse(BaseModel):
    session_id: str
    turn_count: int
    turns: list[dict[str, Any]]


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/session", response_model=CreateSessionResponse)
async def create_session(body: CreateSessionRequest) -> CreateSessionResponse:
    """
    Start a new conversation session.

    In production, user_country and user_role are extracted from the ERP
    authentication token, not passed by the client. For now they are
    accepted as request body fields.
    """
    session = session_store.create_session(
        user_id=body.user_id,
        user_country=body.user_country,
        user_role=body.user_role,
    )
    log.info(
        "session_created",
        session_id=session.session_id,
        user_country=body.user_country,
        user_role=body.user_role,
    )
    return CreateSessionResponse(
        session_id=session.session_id,
        message="Session started. How can I help you?",
    )


@router.post("/message", response_model=MessageResponse)
async def send_message(body: MessageRequest) -> MessageResponse:
    """Process a user message and return a response."""
    # Retrieve and validate session
    session = session_store.get_session(body.session_id)
    if not session:
        raise HTTPException(
            status_code=404,
            detail="Session not found or expired. Please start a new session.",
        )

    question = body.message.strip()
    log.info(
        "message_received",
        session_id=body.session_id,
        question_preview=question[:80],
    )

    plan: dict = {}
    result = None
    assistant_text = ""
    response_type = "narrative"

    try:
        # ── Step 1: Plan ──────────────────────────────────────────────────────
        plan = await create_query_plan(
            question=question,
            history=session.recent_turns(5),
            user_country=session.user_country,
            user_role=session.user_role,
        )

        # ── Step 2: Metric validation ─────────────────────────────────────
        metric_ok, metric_msg = validate_plan_metrics(plan)
        if not metric_ok:
            formatted = await format_response(
                question=question,
                plan={**plan, "unsupported_reason": metric_msg},
                result=None,
                user_role=session.user_role,
            )
            response_type = formatted["type"]
            assistant_text = formatted["text"]
            table_data = formatted.get("table")
            metadata = formatted.get("metadata", {})
        else:

        # ── Step 3: Compile SQL ───────────────────────────────────────────────
            compiled = None
            if plan.get("entity") and not plan.get("unsupported_reason"):
                compiled = compiler.compile(plan)

            # ── Step 4: Execute ───────────────────────────────────────────────
            if compiled:
                try:
                    result = execute_query(
                        sql=compiled.sql,
                        params=tuple(compiled.params),
                        referenced_views=compiled.referenced_views,
                    )
                except DatabaseUnavailableError:
                    result = None

            # ── Step 5: Format ────────────────────────────────────────────────
            formatted = await format_response(
                question=question,
                plan=plan,
                result=result,
                compiler_explanation=compiled.explanation if compiled else "",
                user_role=session.user_role,
            )
            response_type = formatted["type"]
            assistant_text = formatted["text"]
            table_data = formatted.get("table")
            metadata = formatted.get("metadata", {})

    except ClarificationRequired as exc:
        response_type = "clarification"
        assistant_text = exc.clarification_question
        table_data = None
        metadata = {"data_note": "Clarification needed."}

    except QueryForbiddenError as exc:
        response_type = "error"
        assistant_text = str(exc.message)
        table_data = None
        metadata = {"data_note": "Access denied."}

    except QueryValidationError as exc:
        response_type = "error"
        assistant_text = f"I could not process that query: {exc.message}"
        table_data = None
        metadata = {}

    except LLMUnavailableError:
        response_type = "error"
        assistant_text = (
            "The AI service is currently unavailable. "
            "Please check the LLM provider configuration."
        )
        table_data = None
        metadata = {}

    except Exception as exc:
        log.exception("message_processing_failed", session_id=body.session_id)
        response_type = "error"
        assistant_text = "An unexpected error occurred. Please try again."
        table_data = None
        metadata = {}

    # ── Record turn ───────────────────────────────────────────────────────────
    plan_summary = f"Intent: {plan.get('intent', '?')}, Entity: {plan.get('entity', '?')}"
    session.add_turn(
        ConversationTurn(
            user_message=question,
            assistant_message=assistant_text,
            plan_summary=plan_summary,
            entity=plan.get("entity"),
            intent=plan.get("intent"),
        )
    )

    return MessageResponse(
        type=response_type,
        text=assistant_text,
        table=TablePayload(**table_data) if table_data else None,
        metadata=metadata,
        snapshot_note=metadata.get("snapshot_note", ""),
        session_id=body.session_id,
    )


@router.get("/session/{session_id}", response_model=SessionHistoryResponse)
async def get_session_history(session_id: str) -> SessionHistoryResponse:
    """Return conversation history for a session."""
    session = session_store.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found or expired.")

    turns = [
        {
            "user": t.user_message,
            "assistant": t.assistant_message,
            "intent": t.intent,
            "entity": t.entity,
        }
        for t in session.turns
    ]
    return SessionHistoryResponse(
        session_id=session_id,
        turn_count=len(turns),
        turns=turns,
    )


@router.delete("/session/{session_id}")
async def delete_session(session_id: str) -> dict:
    """End a conversation session."""
    session_store.delete_session(session_id)
    return {"message": "Session ended."}

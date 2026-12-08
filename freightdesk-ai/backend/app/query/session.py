"""
Conversation session management.

Each user gets an isolated conversation context.
Sessions are stored in memory (suitable for single-server deployment).
A Redis backend can be substituted later for multi-instance deployments.

Security rules:
- Sessions are keyed by a generated session_id — never by username or user_id directly.
- Context from one user's session never bleeds into another's.
- Sessions expire after SESSION_TTL_MINUTES of inactivity.
"""
from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class ConversationTurn:
    """One question-answer pair in a conversation."""

    user_message: str
    assistant_message: str
    plan_summary: str = ""  # Compact summary of the query plan (for LLM context)
    entity: Optional[str] = None
    intent: Optional[str] = None
    timestamp: float = field(default_factory=time.time)


@dataclass
class UserSession:
    session_id: str
    user_id: Optional[str] = None
    user_country: str = ""
    user_role: Optional[str] = None
    turns: list[ConversationTurn] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    last_active: float = field(default_factory=time.time)

    def add_turn(self, turn: ConversationTurn) -> None:
        self.turns.append(turn)
        self.last_active = time.time()
        # Keep only the last 20 turns to prevent unbounded memory growth
        if len(self.turns) > 20:
            self.turns = self.turns[-20:]

    def is_expired(self, ttl_minutes: int) -> bool:
        return (time.time() - self.last_active) > (ttl_minutes * 60)

    def recent_turns(self, n: int = 5) -> list[ConversationTurn]:
        return self.turns[-n:]


class SessionStore:
    """In-memory session store with TTL-based eviction."""

    def __init__(self, ttl_minutes: int = 480) -> None:
        self._sessions: dict[str, UserSession] = {}
        self._ttl = ttl_minutes

    def create_session(
        self,
        user_id: Optional[str] = None,
        user_country: str = "",
        user_role: Optional[str] = None,
    ) -> UserSession:
        session_id = secrets.token_urlsafe(32)
        session = UserSession(
            session_id=session_id,
            user_id=user_id,
            user_country=user_country,
            user_role=user_role,
        )
        self._sessions[session_id] = session
        self._evict_expired()
        return session

    def get_session(self, session_id: str) -> Optional[UserSession]:
        session = self._sessions.get(session_id)
        if session and session.is_expired(self._ttl):
            del self._sessions[session_id]
            return None
        if session:
            session.last_active = time.time()
        return session

    def delete_session(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

    def _evict_expired(self) -> None:
        """Remove expired sessions. Called periodically on creates."""
        expired = [
            sid
            for sid, s in self._sessions.items()
            if s.is_expired(self._ttl)
        ]
        for sid in expired:
            del self._sessions[sid]

    def session_count(self) -> int:
        return len(self._sessions)


# Module-level singleton
from app.core.config import settings  # noqa: E402

session_store = SessionStore(ttl_minutes=settings.session_ttl_minutes)

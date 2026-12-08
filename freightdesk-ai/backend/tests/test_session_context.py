"""Tests for session management and conversation context."""
import time
import pytest
from app.query.session import ConversationTurn, SessionStore, UserSession


def _make_turn(user_msg: str, assistant_msg: str = "ok") -> ConversationTurn:
    return ConversationTurn(
        user_message=user_msg,
        assistant_message=assistant_msg,
        plan_summary="test",
    )


def test_session_stores_turns():
    store = SessionStore(ttl_minutes=60)
    s = store.create_session(user_country="India")
    s.add_turn(_make_turn("What is booking BK001?"))
    assert len(s.turns) == 1


def test_session_caps_at_20_turns():
    store = SessionStore(ttl_minutes=60)
    s = store.create_session(user_country="India")
    for i in range(25):
        s.add_turn(_make_turn(f"Question {i}"))
    assert len(s.turns) == 20
    # Most recent 20 kept
    assert s.turns[-1].user_message == "Question 24"
    assert s.turns[0].user_message == "Question 5"


def test_session_expires_after_ttl():
    store = SessionStore(ttl_minutes=0)  # 0 minutes = expires immediately
    s = store.create_session(user_country="India")
    sid = s.session_id
    # Force expiry by making last_active far in the past
    s.last_active = time.time() - 1
    result = store.get_session(sid)
    assert result is None


def test_sessions_are_isolated():
    store = SessionStore(ttl_minutes=60)
    s1 = store.create_session(user_country="India")
    s2 = store.create_session(user_country="United States")
    s1.add_turn(_make_turn("India question"))
    s2.add_turn(_make_turn("US question"))
    assert len(s1.turns) == 1
    assert len(s2.turns) == 1
    assert s1.turns[0].user_message != s2.turns[0].user_message


def test_recent_turns_returns_last_n():
    store = SessionStore(ttl_minutes=60)
    s = store.create_session(user_country="India")
    for i in range(10):
        s.add_turn(_make_turn(f"Q{i}"))
    recent = s.recent_turns(3)
    assert len(recent) == 3
    assert recent[-1].user_message == "Q9"


def test_delete_session():
    store = SessionStore(ttl_minutes=60)
    s = store.create_session(user_country="India")
    sid = s.session_id
    store.delete_session(sid)
    assert store.get_session(sid) is None


def test_user_country_persists_in_session():
    store = SessionStore(ttl_minutes=60)
    s = store.create_session(user_country="Sri Lanka", user_role="Manager")
    sid = s.session_id
    retrieved = store.get_session(sid)
    assert retrieved is not None
    assert retrieved.user_country == "Sri Lanka"
    assert retrieved.user_role == "Manager"

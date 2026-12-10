"""Persists chat sessions and messages so the frontend can show a ChatGPT-style session list.

Every session belongs to a user_id (the Supabase Auth user id) - all reads/writes are scoped
to a single user, so one user never sees another's conversations.

Works on both SQLite (dev) and Postgres (prod) via SQLAlchemy Core - no dialect-specific SQL.
Datetimes are converted to ISO strings before leaving this module so callers never have to
think about driver-specific types (mirrors the normalization done in sql_executor.py).
"""
import datetime
import json
import uuid

from sqlalchemy import (
    MetaData, Table, Column, String, Text, DateTime,
    ForeignKey, select, insert, update, delete, desc,
)
from sqlalchemy.engine import Engine

metadata = MetaData()

chat_sessions = Table(
    "chat_sessions", metadata,
    Column("id", String, primary_key=True),
    Column("user_id", String, nullable=False),
    Column("title", String, nullable=False),
    Column("created_at", DateTime, nullable=False),
    Column("updated_at", DateTime, nullable=False),
)

chat_messages = Table(
    "chat_messages", metadata,
    Column("id", String, primary_key=True),
    Column("session_id", String, ForeignKey("chat_sessions.id"), nullable=False),
    Column("role", String, nullable=False),  # "user" | "assistant"
    Column("question", Text),
    Column("sql", Text),
    Column("results", Text),  # JSON-serialized list[dict]
    Column("explanation", Text),
    Column("error", Text),
    Column("created_at", DateTime, nullable=False),
)


def ensure_chat_tables(engine: Engine) -> None:
    metadata.create_all(engine, tables=[chat_sessions, chat_messages], checkfirst=True)


def _now() -> datetime.datetime:
    return datetime.datetime.utcnow()


def _serialize_session(row) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "created_at": row["created_at"].isoformat(),
        "updated_at": row["updated_at"].isoformat(),
    }


def _serialize_message(row) -> dict:
    return {
        "id": row["id"],
        "role": row["role"],
        "question": row["question"],
        "sql": row["sql"],
        "results": json.loads(row["results"]) if row["results"] else [],
        "explanation": row["explanation"],
        "error": row["error"],
        "created_at": row["created_at"].isoformat(),
    }


def create_session(engine: Engine, user_id: str, title: str) -> dict:
    session_id = str(uuid.uuid4())
    now = _now()
    with engine.begin() as conn:
        conn.execute(insert(chat_sessions).values(
            id=session_id, user_id=user_id, title=title, created_at=now, updated_at=now,
        ))
    return {"id": session_id, "title": title, "created_at": now.isoformat(), "updated_at": now.isoformat()}


def list_sessions(engine: Engine, user_id: str) -> list[dict]:
    with engine.connect() as conn:
        rows = conn.execute(
            select(chat_sessions)
            .where(chat_sessions.c.user_id == user_id)
            .order_by(desc(chat_sessions.c.updated_at))
        ).mappings().all()
    return [_serialize_session(r) for r in rows]


def user_owns_session(engine: Engine, session_id: str, user_id: str) -> bool:
    with engine.connect() as conn:
        row = conn.execute(
            select(chat_sessions.c.id).where(
                chat_sessions.c.id == session_id, chat_sessions.c.user_id == user_id
            )
        ).fetchone()
    return row is not None


def get_messages(engine: Engine, session_id: str) -> list[dict]:
    with engine.connect() as conn:
        rows = conn.execute(
            select(chat_messages)
            .where(chat_messages.c.session_id == session_id)
            .order_by(chat_messages.c.created_at)
        ).mappings().all()
    return [_serialize_message(r) for r in rows]


def get_recent_turns(engine: Engine, session_id: str, limit: int) -> list[dict]:
    """Return the last `limit` successfully answered {question, sql} pairs, oldest first."""
    with engine.connect() as conn:
        rows = conn.execute(
            select(chat_messages.c.role, chat_messages.c.question, chat_messages.c.sql,
                   chat_messages.c.error)
            .where(chat_messages.c.session_id == session_id)
            .order_by(chat_messages.c.created_at)
        ).mappings().all()

    turns, question = [], None
    for row in rows:
        if row["role"] == "user":
            question = row["question"]
        elif question and row["sql"] and not row["error"]:
            turns.append({"question": question, "sql": row["sql"]})
            question = None
    return turns[-limit:]


def add_message(
    engine: Engine,
    session_id: str,
    role: str,
    question: str | None = None,
    sql: str | None = None,
    results: list[dict] | None = None,
    explanation: str | None = None,
    error: str | None = None,
) -> str:
    message_id = str(uuid.uuid4())
    now = _now()
    with engine.begin() as conn:
        conn.execute(insert(chat_messages).values(
            id=message_id,
            session_id=session_id,
            role=role,
            question=question,
            sql=sql,
            results=json.dumps(results) if results is not None else None,
            explanation=explanation,
            error=error,
            created_at=now,
        ))
        conn.execute(
            update(chat_sessions).where(chat_sessions.c.id == session_id).values(updated_at=now)
        )
    return message_id


def rename_session(engine: Engine, session_id: str, title: str) -> None:
    with engine.begin() as conn:
        conn.execute(
            update(chat_sessions)
            .where(chat_sessions.c.id == session_id)
            .values(title=title, updated_at=_now())
        )


def delete_session(engine: Engine, session_id: str) -> None:
    with engine.begin() as conn:
        conn.execute(delete(chat_messages).where(chat_messages.c.session_id == session_id))
        conn.execute(delete(chat_sessions).where(chat_sessions.c.id == session_id))

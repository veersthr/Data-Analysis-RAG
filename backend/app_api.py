"""FastAPI app exposing the Text-to-SQL + RAG pipeline plus per-user persisted chat sessions."""
import logging

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from src.auth import CurrentUser, get_current_user
from src.config import settings
from src.db import get_engine
from src.chat_store import (
    ensure_chat_tables, create_session, list_sessions, user_owns_session,
    get_messages, get_recent_turns, add_message, rename_session, delete_session,
)
from src.pipeline import Pipeline
from src.rate_limiter import RateLimiter, RateLimitExceeded

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Data Analytics RAG API")

# Frontend is a separately deployed app (Vite/React dev server locally, Vercel in prod).
# Restrict this list to known frontend origins in production instead of "*".
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

_pipeline = Pipeline()
ensure_chat_tables(get_engine())
_rate_limiter = RateLimiter(settings.RATE_LIMIT_PER_MINUTE, settings.RATE_LIMIT_PER_DAY)

TITLE_MAX_LEN = 48
QUESTION_MAX_LEN = 500  # keep in sync with MessageInput.tsx


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=QUESTION_MAX_LEN)
    session_id: str | None = None


class AskResponse(BaseModel):
    session_id: str
    sql: str | None = None
    results: list[dict] = []
    explanation: str | None = None
    error: str | None = None


class SessionOut(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str


class MessageOut(BaseModel):
    id: str
    role: str
    question: str | None = None
    sql: str | None = None
    results: list[dict] = []
    explanation: str | None = None
    error: str | None = None
    created_at: str


class RenameRequest(BaseModel):
    title: str


def _make_title(question: str) -> str:
    q = question.strip()
    if len(q) <= TITLE_MAX_LEN:
        return q or "New chat"
    return q[:TITLE_MAX_LEN].rstrip() + "…"


def _require_ownership(session_id: str, user: CurrentUser) -> None:
    if not user_owns_session(get_engine(), session_id, user.id):
        raise HTTPException(status_code=404, detail="Session not found")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/sessions", response_model=list[SessionOut])
def get_sessions(user: CurrentUser = Depends(get_current_user)):
    return list_sessions(get_engine(), user.id)


@app.post("/sessions", response_model=SessionOut)
def new_session(user: CurrentUser = Depends(get_current_user)):
    return create_session(get_engine(), user.id, title="New chat")


@app.get("/sessions/{session_id}/messages", response_model=list[MessageOut])
def get_session_messages(session_id: str, user: CurrentUser = Depends(get_current_user)):
    _require_ownership(session_id, user)
    return get_messages(get_engine(), session_id)


@app.patch("/sessions/{session_id}")
def rename_session_endpoint(
    session_id: str, body: RenameRequest, user: CurrentUser = Depends(get_current_user)
):
    _require_ownership(session_id, user)
    rename_session(get_engine(), session_id, body.title.strip() or "Untitled")
    return {"status": "ok"}


@app.delete("/sessions/{session_id}")
def delete_session_endpoint(session_id: str, user: CurrentUser = Depends(get_current_user)):
    _require_ownership(session_id, user)
    delete_session(get_engine(), session_id)
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(request: AskRequest, user: CurrentUser = Depends(get_current_user)):
    try:
        _rate_limiter.check(user.id)
    except RateLimitExceeded as e:
        raise HTTPException(
            status_code=429, detail=str(e), headers={"Retry-After": str(e.retry_after)}
        ) from e

    engine = get_engine()

    session_id = request.session_id
    if not session_id or not user_owns_session(engine, session_id, user.id):
        session = create_session(engine, user.id, title=_make_title(request.question))
        session_id = session["id"]

    history = get_recent_turns(engine, session_id, settings.HISTORY_TURNS)
    add_message(engine, session_id, role="user", question=request.question)

    result = _pipeline.answer_question(request.question, history)

    add_message(
        engine, session_id, role="assistant",
        sql=result.sql, results=result.results, explanation=result.explanation, error=result.error,
    )

    return AskResponse(
        session_id=session_id,
        sql=result.sql,
        results=result.results,
        explanation=result.explanation,
        error=result.error,
    )

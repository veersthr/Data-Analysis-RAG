"""FastAPI app exposing the Text-to-SQL + RAG pipeline plus persisted chat sessions."""
import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from src.db import get_engine
from src.chat_store import (
    ensure_chat_tables, create_session, list_sessions, session_exists,
    get_messages, add_message, rename_session, delete_session,
)
from src.pipeline import Pipeline

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Data Analytics RAG API")

# Frontend is a separately deployed app (Vite/React dev server locally, Vercel/Netlify in prod).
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

TITLE_MAX_LEN = 48


class AskRequest(BaseModel):
    question: str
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


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/sessions", response_model=list[SessionOut])
def get_sessions():
    return list_sessions(get_engine())


@app.post("/sessions", response_model=SessionOut)
def new_session():
    return create_session(get_engine(), title="New chat")


@app.get("/sessions/{session_id}/messages", response_model=list[MessageOut])
def get_session_messages(session_id: str):
    engine = get_engine()
    if not session_exists(engine, session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    return get_messages(engine, session_id)


@app.patch("/sessions/{session_id}")
def rename_session_endpoint(session_id: str, body: RenameRequest):
    engine = get_engine()
    if not session_exists(engine, session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    rename_session(engine, session_id, body.title.strip() or "Untitled")
    return {"status": "ok"}


@app.delete("/sessions/{session_id}")
def delete_session_endpoint(session_id: str):
    delete_session(get_engine(), session_id)
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(request: AskRequest):
    engine = get_engine()

    session_id = request.session_id
    if not session_id or not session_exists(engine, session_id):
        session = create_session(engine, title=_make_title(request.question))
        session_id = session["id"]

    add_message(engine, session_id, role="user", question=request.question)

    result = _pipeline.answer_question(request.question)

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

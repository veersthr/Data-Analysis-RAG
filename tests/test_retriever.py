"""Tests for the Groq-based retriever. The Groq call is mocked; the knowledge base is real."""
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine

import src.retriever as retriever_module
from src.chat_store import add_message, create_session, ensure_chat_tables
from src.retriever import Retriever
from src.schema_introspect import TableChunk, introspect_schema

TABLES = ["customers", "order_items", "orders", "products"]


@pytest.fixture(autouse=True)
def fake_schema(monkeypatch):
    chunks = [TableChunk(table_name=t, text=f"Table: {t}") for t in TABLES]
    monkeypatch.setattr(retriever_module, "introspect_schema", lambda engine: chunks)
    monkeypatch.setattr(retriever_module, "get_engine", lambda: None)


def make_retriever(reply):
    client = MagicMock()
    client.chat.completions.create.return_value.choices = [
        MagicMock(message=MagicMock(content=reply))
    ]
    return Retriever(client=client, model="test-model")


def test_returns_selected_entries_and_all_tables():
    hits = make_retriever("T1, G1, E2").retrieve("revenue in East?")
    assert [h["metadata"]["table_name"] for h in hits["schema_docs"]] == TABLES
    assert [h["metadata"]["term"] for h in hits["glossary_docs"]] == ["revenue"]
    assert len(hits["query_examples"]) == 1
    assert "SELECT" in hits["query_examples"][0]["metadata"]["sql"]


def test_ignores_unknown_ids_and_enforces_limits():
    hits = make_retriever("T99, G1 G2 G3 G4 G5 G6, E1 E2 E3 E4 E5").retrieve("q")
    assert len(hits["glossary_docs"]) == 4
    assert len(hits["query_examples"]) == 3


@pytest.mark.parametrize("reply", ["", None, "I cannot help with that."])
def test_unusable_reply_falls_back_to_everything(reply):
    hits = make_retriever(reply).retrieve("q")
    assert len(hits["schema_docs"]) == 4
    assert len(hits["glossary_docs"]) == 10
    assert len(hits["query_examples"]) == 15


def test_private_chat_tables_are_never_exposed_to_the_llm(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'chat.db'}")
    ensure_chat_tables(engine)
    session = create_session(engine, "user-a", "private")
    add_message(engine, session["id"], role="user", question="private question")
    assert introspect_schema(engine) == []

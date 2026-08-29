"""Embeds schema/glossary/query-example chunks and stores them in ChromaDB (local dev).

Run manually whenever the schema, glossary, or query examples change:
    python -m src.embed_and_index

Keeps the three logical collections separate (Section 7 of the spec):
  - schema_docs      one chunk per table
  - glossary_docs    one chunk per business term
  - query_examples   one chunk per NL->SQL example
"""
import yaml
import chromadb

from src.config import settings
from src.db import get_engine, ensure_vector_store, pg_upsert_vectors
from src.schema_introspect import introspect_schema
from src.embed_client import EmbeddingClient

COLLECTION_SCHEMA = "schema_docs"
COLLECTION_GLOSSARY = "glossary_docs"
COLLECTION_EXAMPLES = "query_examples"


def _get_chroma_client() -> chromadb.ClientAPI:
    return chromadb.PersistentClient(path=settings.CHROMA_PATH)


def _upsert(store, ids, documents, embeddings, metadatas, source_type: str):
    """Upsert into either a Chroma collection (DB_MODE=sqlite) or the Postgres vector_store
    table (DB_MODE=postgres), depending on what `store` is."""
    if not ids:
        return

    if settings.DB_MODE == "postgres":
        rows = [
            {"id": i, "source_type": source_type, "document": d, "metadata": m, "embedding": e}
            for i, d, m, e in zip(ids, documents, metadatas, embeddings)
        ]
        pg_upsert_vectors(get_engine(), rows)
    else:
        store.upsert(ids=ids, documents=documents, embeddings=embeddings, metadatas=metadatas)


def index_schema(store, embedder: EmbeddingClient) -> int:
    if settings.DB_MODE != "postgres":
        store = store.get_or_create_collection(COLLECTION_SCHEMA)
    chunks = introspect_schema(get_engine())

    ids = [f"schema::{c.table_name}" for c in chunks]
    documents = [c.text for c in chunks]
    embeddings = embedder.embed_batch(documents)
    metadatas = [{"source_type": "schema_docs", "table_name": c.table_name} for c in chunks]

    _upsert(store, ids, documents, embeddings, metadatas, COLLECTION_SCHEMA)
    return len(chunks)


def index_glossary(store, embedder: EmbeddingClient) -> int:
    if settings.DB_MODE != "postgres":
        store = store.get_or_create_collection(COLLECTION_GLOSSARY)
    entries = yaml.safe_load(settings.GLOSSARY_PATH.read_text()) or []

    ids, documents, metadatas = [], [], []
    for i, entry in enumerate(entries):
        term = entry["term"]
        definition = entry["definition"].strip()
        text = f"{term}: {definition}"
        ids.append(f"glossary::{i}::{term}")
        documents.append(text)
        metadatas.append({"source_type": "glossary_docs", "term": term})

    embeddings = embedder.embed_batch(documents)
    _upsert(store, ids, documents, embeddings, metadatas, COLLECTION_GLOSSARY)
    return len(entries)


def index_query_examples(store, embedder: EmbeddingClient) -> int:
    if settings.DB_MODE != "postgres":
        store = store.get_or_create_collection(COLLECTION_EXAMPLES)
    entries = yaml.safe_load(settings.QUERY_EXAMPLES_PATH.read_text()) or []

    ids, documents, metadatas = [], [], []
    for i, entry in enumerate(entries):
        question = entry["question"].strip()
        sql = entry["sql"].strip()
        # Embed on the question only (that's what we match against at retrieval time),
        # but keep the SQL alongside as metadata for the prompt builder.
        ids.append(f"example::{i}")
        documents.append(question)
        metadatas.append({"source_type": "query_examples", "question": question, "sql": sql})

    embeddings = embedder.embed_batch(documents)
    _upsert(store, ids, documents, embeddings, metadatas, COLLECTION_EXAMPLES)
    return len(entries)


def run_full_index() -> None:
    embedder = EmbeddingClient()

    if settings.DB_MODE == "postgres":
        engine = get_engine()
        ensure_vector_store(engine, settings.EMBEDDING_DIM)
        store = None
        destination = settings.DATABASE_URL
    else:
        store = _get_chroma_client()
        destination = settings.CHROMA_PATH

    n_schema = index_schema(store, embedder)
    n_glossary = index_glossary(store, embedder)
    n_examples = index_query_examples(store, embedder)

    print(f"Indexed {n_schema} schema chunks, {n_glossary} glossary terms, "
          f"{n_examples} query examples into {destination}")


if __name__ == "__main__":
    run_full_index()

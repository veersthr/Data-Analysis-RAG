"""Database connection layer. Switches between SQLite (dev) and Postgres (prod) on DB_MODE.

Postgres mode also hosts the vector store (a single `vector_store` table with a `source_type`
column standing in for Chroma's three collections - see Section 6/7 of the spec).
"""
import json

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from src.config import settings

_engine: Engine | None = None

VECTOR_TABLE = "vector_store"


def get_engine() -> Engine:
    global _engine
    if _engine is not None:
        return _engine

    if settings.DB_MODE == "sqlite":
        _engine = create_engine(f"sqlite:///{settings.DB_PATH}")
    elif settings.DB_MODE == "postgres":
        if not settings.DATABASE_URL:
            raise RuntimeError("DB_MODE=postgres requires DATABASE_URL to be set")
        _engine = create_engine(settings.DATABASE_URL)
    else:
        raise ValueError(f"Unknown DB_MODE: {settings.DB_MODE!r}")

    return _engine


def ensure_vector_store(engine: Engine, dim: int | None = None) -> None:
    """Create the pgvector extension + vector_store table/index if they don't exist.

    Postgres only. Safe to call repeatedly (idempotent).
    """
    dim = dim or settings.EMBEDDING_DIM
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.execute(text(
            f"""
            CREATE TABLE IF NOT EXISTS {VECTOR_TABLE} (
                id TEXT PRIMARY KEY,
                source_type TEXT NOT NULL,
                document TEXT NOT NULL,
                metadata JSONB NOT NULL DEFAULT '{{}}'::jsonb,
                embedding vector({dim}) NOT NULL
            )
            """
        ))
        conn.execute(text(
            f"CREATE INDEX IF NOT EXISTS {VECTOR_TABLE}_source_type_idx "
            f"ON {VECTOR_TABLE} (source_type)"
        ))


def pg_upsert_vectors(
    engine: Engine,
    rows: list[dict],
) -> None:
    """Upsert rows into vector_store. Each row: {id, source_type, document, metadata, embedding}."""
    if not rows:
        return

    with engine.begin() as conn:
        for row in rows:
            vector_literal = "[" + ",".join(str(x) for x in row["embedding"]) + "]"
            conn.execute(
                text(
                    f"""
                    INSERT INTO {VECTOR_TABLE} (id, source_type, document, metadata, embedding)
                    VALUES (:id, :source_type, :document, CAST(:metadata AS JSONB), CAST(:embedding AS vector))
                    ON CONFLICT (id) DO UPDATE SET
                        source_type = EXCLUDED.source_type,
                        document = EXCLUDED.document,
                        metadata = EXCLUDED.metadata,
                        embedding = EXCLUDED.embedding
                    """
                ),
                {
                    "id": row["id"],
                    "source_type": row["source_type"],
                    "document": row["document"],
                    "metadata": json.dumps(row["metadata"]),
                    "embedding": vector_literal,
                },
            )


def pg_query_vectors(engine: Engine, source_type: str, query_embedding: list[float], top_k: int) -> list[dict]:
    """Return the top_k closest documents (by cosine distance) within a source_type."""
    vector_literal = "[" + ",".join(str(x) for x in query_embedding) + "]"
    with engine.connect() as conn:
        result = conn.execute(
            text(
                f"""
                SELECT document, metadata
                FROM {VECTOR_TABLE}
                WHERE source_type = :source_type
                ORDER BY embedding <=> CAST(:embedding AS vector)
                LIMIT :top_k
                """
            ),
            {"source_type": source_type, "embedding": vector_literal, "top_k": top_k},
        )
        rows = result.fetchall()
    return [{"document": r[0], "metadata": r[1]} for r in rows]

"""Retrieves relevant schema/glossary/example context for a user's question.

Switches between Chroma (local dev, DB_MODE=sqlite) and Postgres+pgvector (production,
DB_MODE=postgres) based on settings.DB_MODE, mirroring db.py.
"""
import chromadb

from src.config import settings
from src.db import get_engine, pg_query_vectors
from src.embed_client import EmbeddingClient
from src.embed_and_index import COLLECTION_SCHEMA, COLLECTION_GLOSSARY, COLLECTION_EXAMPLES


class Retriever:
    def __init__(self, embedder: EmbeddingClient | None = None):
        self.embedder = embedder or EmbeddingClient()

        if settings.DB_MODE == "postgres":
            self._client = None
        elif settings.DB_MODE == "sqlite":
            self._client = chromadb.PersistentClient(path=settings.CHROMA_PATH)
        else:
            raise ValueError(f"Unknown DB_MODE: {settings.DB_MODE!r}")

    def _query(self, collection_name: str, question_embedding: list[float], top_k: int) -> list[dict]:
        if settings.DB_MODE == "postgres":
            return pg_query_vectors(get_engine(), collection_name, question_embedding, top_k)

        collection = self._client.get_or_create_collection(collection_name)
        if collection.count() == 0:
            return []

        result = collection.query(
            query_embeddings=[question_embedding],
            n_results=min(top_k, collection.count()),
        )

        hits = []
        documents = result.get("documents", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0]
        for doc, meta in zip(documents, metadatas):
            hits.append({"document": doc, "metadata": meta})
        return hits

    def retrieve(self, question: str) -> dict:
        """Return the raw retrieved hits per category, keyed by source_type."""
        question_embedding = self.embedder.embed(question, use_cache=False)

        return {
            "schema_docs": self._query(COLLECTION_SCHEMA, question_embedding, settings.TOP_K_SCHEMA),
            "glossary_docs": self._query(COLLECTION_GLOSSARY, question_embedding, settings.TOP_K_GLOSSARY),
            "query_examples": self._query(COLLECTION_EXAMPLES, question_embedding, settings.TOP_K_EXAMPLES),
        }

    def build_context_string(self, question: str) -> str:
        """Return the combined, formatted context block to embed into the SQL-generation prompt."""
        hits = self.retrieve(question)

        sections = []

        if hits["schema_docs"]:
            schema_text = "\n\n".join(h["document"] for h in hits["schema_docs"])
            sections.append(f"### Relevant schema\n{schema_text}")

        if hits["glossary_docs"]:
            glossary_text = "\n".join(f"- {h['document']}" for h in hits["glossary_docs"])
            sections.append(f"### Business term definitions\n{glossary_text}")

        if hits["query_examples"]:
            examples_text = "\n\n".join(
                f"Q: {h['metadata']['question']}\nSQL:\n{h['metadata']['sql']}"
                for h in hits["query_examples"]
            )
            sections.append(f"### Example questions and their correct SQL\n{examples_text}")

        return "\n\n".join(sections)

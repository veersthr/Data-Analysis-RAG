"""Retrieves relevant schema/glossary/example context for a user's question, using Groq.

Groq has no embedding models, so instead of vector similarity we show the LLM a compact catalog
of everything in the knowledge base (one short line per entry) and let it pick the relevant
entries. Only the picked entries are expanded into the SQL-generation prompt. This suits a small
knowledge base (tens of entries); a much larger one would need vector search again.
"""
import logging
import re

import yaml
from groq import Groq

from src.config import settings
from src.db import get_engine
from src.history import format_history
from src.schema_introspect import TABLE_DESCRIPTIONS, introspect_schema

logger = logging.getLogger("retriever")

SYSTEM_PROMPT = """You select context for a text-to-SQL system. You get a catalog of database
tables (T ids), business terms (G ids) and example questions (E ids), then a user question.

Pick the entries that would help write SQL for the question:
- every table needed, including tables needed only for joins
- at most {top_glossary} business terms the question uses or implies
- at most {top_examples} example questions most similar in logic to the user's question

Respond with ONLY the ids, comma separated, e.g.: T1, T3, G2, E5
"""


class Retriever:
    def __init__(self, client: Groq | None = None, model: str | None = None):
        self._client = client or Groq(api_key=settings.GROQ_API_KEY)
        self.model = model or settings.GROQ_MODEL
        self._entries: dict[str, dict] | None = None

    def _load_entries(self) -> dict[str, dict]:
        """Load the knowledge base once per process, keyed by catalog id.

        Restart the backend after changing the schema, glossary, or query examples.
        """
        if self._entries is not None:
            return self._entries

        entries: dict[str, dict] = {}
        for i, chunk in enumerate(introspect_schema(get_engine()), 1):
            description = TABLE_DESCRIPTIONS.get(chunk.table_name, "")
            entries[f"T{i}"] = {
                "kind": "schema_docs",
                "label": f"{chunk.table_name}: {description}",
                "document": chunk.text,
                "metadata": {"table_name": chunk.table_name},
            }

        for i, item in enumerate(yaml.safe_load(settings.GLOSSARY_PATH.read_text()) or [], 1):
            term = item["term"]
            entries[f"G{i}"] = {
                "kind": "glossary_docs",
                "label": term,
                "document": f"{term}: {item['definition'].strip()}",
                "metadata": {"term": term},
            }

        for i, item in enumerate(yaml.safe_load(settings.QUERY_EXAMPLES_PATH.read_text()) or [], 1):
            question = item["question"].strip()
            entries[f"E{i}"] = {
                "kind": "query_examples",
                "label": question,
                "document": question,
                "metadata": {"question": question, "sql": item["sql"].strip()},
            }

        self._entries = entries
        return entries

    def _select_ids(self, question: str, entries: dict[str, dict], history: list[dict]) -> list[str]:
        """Ask Groq which catalog entries are relevant. Ignores ids that don't exist."""
        catalog = "\n".join(f"{id_} | {e['label']}" for id_, e in entries.items())
        # gpt-oss models reason before replying; at the default effort they sometimes spend the
        # whole token limit reasoning and return nothing. Other models reject this parameter.
        extra = {"reasoning_effort": "low"} if "gpt-oss" in self.model else {}
        response = self._client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT.format(
                    top_glossary=settings.TOP_K_GLOSSARY, top_examples=settings.TOP_K_EXAMPLES,
                )},
                {"role": "user", "content": (
                    f"### Catalog\n{catalog}\n\n"
                    f"{format_history(history, include_sql=False)}### Question\n{question}"
                )},
            ],
            temperature=0,
            **extra,
        )
        raw = response.choices[0].message.content or ""
        found = re.findall(r"\b[TGE]\d+\b", raw.upper())
        return [id_ for id_ in dict.fromkeys(found) if id_ in entries]

    def retrieve(self, question: str, history: list[dict] | None = None) -> dict:
        """Return the relevant entries per category, keyed by source_type."""
        entries = self._load_entries()
        selected = self._select_ids(question, entries, history or [])
        if not selected:
            logger.warning("No usable ids selected; falling back to the full knowledge base")
            selected = list(entries)
            limits = {}
        else:
            limits = {
                "glossary_docs": settings.TOP_K_GLOSSARY,
                "query_examples": settings.TOP_K_EXAMPLES,
            }

        # With only a few tables, always include them all - a missing join table costs far more
        # than a slightly longer prompt. Same if the model picked no table at all.
        table_ids = [id_ for id_, e in entries.items() if e["kind"] == "schema_docs"]
        if len(table_ids) <= settings.TOP_K_SCHEMA or not set(table_ids) & set(selected):
            selected = table_ids + [id_ for id_ in selected if id_ not in table_ids]

        hits: dict[str, list[dict]] = {"schema_docs": [], "glossary_docs": [], "query_examples": []}
        for id_ in selected:
            entry = entries[id_]
            bucket = hits[entry["kind"]]
            if len(bucket) < limits.get(entry["kind"], len(entries)):
                bucket.append({"document": entry["document"], "metadata": entry["metadata"]})
        return hits

    def build_context_string(self, question: str, history: list[dict] | None = None) -> str:
        """Return the combined, formatted context block to embed into the SQL-generation prompt."""
        hits = self.retrieve(question, history)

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

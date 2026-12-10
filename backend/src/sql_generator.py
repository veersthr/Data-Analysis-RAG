"""Generates a SQL query for a natural-language question, using Groq + retrieved RAG context."""
import re

from groq import APIError, Groq, RateLimitError

from src.config import settings
from src.history import format_history

# The stored few-shot examples (knowledge/query_examples.yaml) are written in SQLite syntax.
# When the target is Postgres, tell the model to translate dialect-specific functions rather
# than copy them verbatim - date(x, '-30 days') and strftime() have no Postgres equivalent.
_DIALECT_NOTES = {
    "sqlite": (
        "The target database is SQLite - use SQLite-compatible syntax "
        "(e.g. date('now', '-30 days'), strftime())."
    ),
    "postgres": (
        "The target database is PostgreSQL - use PostgreSQL-compatible syntax "
        "(e.g. CURRENT_DATE - INTERVAL '30 days', to_char()). "
        "ROUND with a number of decimals only accepts numeric, so always cast: "
        "ROUND((expression)::numeric, 2). "
        "The example SQL provided below may be written in SQLite syntax - preserve its logic "
        "but translate any SQLite-specific functions (date(), strftime(), julianday(), etc.) "
        "to their PostgreSQL equivalents."
    ),
}


def _build_system_prompt() -> str:
    dialect_note = _DIALECT_NOTES.get(settings.DB_MODE, _DIALECT_NOTES["sqlite"])
    return f"""You are a SQL analyst assistant for a read-only analytics tool.

Rules:
- Only write SELECT queries. Never write INSERT, UPDATE, DELETE, DROP, ALTER, or TRUNCATE.
- Only reference tables and columns shown in the provided schema context. Do not invent tables
  or columns.
- Use the business term definitions provided to interpret ambiguous words (e.g. "revenue",
  "active customer", "last month") exactly as defined.
- Use the example question/SQL pairs as a style guide for how joins and filters should look on
  this schema.
- If earlier questions from this conversation are provided, the new question may be a follow-up
  (e.g. "what about the West region?"). Then keep the earlier query's analysis and change only
  what the user asks for. If the new question stands on its own, ignore the earlier ones.
- {dialect_note}
- Respond with ONLY the SQL query, wrapped in a ```sql code block. Do not include any
  explanation or commentary outside the code block.
"""


class SQLGenerationError(Exception):
    pass


def _extract_sql(raw_response: str) -> str:
    match = re.search(r"```sql\s*(.*?)\s*```", raw_response, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()

    # Fallback: no code fence found, assume the whole response is SQL.
    stripped = raw_response.strip()
    if stripped:
        return stripped

    raise SQLGenerationError("Model returned an empty response")


class SQLGenerator:
    def __init__(self, client: Groq | None = None, model: str | None = None):
        self._client = client or Groq(api_key=settings.GROQ_API_KEY)
        self.model = model or settings.GROQ_MODEL

    def generate(
        self,
        question: str,
        context: str,
        history: list[dict] | None = None,
        failed_sql: str | None = None,
        error: str | None = None,
    ) -> str:
        """Write SQL for question. Pass failed_sql and error to get a corrected query instead."""
        user_prompt = (
            f"{context}\n\n"
            f"{format_history(history)}"
            f"### Question\n{question}\n\n"
            "Write the SQL query that answers this question."
        )

        if failed_sql:
            user_prompt += (
                f"\n\n### Previous attempt (failed)\n{failed_sql}\n\n### Error\n{error}\n\n"
                "Write a corrected query that avoids this error."
            )

        try:
            response = self._client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": _build_system_prompt()},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0,
            )
        except RateLimitError as e:
            raise SQLGenerationError("The AI service is busy. Please try again in a minute.") from e
        except APIError as e:
            raise SQLGenerationError("The AI service is unavailable right now.") from e

        raw = response.choices[0].message.content or ""
        return _extract_sql(raw)

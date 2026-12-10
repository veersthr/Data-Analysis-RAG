"""Generates a plain-language explanation of query results, using Groq."""
import json

from groq import Groq

from src.config import settings
from src.history import format_history

SYSTEM_PROMPT = """You are a data analyst explaining query results to a business user.

Rules:
- Answer the original question directly and concisely, in plain language - no SQL, no jargon.
- Base your explanation only on the result rows provided. Do not speculate beyond the data.
- If the result set is empty, say so plainly and suggest a likely reason (e.g. no matching data
  for that filter/time range) rather than inventing numbers.
- Keep it to 2-4 sentences unless the data clearly calls for a short breakdown.
- You may use light markdown where it aids clarity - **bold** for key numbers or names, and
  "-" bullet lists for short breakdowns. The output is rendered as markdown, so use it
  sparingly and naturally, not on every sentence.
"""

MAX_ROWS_IN_PROMPT = 50


class Explainer:
    def __init__(self, client: Groq | None = None, model: str | None = None):
        self._client = client or Groq(api_key=settings.GROQ_API_KEY)
        self.model = model or settings.GROQ_MODEL

    def explain(self, question: str, results: list[dict], history: list[dict] | None = None) -> str:
        truncated = results[:MAX_ROWS_IN_PROMPT]
        results_json = json.dumps(truncated, default=str)

        note = ""
        if len(results) > MAX_ROWS_IN_PROMPT:
            note = f"\n(Showing first {MAX_ROWS_IN_PROMPT} of {len(results)} rows.)"

        user_prompt = (
            f"{format_history(history, include_sql=False)}"
            f"### Question\n{question}\n\n"
            f"### Query results (JSON)\n{results_json}{note}\n\n"
            "Explain this result to the user in plain language."
        )

        response = self._client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.3,
        )

        return response.choices[0].message.content.strip()

"""Formats earlier turns of a conversation for LLM prompts, so follow-up questions make sense."""


def format_history(history: list[dict] | None, include_sql: bool = True) -> str:
    """Render {question, sql} turns as a prompt section, or "" if there are none."""
    if not history:
        return ""
    turns = [
        f"Q: {turn['question']}" + (f"\nSQL:\n{turn['sql']}" if include_sql else "")
        for turn in history
    ]
    return "### Earlier in this conversation (oldest first)\n" + "\n\n".join(turns) + "\n\n"

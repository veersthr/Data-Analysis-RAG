"""Validates generated SQL is safe to run: read-only, single statement, known tables only.

This is enforced in code, not just in the LLM prompt (Section 12 guardrail: "This is a
read-only analytics tool - enforce it in code, not just in the prompt").
"""
import re

FORBIDDEN_KEYWORDS = {
    "insert", "update", "delete", "drop", "alter", "truncate",
    "create", "replace", "grant", "revoke", "attach", "detach", "pragma", "vacuum",
}


class SQLValidationError(Exception):
    pass


def _strip_sql_comments(sql: str) -> str:
    sql = re.sub(r"--[^\n]*", "", sql)
    sql = re.sub(r"/\*.*?\*/", "", sql, flags=re.DOTALL)
    return sql


def _extract_statements(sql: str) -> list[str]:
    """Split on semicolons, dropping empty trailing fragments."""
    return [s.strip() for s in sql.split(";") if s.strip()]


def _extract_table_names(sql: str) -> set[str]:
    """Best-effort extraction of table names following FROM/JOIN/INTO/UPDATE."""
    pattern = re.compile(r"\b(?:from|join)\s+([a-zA-Z_][a-zA-Z0-9_]*)", re.IGNORECASE)
    return {m.group(1).lower() for m in pattern.finditer(sql)}


def _extract_cte_names(sql: str) -> set[str]:
    """Extract names defined by a WITH clause (e.g. `WITH recent AS (...)`), which are not
    real tables and shouldn't be checked against the known-table allowlist."""
    if not re.match(r"^\s*with\b", sql, re.IGNORECASE):
        return set()
    pattern = re.compile(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\s+as\s*\(", re.IGNORECASE)
    return {m.group(1).lower() for m in pattern.finditer(sql)}


def validate_sql(sql: str, known_tables: set[str]) -> str:
    """Raise SQLValidationError if sql is unsafe. Returns the cleaned, validated SQL on success."""
    if not sql or not sql.strip():
        raise SQLValidationError("Empty SQL")

    cleaned = _strip_sql_comments(sql).strip()

    statements = _extract_statements(cleaned)
    if len(statements) == 0:
        raise SQLValidationError("Empty SQL")
    if len(statements) > 1:
        raise SQLValidationError("Only a single SQL statement is allowed")

    statement = statements[0]

    if not re.match(r"^\s*(select|with)\b", statement, re.IGNORECASE):
        raise SQLValidationError("Only SELECT (or WITH ... SELECT) statements are allowed")

    tokens = re.findall(r"[a-zA-Z_][a-zA-Z0-9_]*", statement.lower())
    forbidden_hits = FORBIDDEN_KEYWORDS.intersection(tokens)
    if forbidden_hits:
        raise SQLValidationError(f"Forbidden keyword(s) found: {', '.join(sorted(forbidden_hits))}")

    referenced_tables = _extract_table_names(statement)
    cte_names = _extract_cte_names(statement)
    unknown_tables = referenced_tables - {t.lower() for t in known_tables} - cte_names
    if unknown_tables:
        raise SQLValidationError(f"Unknown table(s) referenced: {', '.join(sorted(unknown_tables))}")

    return statement

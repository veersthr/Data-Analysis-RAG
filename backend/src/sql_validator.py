"""Validates generated SQL is safe to run: read-only, single statement, known tables only.

This is enforced in code, not just in the LLM prompt. The SQL is parsed into a syntax tree and
everything is checked against allowlists, so quoting, comma joins, subqueries or comments can't
hide a table from the check. This matters because the backend connects as the database owner:
row-level security does not apply to it, and the same database holds private chats and logins.
"""
import re

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from src.config import settings

# Nodes that write, lock, or run something other than a plain query.
_FORBIDDEN_NODES = (
    exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.DDL, exp.Drop, exp.Alter,
    exp.TruncateTable, exp.Command, exp.Into, exp.Lock,
)

# Functions sqlglot models itself (SUM, ROUND, TO_CHAR, ...) are standard SQL and safe. Any other
# function is rejected unless listed here, because Postgres has functions that run SQL passed as
# text (query_to_xml), read server files (pg_read_file), or stall the database (pg_sleep).
_EXTRA_ALLOWED_FUNCTIONS = {
    "postgres": {"age", "justify_days", "justify_interval", "isfinite"},
    "sqlite": {"date", "time", "datetime", "julianday", "unixepoch", "printf", "total"},
}

# Syntax where our parser and the database could disagree about where a string or comment ends.
_AMBIGUOUS_SYNTAX = re.compile(r"""\\|/\*|\$\w*\$|\bU&['"]""", re.IGNORECASE)


class SQLValidationError(Exception):
    pass


def _normalized_name(identifier: exp.Expression | None) -> str:
    """Unquoted names are case-insensitive; quoted names are matched exactly."""
    if not isinstance(identifier, exp.Identifier):
        return ""
    return identifier.name if identifier.args.get("quoted") else identifier.name.lower()


def _cte_name(cte: exp.CTE) -> str:
    return _normalized_name(cte.args["alias"].this)


def _is_visible_cte(table: exp.Table, name: str) -> bool:
    """True if name refers to a CTE that is in scope at this exact position.

    Comparing against all CTE names in the query is not enough: in
    `WITH a AS (SELECT * FROM secret), secret AS (SELECT 1) SELECT * FROM a` the first `secret`
    is the real table, because a CTE is only visible after its definition.
    """
    node: exp.Expression = table
    while node.parent is not None:
        parent = node.parent
        if isinstance(parent, exp.With):
            ctes = parent.expressions
            if not parent.args.get("recursive"):
                position = next(i for i, cte in enumerate(ctes) if cte is node)
                ctes = ctes[:position]
            if any(_cte_name(cte) == name for cte in ctes):
                return True
        else:
            with_clause = parent.args.get("with_")
            if with_clause is not None and with_clause is not node:
                if any(_cte_name(cte) == name for cte in with_clause.expressions):
                    return True
        node = parent
    return False


def _check_table(table: exp.Table, known_tables: set[str]) -> None:
    if isinstance(table.this, exp.Func):
        return  # e.g. FROM generate_series(...) - covered by the function check

    name = _normalized_name(table.this)
    if not name:
        raise SQLValidationError("Unsupported table expression")

    schema = _normalized_name(table.args.get("db"))
    if table.args.get("catalog") or schema not in ("", "public"):
        raise SQLValidationError(f"Unknown table(s) referenced: {table.sql()}")

    if name in known_tables or (not schema and _is_visible_cte(table, name)):
        return
    raise SQLValidationError(f"Unknown table(s) referenced: {name}")


def validate_sql(sql: str, known_tables: set[str], dialect: str | None = None) -> str:
    """Raise SQLValidationError if sql is unsafe. Returns the cleaned, validated SQL on success."""
    dialect = dialect or settings.DB_MODE
    cleaned = re.sub(r"\r\n?", "\n", sql or "").strip()
    if not cleaned:
        raise SQLValidationError("Empty SQL")

    if _AMBIGUOUS_SYNTAX.search(cleaned):
        raise SQLValidationError("Block comments, backslashes and dollar-quoting are not allowed")

    try:
        statements = [s for s in sqlglot.parse(cleaned, read=dialect) if s is not None]
    except (SqlglotError, RecursionError) as e:
        raise SQLValidationError("Could not parse the SQL") from e

    # A trailing comment after the final semicolon parses as its own empty statement.
    statements = [s for s in statements if not isinstance(s, exp.Semicolon)]
    if not statements:
        raise SQLValidationError("Empty SQL")
    if len(statements) > 1:
        raise SQLValidationError("Only a single SQL statement is allowed")

    statement = statements[0]
    if not isinstance(statement, (exp.Select, exp.SetOperation)):
        raise SQLValidationError("Only SELECT (or WITH ... SELECT) statements are allowed")

    forbidden = statement.find(*_FORBIDDEN_NODES)
    if forbidden is not None:
        raise SQLValidationError(f"Forbidden operation found: {forbidden.key.upper()}")

    allowed_functions = _EXTRA_ALLOWED_FUNCTIONS.get(dialect, set())
    for func in statement.find_all(exp.Anonymous, exp.AnonymousAggFunc):
        if func.name.lower() not in allowed_functions:
            raise SQLValidationError(f"Function not allowed: {func.name}")

    for table in statement.find_all(exp.Table):
        _check_table(table, known_tables)

    return cleaned.rstrip("; \n\t")

"""Executes validated, read-only SQL against the database and returns rows as plain dicts."""
import datetime
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from src.db import get_engine

MAX_ROWS = 500
QUERY_TIMEOUT_MS = 10_000


class SQLExecutionError(Exception):
    pass


def _normalize_value(value):
    """Convert DB-driver-specific types into plain JSON-friendly Python types.

    Postgres (via psycopg2) returns Decimal for numeric aggregates and date/datetime objects
    for date columns - neither serializes cleanly as a JSON number/string by default, and
    SQLite never produced them (dates are stored as plain text there), so this only bites once
    a query touches Postgres.
    """
    if isinstance(value, Decimal):
        as_float = float(value)
        return int(as_float) if as_float.is_integer() else as_float
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()
    return value


def execute_sql(sql: str) -> list[dict]:
    """Run sql (already validated as a single read-only SELECT) and return rows as dicts."""
    engine = get_engine()
    try:
        with engine.connect() as conn:
            if engine.dialect.name == "postgresql":
                # Second line of defence behind sql_validator.py. Both settings last only for
                # this transaction, so they don't affect chat storage on pooled connections.
                conn.execute(text("SET TRANSACTION READ ONLY"))
                conn.execute(text(f"SET LOCAL statement_timeout = {QUERY_TIMEOUT_MS}"))
            result = conn.execute(text(sql))
            columns = result.keys()
            rows = result.fetchmany(MAX_ROWS)
            return [
                {col: _normalize_value(val) for col, val in zip(columns, row)}
                for row in rows
            ]
    except SQLAlchemyError as e:
        # e.orig is the database's own message, without SQLAlchemy's copy of the whole query.
        raise SQLExecutionError(f"Query execution failed: {getattr(e, 'orig', None) or e}") from e

"""Introspects the database schema and produces one text chunk per table.

These chunks are what gets embedded and stored as the "schema_docs" collection (see
embed_and_index.py). Keeping one chunk per table (rather than one chunk for the whole DB)
keeps retrieval precise - see Section 12 guardrails.
"""
from dataclasses import dataclass

from sqlalchemy import inspect
from sqlalchemy.engine import Engine

SAMPLE_ROWS_PER_TABLE = 3

# Internal tables that live in the same database but aren't business data - never expose these
# to the LLM as queryable schema. Currently only the pgvector store (Postgres prod mode; see
# db.py VECTOR_TABLE) needs excluding since it shares the analytics database in production.
INTERNAL_TABLES = {"vector_store"}

# Short, human-written descriptions to make each schema chunk more useful for retrieval.
# Add an entry here whenever a new table is introduced.
TABLE_DESCRIPTIONS = {
    "customers": "One row per customer, including which region they belong to and when they signed up.",
    "products": "Catalog of sellable products, their category, and current unit price.",
    "orders": "One row per order placed by a customer, with order date and status "
               "(completed, cancelled, refunded).",
    "order_items": "Line items within an order: which product, how many units, and the unit "
                    "price at time of purchase. Join to orders to get order-level status/date, "
                    "and to products for category/name.",
}


@dataclass
class TableChunk:
    table_name: str
    text: str


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def introspect_schema(engine: Engine) -> list[TableChunk]:
    """Return one TableChunk per table in the connected database."""
    inspector = inspect(engine)
    chunks: list[TableChunk] = []

    for table_name in inspector.get_table_names():
        if table_name in INTERNAL_TABLES:
            continue

        columns = inspector.get_columns(table_name)
        pk = inspector.get_pk_constraint(table_name)
        fks = inspector.get_foreign_keys(table_name)

        col_lines = [f"  - {c['name']} ({c['type']})" for c in columns]

        pk_cols = pk.get("constrained_columns") or []
        pk_line = f"Primary key: {', '.join(pk_cols)}" if pk_cols else "Primary key: none"

        fk_lines = []
        for fk in fks:
            local = ", ".join(fk["constrained_columns"])
            remote_table = fk["referred_table"]
            remote_cols = ", ".join(fk["referred_columns"])
            fk_lines.append(f"  - {local} -> {remote_table}({remote_cols})")
        fk_block = "\n".join(fk_lines) if fk_lines else "  none"

        sample_rows_block = "  (no sample rows available)"
        with engine.connect() as conn:
            result = conn.exec_driver_sql(
                f"SELECT * FROM {_quote_ident(table_name)} LIMIT {SAMPLE_ROWS_PER_TABLE}"
            )
            rows = result.fetchall()
            col_names = result.keys()
            if rows:
                sample_rows_block = "\n".join(
                    "  - " + ", ".join(f"{col}={val}" for col, val in zip(col_names, row))
                    for row in rows
                )

        description = TABLE_DESCRIPTIONS.get(table_name, "")

        text = (
            f"Table: {table_name}\n"
            f"Description: {description}\n"
            f"Columns:\n" + "\n".join(col_lines) + "\n"
            f"{pk_line}\n"
            f"Foreign keys:\n{fk_block}\n"
            f"Sample rows:\n{sample_rows_block}"
        )

        chunks.append(TableChunk(table_name=table_name, text=text))

    return chunks


if __name__ == "__main__":
    from src.db import get_engine

    for chunk in introspect_schema(get_engine()):
        print(chunk.text)
        print("---")

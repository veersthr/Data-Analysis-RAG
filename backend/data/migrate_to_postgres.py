"""One-off script: copy the local SQLite sample data into the configured Postgres database.

Run manually, after setting DATABASE_URL in .env:
    python -m data.migrate_to_postgres

This does NOT touch the vector store - run `python -m src.embed_and_index` (with
DB_MODE=postgres) separately afterwards to (re)build the pgvector-backed RAG index.
"""
import sqlite3
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv
import os

BACKEND_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_ROOT / ".env")

SQLITE_PATH = BACKEND_ROOT / "data" / "sample.db"
TABLES = ["customers", "products", "orders", "order_items"]

# SQLite stores dates as plain TEXT, so a naive pandas.to_sql migration would create these as
# TEXT columns in Postgres too - which then can't be compared with date/interval arithmetic.
# Convert them to real dates before loading so Postgres creates proper DATE columns.
DATE_COLUMNS = {
    "customers": ["signup_date"],
    "orders": ["order_date"],
}

# pandas.to_sql doesn't carry over primary/foreign keys, but schema_introspect.py reports them
# to the LLM as part of the RAG context - so re-apply them by hand after the bulk load.
PRIMARY_KEYS = {
    "customers": "customer_id",
    "products": "product_id",
    "orders": "order_id",
    "order_items": "order_item_id",
}
FOREIGN_KEYS = [
    ("orders", "customer_id", "customers", "customer_id"),
    ("order_items", "order_id", "orders", "order_id"),
    ("order_items", "product_id", "products", "product_id"),
]


def migrate():
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL is not set in .env")

    sqlite_conn = sqlite3.connect(SQLITE_PATH)
    pg_engine = create_engine(database_url)

    from sqlalchemy import Date

    # Drop with CASCADE first: a plain to_sql(if_exists="replace") would try to DROP a
    # referenced table (e.g. customers) while a dependent FK (e.g. orders.customer_id) still
    # points to it, which Postgres rejects. Safe to re-run - this is dev/demo sample data.
    with pg_engine.begin() as conn:
        for table in reversed(TABLES):
            conn.execute(text(f'DROP TABLE IF EXISTS "{table}" CASCADE'))

    for table in TABLES:
        df = pd.read_sql_query(f"SELECT * FROM {table}", sqlite_conn)

        dtype_overrides = {}
        for col in DATE_COLUMNS.get(table, []):
            df[col] = pd.to_datetime(df[col]).dt.date
            dtype_overrides[col] = Date()

        df.to_sql(table, pg_engine, if_exists="replace", index=False, dtype=dtype_overrides)
        print(f"Migrated {len(df)} rows into Postgres table '{table}'")

    sqlite_conn.close()

    with pg_engine.begin() as conn:
        for table, pk_col in PRIMARY_KEYS.items():
            conn.execute(text(f'ALTER TABLE "{table}" ADD PRIMARY KEY ("{pk_col}")'))

        for table, col, ref_table, ref_col in FOREIGN_KEYS:
            conn.execute(text(
                f'ALTER TABLE "{table}" ADD FOREIGN KEY ("{col}") '
                f'REFERENCES "{ref_table}" ("{ref_col}")'
            ))

    print("Primary/foreign keys applied.")
    print("Migration complete.")


if __name__ == "__main__":
    migrate()

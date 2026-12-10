"""Security tests for sql_validator.py: private tables must be unreachable, real queries must pass."""
import pytest
import yaml

from src.config import settings
from src.sql_validator import SQLValidationError, validate_sql

TABLES = {"customers", "products", "orders", "order_items"}


@pytest.mark.parametrize("sql", [
    "SELECT * FROM chat_messages",
    'SELECT * FROM "chat_messages"',
    "SELECT * FROM public.chat_messages",
    'SELECT * FROM "public"."chat_messages"',
    "SELECT * FROM ONLY chat_messages",
    "TABLE chat_messages",
    "SELECT m.question FROM customers c, chat_messages m",
    "SELECT * FROM customers c JOIN LATERAL (SELECT * FROM chat_messages) m ON true",
    "SELECT (SELECT string_agg(question, ',') FROM chat_messages) FROM customers",
    "SELECT * FROM customers WHERE EXISTS (SELECT 1 FROM chat_messages)",
    "SELECT name FROM customers UNION ALL SELECT question FROM chat_messages",
    "SELECT name FROM customers --\n UNION SELECT question FROM chat_messages",
    "SELECT name FROM customers --\r UNION SELECT question FROM chat_messages",
    # CTE names must not be usable to disguise a real table
    "WITH a AS (SELECT * FROM chat_messages) SELECT * FROM a",
    "WITH a AS (SELECT * FROM chat_messages), chat_messages AS (SELECT 1) SELECT * FROM a",
    "WITH chat_messages AS (SELECT * FROM chat_messages) SELECT * FROM chat_messages",
    "WITH chat_messages AS (SELECT 1) SELECT * FROM public.chat_messages",
    "SELECT * FROM (WITH chat_messages AS (SELECT 1) SELECT 1) s, chat_messages",
    'WITH "Chat_messages" AS (SELECT 1) SELECT * FROM chat_messages',
    # other schemas and system catalogs
    'SELECT email FROM "auth"."users"',
    "SELECT u.email FROM customers c, auth.users u",
    "SELECT * FROM auth.customers",
    "SELECT * FROM pg_stat_activity",
    "SELECT * FROM information_schema.tables",
])
def test_blocks_private_tables(sql):
    with pytest.raises(SQLValidationError):
        validate_sql(sql, TABLES, "postgres")


@pytest.mark.parametrize("sql", [
    "SELECT query_to_xml('SELECT * FROM chat_messages', true, true, '')",
    "SELECT pg_catalog.query_to_xml('SELECT * FROM chat_messages', true, true, '')",
    'SELECT "pg_sleep"(600)',
    "SELECT * FROM customers WHERE pg_sleep(600) IS NULL",
    "SELECT * FROM pg_ls_dir('.')",
    "SELECT pg_read_file('/etc/passwd')",
    "SELECT set_config('transaction_read_only', 'off', true)",
    "WITH a AS (DELETE FROM orders RETURNING *) SELECT * FROM a",
    "SELECT * INTO copied FROM orders",
    "SELECT * FROM orders FOR UPDATE",
    "SELECT /* /* */ 1 */ 1",
    "SELECT E'\\'' FROM customers",
    "SELECT $$x$$ FROM customers",
    "I'm sorry, but I can't help with that.",
])
def test_blocks_dangerous_statements_and_functions(sql):
    with pytest.raises(SQLValidationError):
        validate_sql(sql, TABLES, "postgres")


@pytest.mark.parametrize("sql", [
    "SELECT EXTRACT(MONTH FROM order_date) AS m, COUNT(*) FROM orders GROUP BY 1",
    "SELECT REPLACE(name, 'Customer', 'C') FROM customers",
    "SELECT * FROM customers WHERE name = 'a;b' OR name = 'update'",
    "SELECT * FROM public.orders",
    'SELECT * FROM "orders" AS "O"',
    "SELECT COUNT(*) FROM Orders",
    "SELECT to_char(order_date, 'YYYY-MM') AS month, COUNT(*) FROM orders GROUP BY month",
    "SELECT * FROM orders WHERE order_date >= (SELECT MAX(order_date) FROM orders) - INTERVAL '30 days'",
    "SELECT order_date::date, age(order_date) FROM orders -- recent orders",
    "SELECT d FROM generate_series(DATE '2026-01-01', DATE '2026-02-01', INTERVAL '1 day') AS d",
    "WITH a AS (SELECT * FROM orders), b AS (SELECT * FROM a) SELECT * FROM b JOIN a USING (order_id)",
    "WITH RECURSIVE n AS (SELECT 1 AS i UNION ALL SELECT i + 1 FROM n WHERE i < 5) SELECT * FROM n",
    "WITH a AS (SELECT * FROM orders) SELECT * FROM (SELECT * FROM a) s",
    "SELECT name, RANK() OVER (ORDER BY unit_price DESC) FROM products",
])
def test_allows_legitimate_queries(sql):
    assert validate_sql(sql, TABLES, "postgres") == sql


def test_allows_every_knowledge_base_example():
    for example in yaml.safe_load(settings.QUERY_EXAMPLES_PATH.read_text()):
        validate_sql(example["sql"], TABLES, "sqlite")

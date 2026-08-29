"""Tests for the full RAG -> SQL -> execute -> explain pipeline (backend/src/pipeline.py).

LLM calls (SQL generation, explanation) and embedding calls are mocked - these tests verify the
pipeline's control flow (retrieval -> generation -> validation -> execution -> explanation) and
that unsafe SQL is rejected before it ever touches the real database. SQL execution runs for
real against backend/data/sample.db.
"""
from unittest.mock import MagicMock

import pytest

from src.pipeline import Pipeline
from src.sql_validator import validate_sql, SQLValidationError
from src.sql_executor import execute_sql, SQLExecutionError


KNOWN_TABLES = {"customers", "products", "orders", "order_items"}


def make_pipeline(generated_sql: str, explanation: str = "Here is your answer.") -> Pipeline:
    fake_retriever = MagicMock()
    fake_retriever.build_context_string.return_value = "fake retrieved context"

    fake_generator = MagicMock()
    fake_generator.generate.return_value = generated_sql

    fake_explainer = MagicMock()
    fake_explainer.explain.return_value = explanation

    return Pipeline(retriever=fake_retriever, generator=fake_generator, explainer=fake_explainer)


class TestPipelineHappyPath:
    def test_answers_a_valid_question(self):
        pipeline = make_pipeline(
            "SELECT region, COUNT(*) as n FROM customers GROUP BY region",
            explanation="Each region has an even number of customers.",
        )

        result = pipeline.answer_question("How many customers per region?")

        assert result.error is None
        assert result.sql == "SELECT region, COUNT(*) as n FROM customers GROUP BY region"
        assert len(result.results) == 4  # East, West, North, South
        assert result.explanation == "Each region has an even number of customers."

    def test_joins_across_tables_execute_correctly(self):
        pipeline = make_pipeline(
            """
            SELECT c.region, SUM(oi.quantity * oi.unit_price) AS revenue
            FROM order_items oi
            JOIN orders o ON o.order_id = oi.order_id
            JOIN customers c ON c.customer_id = o.customer_id
            WHERE o.status = 'completed'
            GROUP BY c.region
            """
        )

        result = pipeline.answer_question("What is revenue by region?")

        assert result.error is None
        assert len(result.results) > 0
        assert "revenue" in result.results[0]


class TestPipelineRejectsUnsafeSQL:
    @pytest.mark.parametrize(
        "bad_sql",
        [
            "DROP TABLE customers;",
            "DELETE FROM orders;",
            "UPDATE customers SET region = 'East';",
            "INSERT INTO orders VALUES (1, 2, 3, 4);",
            "SELECT * FROM orders; DROP TABLE orders;",
            "SELECT * FROM nonexistent_table;",
        ],
    )
    def test_rejects_before_execution(self, bad_sql):
        pipeline = make_pipeline(bad_sql)

        result = pipeline.answer_question("try something unsafe")

        assert result.error is not None
        assert "validation" in result.error.lower()
        assert result.results == []

    def test_generation_failure_short_circuits(self):
        fake_retriever = MagicMock()
        fake_retriever.build_context_string.return_value = "context"

        fake_generator = MagicMock()
        from src.sql_generator import SQLGenerationError
        fake_generator.generate.side_effect = SQLGenerationError("model returned nothing")

        fake_explainer = MagicMock()

        pipeline = Pipeline(retriever=fake_retriever, generator=fake_generator, explainer=fake_explainer)
        result = pipeline.answer_question("anything")

        assert result.error is not None
        assert result.sql is None
        fake_explainer.explain.assert_not_called()


class TestSQLValidator:
    def test_accepts_plain_select(self):
        sql = validate_sql("SELECT * FROM customers", KNOWN_TABLES)
        assert sql == "SELECT * FROM customers"

    def test_accepts_with_cte(self):
        sql = "WITH recent AS (SELECT * FROM orders) SELECT * FROM recent"
        assert validate_sql(sql, KNOWN_TABLES) == sql

    @pytest.mark.parametrize("keyword", ["DROP", "DELETE", "UPDATE", "INSERT", "ALTER", "TRUNCATE"])
    def test_rejects_write_and_ddl_keywords(self, keyword):
        with pytest.raises(SQLValidationError):
            validate_sql(f"{keyword} something", KNOWN_TABLES)

    def test_rejects_unknown_table(self):
        with pytest.raises(SQLValidationError):
            validate_sql("SELECT * FROM secret_table", KNOWN_TABLES)

    def test_rejects_multiple_statements(self):
        with pytest.raises(SQLValidationError):
            validate_sql("SELECT 1; SELECT 2;", KNOWN_TABLES)

    def test_rejects_empty(self):
        with pytest.raises(SQLValidationError):
            validate_sql("", KNOWN_TABLES)


class TestSQLExecutor:
    def test_executes_against_real_sample_db(self):
        rows = execute_sql("SELECT COUNT(*) as n FROM customers")
        assert rows == [{"n": 60}]

    def test_raises_clean_error_on_bad_sql(self):
        with pytest.raises(SQLExecutionError):
            execute_sql("SELECT * FROM this_table_does_not_exist")

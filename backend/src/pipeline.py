"""Ties the full RAG -> SQL -> execute -> explain pipeline together for a single question."""
import logging
from dataclasses import dataclass, field

from sqlalchemy import inspect

from src.db import get_engine
from src.retriever import Retriever
from src.schema_introspect import INTERNAL_TABLES
from src.sql_generator import SQLGenerator, SQLGenerationError
from src.sql_validator import validate_sql, SQLValidationError
from src.sql_executor import execute_sql, SQLExecutionError
from src.explainer import Explainer

logger = logging.getLogger("pipeline")


@dataclass
class PipelineResult:
    question: str
    sql: str | None = None
    results: list[dict] = field(default_factory=list)
    explanation: str | None = None
    error: str | None = None


def _known_tables() -> set[str]:
    return set(inspect(get_engine()).get_table_names()) - INTERNAL_TABLES


class Pipeline:
    def __init__(
        self,
        retriever: Retriever | None = None,
        generator: SQLGenerator | None = None,
        explainer: Explainer | None = None,
    ):
        self.retriever = retriever or Retriever()
        self.generator = generator or SQLGenerator()
        self.explainer = explainer or Explainer()

    def answer_question(self, question: str) -> PipelineResult:
        result = PipelineResult(question=question)

        try:
            context = self.retriever.build_context_string(question)
        except Exception as e:
            logger.exception("Retrieval failed")
            result.error = f"Retrieval failed: {e}"
            return result

        try:
            sql = self.generator.generate(question, context)
        except SQLGenerationError as e:
            result.error = f"SQL generation failed: {e}"
            return result

        try:
            validated_sql = validate_sql(sql, _known_tables())
        except SQLValidationError as e:
            logger.warning("Rejected unsafe/invalid SQL: %s | sql=%r", e, sql)
            result.sql = sql
            result.error = f"Generated SQL failed validation: {e}"
            return result

        result.sql = validated_sql

        try:
            rows = execute_sql(validated_sql)
        except SQLExecutionError as e:
            result.error = f"SQL execution failed: {e}"
            return result

        result.results = rows

        try:
            result.explanation = self.explainer.explain(question, rows)
        except Exception as e:
            logger.exception("Explanation generation failed")
            result.explanation = None
            result.error = f"Query succeeded but explanation failed: {e}"

        logger.info("question=%r sql=%r num_results=%d", question, validated_sql, len(rows))
        return result

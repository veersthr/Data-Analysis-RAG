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

    def answer_question(self, question: str, history: list[dict] | None = None) -> PipelineResult:
        """Answer question. history is the conversation's earlier {question, sql} turns."""
        result = PipelineResult(question=question)

        try:
            context = self.retriever.build_context_string(question, history)
        except Exception as e:
            logger.exception("Retrieval failed")
            result.error = f"Retrieval failed: {e}"
            return result

        try:
            sql = self.generator.generate(question, context, history)
        except SQLGenerationError as e:
            result.error = f"SQL generation failed: {e}"
            return result

        rows = self._run(sql, result)
        if rows is None:
            # The model usually fixes its query once it sees the error, so try exactly once more.
            logger.info("Retrying after: %s", result.error)
            try:
                fixed_sql = self.generator.generate(
                    question, context, history, failed_sql=sql, error=result.error
                )
            except SQLGenerationError:
                logger.warning("Retry could not generate SQL; keeping the original error")
                return result
            rows = self._run(fixed_sql, result)
            if rows is None:
                return result

        result.results = rows

        try:
            result.explanation = self.explainer.explain(question, rows, history)
        except Exception as e:
            logger.exception("Explanation generation failed")
            result.explanation = None
            result.error = f"Query succeeded but explanation failed: {e}"

        logger.info("question=%r sql=%r num_results=%d", question, result.sql, len(rows))
        return result

    def _run(self, sql: str, result: PipelineResult) -> list[dict] | None:
        """Validate and execute sql, recording sql/error on result. Returns None on failure."""
        result.sql = sql
        result.error = None
        try:
            result.sql = validate_sql(sql, _known_tables())
            return execute_sql(result.sql)
        except SQLValidationError as e:
            logger.warning("Rejected unsafe/invalid SQL: %s | sql=%r", e, sql)
            result.error = f"Generated SQL failed validation: {e}"
        except SQLExecutionError as e:
            result.error = f"SQL execution failed: {e}"
        return None

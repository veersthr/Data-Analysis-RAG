"""Tests for query retries, conversation memory and per-user rate limits. Groq is mocked."""
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

import app_api
from src.history import format_history
from src.pipeline import Pipeline
from src.rate_limiter import DAY, RateLimiter, RateLimitExceeded
from src.sql_generator import SQLGenerationError

GOOD = "SELECT COUNT(*) AS n FROM customers"
BROKEN = "SELECT no_such_column FROM customers"
PRIVATE = "SELECT question FROM chat_messages"


def make_pipeline(*generated):
    generator = MagicMock()
    generator.generate.side_effect = list(generated)
    explainer = MagicMock()
    explainer.explain.return_value = "answer"
    return Pipeline(retriever=MagicMock(), generator=generator, explainer=explainer)


class TestRetry:
    @pytest.mark.parametrize("first", [BROKEN, PRIVATE])
    def test_second_attempt_sees_the_error_and_succeeds(self, first):
        pipeline = make_pipeline(first, GOOD)
        result = pipeline.answer_question("q")
        assert (result.error, result.sql, result.results) == (None, GOOD, [{"n": 60}])
        retry = pipeline.generator.generate.call_args_list[1].kwargs
        assert retry["failed_sql"] == first and "failed" in retry["error"]

    def test_gives_up_after_one_retry(self):
        pipeline = make_pipeline(BROKEN, BROKEN, GOOD)
        result = pipeline.answer_question("q")
        assert "no_such_column" in result.error
        assert pipeline.generator.generate.call_count == 2

    def test_private_tables_stay_blocked_on_retry(self):
        result = make_pipeline(PRIVATE, PRIVATE).answer_question("q")
        assert "validation" in result.error and result.results == []

    def test_keeps_original_error_if_retry_cannot_generate(self):
        result = make_pipeline(BROKEN, SQLGenerationError("busy")).answer_question("q")
        assert "no_such_column" in result.error

    def test_no_retry_when_first_query_works(self):
        pipeline = make_pipeline(GOOD)
        pipeline.answer_question("q")
        assert pipeline.generator.generate.call_count == 1


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(app_api, "_rate_limiter", RateLimiter(per_minute=100, per_day=100))
    pipeline = make_pipeline(*[GOOD] * 20)
    monkeypatch.setattr(app_api, "_pipeline", pipeline)
    return TestClient(app_api.app), pipeline


def history_given(pipeline):
    return pipeline.generator.generate.call_args_list[-1].args[2]


class TestConversationMemory:
    def test_follow_up_gets_earlier_turns_from_same_chat_only(self, api):
        client, pipeline = api
        session = client.post("/ask", json={"question": "East revenue?"}).json()["session_id"]
        assert history_given(pipeline) == []
        client.post("/ask", json={"question": "and West?", "session_id": session})
        assert history_given(pipeline) == [{"question": "East revenue?", "sql": GOOD}]
        client.post("/ask", json={"question": "new chat"})
        assert history_given(pipeline) == []

    def test_only_last_three_turns_are_kept(self, api):
        client, pipeline = api
        session = None
        for i in range(5):
            session = client.post(
                "/ask", json={"question": f"q{i}", "session_id": session}).json()["session_id"]
        assert [t["question"] for t in history_given(pipeline)] == ["q1", "q2", "q3"]

    def test_format_history(self):
        assert format_history([]) == "" == format_history(None)
        turns = [{"question": "Q1", "sql": "SELECT 1"}]
        assert "SELECT 1" in format_history(turns)
        assert "SELECT 1" not in format_history(turns, include_sql=False)


class TestRateLimit:
    def test_minute_limit_is_per_user_and_expires(self):
        now = [0.0]
        limiter = RateLimiter(per_minute=2, per_day=10, clock=lambda: now[0])
        limiter.check("a"); limiter.check("a")
        with pytest.raises(RateLimitExceeded) as e:
            limiter.check("a")
        assert e.value.retry_after == 60
        limiter.check("b")
        now[0] = 60
        limiter.check("a")

    def test_daily_limit(self):
        now = [0.0]
        limiter = RateLimiter(per_minute=5, per_day=3, clock=lambda: now[0])
        for _ in range(3):
            limiter.check("a"); now[0] += 100
        with pytest.raises(RateLimitExceeded, match="per day"):
            limiter.check("a")
        now[0] = DAY
        limiter.check("a")

    def test_api_returns_429_with_readable_message(self, api, monkeypatch):
        client, pipeline = api
        monkeypatch.setattr(app_api, "_rate_limiter", RateLimiter(per_minute=1, per_day=10))
        assert client.post("/ask", json={"question": "q"}).status_code == 200
        blocked = client.post("/ask", json={"question": "q"})
        assert blocked.status_code == 429
        assert "try again in" in blocked.json()["detail"] and "Retry-After" in blocked.headers
        assert pipeline.generator.generate.call_count == 1

    @pytest.mark.parametrize("question", ["", "x" * 501])
    def test_rejects_empty_and_oversized_questions(self, api, question):
        assert api[0].post("/ask", json={"question": question}).status_code == 422

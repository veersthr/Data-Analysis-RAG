# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

"Ledger": a text-to-SQL chat app. A user asks a question in plain English; the backend writes SQL with an LLM (Groq), runs it read-only, and explains the result.

## Commands

```bash
# Backend (from backend/). The local frontend/.env expects port 8010, not uvicorn's default.
python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app_api:app --port 8010 --reload

# Frontend (from frontend/)
npm install
npm run dev      # http://localhost:5173
npm run build    # type-checks (tsc -b), then builds

# Tests (from the repo root)
backend/.venv/bin/python -m pytest tests
backend/.venv/bin/python -m pytest tests/test_sql_validator.py -k private_tables
backend/.venv/bin/python -m pytest "tests/test_conversation_and_limits.py::TestRetry"

# Regenerate the git-ignored SQLite sample database (from backend/)
.venv/bin/python data/build_sample_db.py
```

There is no linter and there are no frontend tests.

### Before you finish

Before calling a change done, run both from the repo root and make sure they pass:

```bash
backend/.venv/bin/python -m pytest tests
npm --prefix frontend run build
```

Tests never use `backend/.env`: `tests/conftest.py` sets environment variables and builds a temporary SQLite database before any `src` module is imported. LLM calls are mocked. Running the backend locally does use `.env`, which may point at the real Supabase database, so chats created locally are saved there.

## Architecture

`POST /ask` in `backend/app_api.py` checks the rate limit, loads the chat's recent turns, then calls `Pipeline.answer_question` (`src/pipeline.py`):

1. **Retrieve** (`retriever.py`): Groq has no embedding models, so there is no vector store. The LLM sees a one-line-per-entry catalog of tables, glossary terms and example questions and returns ids (`T1, G2, E5`), which are expanded into the prompt. If it returns nothing usable, everything is included. The catalog is cached per process: restart after changing the schema or `backend/knowledge/*.yaml`.
2. **Generate** (`sql_generator.py`) → **validate** (`sql_validator.py`) → **execute** (`sql_executor.py`). If validation or execution fails, the error goes back to the model for exactly one retry, which passes through the same validation.
3. **Explain** (`explainer.py`): turns the rows into plain language.

Each question therefore costs three Groq calls (four with a retry) and roughly 3,000-4,000 tokens. All users share one free-tier Groq quota, so prompt size and extra calls matter.

Pipeline failures are returned as `error` in a 200 response, not as HTTP errors; the frontend renders them in the chat bubble. Rate limiting is the exception (429 with a readable `detail`).

**Follow-up questions:** the last `HISTORY_TURNS` successful `{question, sql}` pairs of the same chat are passed to every LLM step. `history.py` formats them.

**Two databases:** `DB_MODE` selects SQLite or Postgres (Supabase). Business tables and chat tables share that one database. `knowledge/query_examples.yaml` is written in SQLite syntax, and `_DIALECT_NOTES` in `sql_generator.py` tells the model to translate it for Postgres.

**Auth:** the frontend signs in with Supabase Auth and sends the access token; `auth.py` verifies it by calling Supabase. `REQUIRE_AUTH=false` (backend) and `VITE_REQUIRE_AUTH=false` (frontend) must be set together to bypass login locally. The frontend uses Supabase only for auth; all data goes through the backend.

## Secrets

`backend/.env` and `frontend/.env` hold real credentials (Groq key, database URL with password, Supabase keys). Never commit them, and never print their values or paste them into chat. To check the configuration, list only the variable names. Document new settings in `backend/.env.example` with placeholder values.

## Security constraints

The backend connects to Postgres as the database owner, so row-level security does not restrict it, and the same database holds private chats and `auth.users`. LLM-written SQL is therefore untrusted input:

- `sql_validator.py` parses the SQL with sqlglot and allowlists tables and functions. Extend the allowlists when a legitimate query is rejected; don't loosen the check or go back to regex matching. Functions sqlglot doesn't model must be listed in `_EXTRA_ALLOWED_FUNCTIONS`, because Postgres has functions that run SQL passed as text.
- Any new non-business table must be added to `INTERNAL_TABLES` in `schema_introspect.py`. Otherwise it becomes queryable and its sample rows are sent to the LLM.
- `sql_executor.py` also runs Postgres queries in a read-only transaction with a timeout.
- Row-level security is enabled on all public Supabase tables with no policies, which blocks access through the public anon key. `data/migrate_to_postgres.py` drops and recreates the business tables, so re-enable it after running that script. Enable it on new tables too.

## Other gotchas

- `gpt-oss` models can spend their whole token limit on reasoning and return an empty reply. The retriever sets `reasoning_effort="low"` for them to avoid this.
- SQLAlchemy is pinned below 2.1 because 2.1 changed the default Postgres driver to one that isn't installed.
- The question length limit is defined twice: `QUESTION_MAX_LEN` in `app_api.py` and `maxLength` in `MessageInput.tsx`.
- `rate_limiter.py` keeps its counts in memory, so it assumes a single backend process.

## Deployment

**Don't push to `main`, merge into it, or run deploy-related commands without asking the user first.** Approval for one push doesn't cover later ones.

Pushing to `main` deploys to production automatically: the backend to Render (Docker, root `backend/`) and the frontend to Vercel (root `frontend/`). Environment variables set in the Render dashboard override the defaults in `config.py`.

## Shipping config

Read by the `/ship-feature` command.

- Base branch: `main`
- Test command: `backend/.venv/bin/python -m pytest tests`
- Build command: `npm --prefix frontend run build`

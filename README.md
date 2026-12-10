# Data Analysis RAG

Ask questions about your data in plain English and get back a correct SQL query, the real
results, and a plain-language explanation — powered by a free, open-source RAG (Retrieval-
Augmented Generation) pipeline running entirely on free-tier tools.

> *"Why did revenue drop in the East region last month?"* → correct SQL → real results →
> a clear written answer.

## How it works

1. **Retrieve** relevant context for the question (table schemas, business-term definitions,
   past example questions) by having an LLM pick the relevant entries from a compact catalog
2. **Generate** a SQL query with an LLM, grounded in that retrieved context
3. **Validate** the SQL in code — read-only, single statement, known tables only
4. **Execute** it against the real database
5. **Explain** the results back in plain language

If the SQL is rejected, the LLM sees the error and gets one more try. Follow-up questions ("what
about the West region?") use the last few questions and queries from the same chat.

## Tech stack

| Layer | Tool |
|---|---|
| LLM inference (retrieval, SQL generation, explanation) | [Groq](https://console.groq.com) (free tier) |
| Database | SQLite (local dev) / Postgres (production, e.g. [Supabase](https://supabase.com)) |
| Backend | FastAPI |
| Frontend | React + Vite + Tailwind CSS (custom-built, no Streamlit/Gradio) |
| Deployment | Render (backend) + Vercel (frontend) |

Everything runs on $0 — free APIs and free hosting tiers only.

## Project structure

```
backend/
  app_api.py              FastAPI app: /ask, /sessions endpoints
  data/                    sample SQLite data + Postgres migration script
  knowledge/               glossary.yaml, query_examples.yaml (RAG knowledge base)
  src/
    config.py              environment/settings
    db.py                  SQLite <-> Postgres switch
    schema_introspect.py    reads DB schema into RAG chunks
    retriever.py            Groq-powered context selection
    sql_generator.py        Groq-powered NL -> SQL
    sql_validator.py        read-only SQL safety checks
    sql_executor.py         runs validated SQL
    explainer.py            Groq-powered plain-language explanation
    history.py              formats earlier turns for follow-up questions
    rate_limiter.py         per-user question limits
    chat_store.py           chat session/message persistence
    pipeline.py             ties it all together
frontend/
  src/
    App.tsx                 top-level state + layout
    components/             Sidebar, ChatWindow, MessageBubble, SqlViewer, ResultsTable, MessageInput
tests/
  test_pipeline.py          pipeline + SQL-safety tests
```

## Running locally

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in GROQ_API_KEY
uvicorn app_api:app --reload
```

Backend runs at `http://localhost:8000` (or whatever port you choose).

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend runs at `http://localhost:5173`. Make sure `frontend/.env` points
`VITE_API_BASE_URL` at your backend URL.

### Tests

```bash
cd backend && source .venv/bin/activate
cd .. && python -m pytest tests/
```

## Switching to Postgres (production)

1. Create a free Postgres project on [Supabase](https://supabase.com) or [Neon](https://neon.tech)
2. Set in `backend/.env`:
   ```
   DB_MODE=postgres
   DATABASE_URL=postgresql://...
   ```
3. Migrate the sample data: `python -m data.migrate_to_postgres`
4. Restart the backend (schema and knowledge files are read once per process)

## Deployment

- **Backend** → [Render](https://render.com): Docker web service, root directory `backend`,
  set `GROQ_API_KEY`, `DATABASE_URL`, `DB_MODE=postgres` as environment variables
- **Frontend** → [Vercel](https://vercel.com): root directory
  `frontend`, set `VITE_API_BASE_URL` to your deployed backend URL

Config files (`backend/render.yaml`, `frontend/vercel.json`) are
already set up for both.

## Safety

This is a read-only analytics tool, enforced in code and not just via prompting:

- `sql_validator.py` parses the SQL and accepts only a single `SELECT`/`WITH...SELECT` that uses
  known business tables and approved functions. Chat history, logins and system tables are
  unreachable, however the query is written.
- `sql_executor.py` runs queries on Postgres in a read-only transaction with a 10-second timeout.
- Each user can ask 3 questions a minute and 30 a day by default, to protect the shared Groq
  quota. Change this with `RATE_LIMIT_PER_MINUTE` and `RATE_LIMIT_PER_DAY`.

# Data Analysis RAG

Ask questions about your data in plain English and get back a correct SQL query, the real
results, and a plain-language explanation — powered by a free, open-source RAG (Retrieval-
Augmented Generation) pipeline running entirely on free-tier tools.

> *"Why did revenue drop in the East region last month?"* → correct SQL → real results →
> a clear written answer.

## How it works

1. **Retrieve** relevant context for the question (table schemas, business-term definitions,
   past example questions) using semantic search over embeddings
2. **Generate** a SQL query with an LLM, grounded in that retrieved context
3. **Validate** the SQL in code — read-only, single statement, known tables only
4. **Execute** it against the real database
5. **Explain** the results back in plain language

## Tech stack

| Layer | Tool |
|---|---|
| LLM inference (SQL generation + explanation) | [Groq](https://console.groq.com) (free tier) |
| Embeddings | [Hugging Face Inference API](https://huggingface.co/settings/tokens) (free tier) |
| Vector store | ChromaDB (local dev) / Postgres + pgvector (production) |
| Database | SQLite (local dev) / Postgres (production, e.g. [Supabase](https://supabase.com)) |
| Backend | FastAPI |
| Frontend | React + Vite + Tailwind CSS (custom-built, no Streamlit/Gradio) |
| Deployment | Render (backend) + Vercel/Netlify (frontend) |

Everything runs on $0 — free APIs and free hosting tiers only.

## Project structure

```
backend/
  app_api.py              FastAPI app: /ask, /sessions endpoints
  data/                    sample SQLite data + Postgres migration script
  knowledge/               glossary.yaml, query_examples.yaml (RAG knowledge base)
  src/
    config.py              environment/settings
    db.py                  SQLite <-> Postgres switch, pgvector helpers
    schema_introspect.py    reads DB schema into RAG chunks
    embed_client.py         Hugging Face embeddings (cached, retried)
    embed_and_index.py      indexes schema/glossary/examples into the vector store
    retriever.py            RAG retrieval (Chroma or pgvector)
    sql_generator.py        Groq-powered NL -> SQL
    sql_validator.py        read-only SQL safety checks
    sql_executor.py         runs validated SQL
    explainer.py            Groq-powered plain-language explanation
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
cp .env.example .env   # then fill in GROQ_API_KEY and HF_TOKEN
python -m src.embed_and_index    # index schema/glossary/examples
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

## Switching to Postgres + pgvector (production)

1. Create a free Postgres project on [Supabase](https://supabase.com) or [Neon](https://neon.tech)
2. Set in `backend/.env`:
   ```
   DB_MODE=postgres
   DATABASE_URL=postgresql://...
   ```
3. Migrate the sample data: `python -m data.migrate_to_postgres`
4. Re-index: `python -m src.embed_and_index`

## Deployment

- **Backend** → [Render](https://render.com): Docker web service, root directory `backend`,
  set `GROQ_API_KEY`, `HF_TOKEN`, `DATABASE_URL`, `DB_MODE=postgres` as environment variables
- **Frontend** → [Vercel](https://vercel.com) or [Netlify](https://netlify.com): root directory
  `frontend`, set `VITE_API_BASE_URL` to your deployed backend URL

Config files (`backend/render.yaml`, `frontend/vercel.json`, `frontend/netlify.toml`) are
already set up for both.

## Safety

This is a read-only analytics tool. `sql_validator.py` enforces this in code (not just via
prompting): it rejects anything that isn't a single `SELECT`/`WITH...SELECT` statement, rejects
write/DDL keywords (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `TRUNCATE`, ...), and rejects
references to any table outside the known schema.

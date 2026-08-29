# Project Summary: Data Analytics RAG (Text-to-SQL Assistant)

## What we were trying to do

Build a tool where you can type a plain-English question like *"Why did revenue drop in the
East region last month?"* and it:

1. Figures out which tables/columns/business terms are relevant to your question
2. Writes the correct SQL query for you
3. Runs that SQL on the real database
4. Explains the result back to you in plain language (not just raw numbers)

And it had to run on **$0 budget** — only free tools and free-tier hosting, no paid APIs.

## How we achieved it

The core idea is called **RAG (Retrieval-Augmented Generation)**: instead of asking an AI to
guess your database schema and business rules from nothing, we first *retrieve* the relevant
pieces of context (which tables exist, what "revenue" means to your business, examples of past
good questions/SQL pairs) and hand that context to the AI along with your question. This makes
the AI's SQL much more accurate and grounded in reality, instead of hallucinating table names.

The free tools we used:

| Job | Tool | Why |
|---|---|---|
| Writing SQL & explaining results | **Groq** (free API) | Fast, free access to a large language model |
| Turning text into searchable "meaning" (embeddings) | **Hugging Face** (free API) | Free embedding model, no local setup needed |
| Storing those embeddings for fast search | **ChromaDB** (local) → **Postgres+pgvector** (production) | Free, no server needed locally; free hosted DB for production |
| Running the actual database | **SQLite** (local) → **Postgres** (production) | Free, simple locally; free hosted option for production |
| Backend server | **FastAPI** | Lightweight Python web framework |
| Frontend | **Custom React + Tailwind app** (not Streamlit/Gradio) | So it looks like a real product, not an AI demo |

## The steps we followed, in order

We built this piece by piece, testing each part before moving to the next, so problems were
caught early rather than all at once at the end.

1. **Set up the basics** — environment variable files (`.env`) to hold secret API keys safely,
   and a `requirements.txt` listing every Python package needed.

2. **Created fake sample data** — a small SQLite database with customers, products, orders, and
   order line-items, including a deliberate dip in East-region orders in the last 30 days, so we
   had a realistic story to test the "why did revenue drop" question against.

3. **Wrote down business knowledge** — a glossary (e.g. "revenue means completed orders only,
   excluding cancelled/refunded ones") and 15 example question → correct SQL pairs, so the AI
   has real examples to learn the right style from.

4. **Built the schema reader** — code that looks at the database and automatically writes a
   plain-English description of each table (its columns, types, sample rows, relationships).

5. **Built the embedding client** — a wrapper around Hugging Face's free API that turns text into
   numbers ("embeddings") the computer can compare for similarity, with retry logic for slow
   cold-starts and a local cache so we never pay to re-embed the same thing twice.

6. **Indexed everything** — took the schema descriptions, glossary, and example questions, turned
   them all into embeddings, and stored them in ChromaDB (a local, free vector database) so they
   can be searched by meaning, not just exact keyword match.

7. **Built the retriever** — given a new question, embed it and search the three collections
   above for the most relevant matches, then bundle that into a context block.

8. **Built SQL generation** — send the question + retrieved context to Groq's AI model with clear
   instructions ("only write SELECT, use this schema, follow these examples"), and extract the
   clean SQL from its response.

9. **Built safety checks (critical step)** — before running *any* AI-generated SQL, we check it
   in code (not just by asking the AI nicely) to make sure it's a single, read-only `SELECT`
   statement that only touches tables we actually know about. This blocks accidental or malicious
   `DROP`/`DELETE`/`UPDATE` commands even if the AI ever produced one.

10. **Built SQL execution** — actually run the validated query against the database and get back
    real rows, with clean error handling if something goes wrong.

11. **Built the explainer** — send the question + real results back to Groq and get a short,
    plain-language summary a non-technical person can understand.

12. **Tied it all together (the pipeline)** — one function that runs steps 7-11 in order:
    retrieve → generate SQL → validate → execute → explain, and returns everything in one package.

13. **Exposed it as an API** — a single web endpoint (`POST /ask`) using FastAPI, so any frontend
    (or other tool) can just send a question and get back `{sql, results, explanation}`.

14. **Built a custom frontend** — a chat-style web app (not a generic AI-demo look) with its own
    color palette (warm copper/stone, not the default purple-blue "AI" gradient), custom fonts, a
    typing indicator while it thinks, a collapsible "view SQL" section (answer first, technical
    detail second), and example questions to click on first load.

15. **Added the production database swap** — the local setup uses SQLite + ChromaDB because
    they're simple to develop against, but free hosting typically wipes local files on every
    restart. So we also built a Postgres + pgvector path (used only in production) that stores
    both the actual data and the searchable embeddings in one free, permanent hosted database
    (Supabase or Neon).

16. **Packaged for deployment** — a Dockerfile for the backend, and deploy configs for free
    hosts (Render for the backend, Vercel/Netlify for the frontend).

17. **Wrote automated tests** — 22 tests that check the full pipeline works correctly and, just
    as importantly, that dangerous SQL (`DROP TABLE`, etc.) actually gets rejected before it can
    touch the database.

18. **Tested it for real** — once real Groq and Hugging Face API keys were added, we ran the
    whole thing live: indexed the real data, asked "Why did revenue drop in the East region last
    month?" through the actual running backend and frontend, and got back a correct, well-reasoned
    answer with the SQL and data to back it up.

## Where things stand now

- The backend and frontend both run locally and have been verified working end-to-end with real
  AI calls.
- The Postgres/pgvector production path is written and code-reviewed, but not yet tested against
  a real hosted database — that's the next step before deploying live (a free Supabase project
  connection string needs to be added to `DATABASE_URL`).
- Deployment to Render (backend) and Vercel/Netlify (frontend) hasn't happened yet — the config
  files are ready, but actually pushing it live is a manual step for you to do (or ask for help
  with) when ready.

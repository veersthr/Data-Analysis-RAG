"""Centralized app configuration, loaded once from environment variables / .env."""
from pathlib import Path
from dotenv import load_dotenv
import os

BACKEND_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_ROOT / ".env")


class Settings:
    # Groq (LLM inference)
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL: str = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")

    # Database
    DB_MODE: str = os.getenv("DB_MODE", "sqlite")  # "sqlite" or "postgres"
    # A relative DB_PATH (e.g. "./data/sample.db") is resolved against BACKEND_ROOT, not the
    # process's cwd, so it works the same whether run from backend/ or elsewhere (e.g. pytest
    # from the project root).
    _raw_db_path = os.getenv("DB_PATH", str(BACKEND_ROOT / "data" / "sample.db"))
    DB_PATH: str = str((BACKEND_ROOT / _raw_db_path).resolve()) if not os.path.isabs(_raw_db_path) else _raw_db_path
    DATABASE_URL: str = os.getenv("DATABASE_URL", "")

    # Knowledge sources
    GLOSSARY_PATH: Path = BACKEND_ROOT / "knowledge" / "glossary.yaml"
    QUERY_EXAMPLES_PATH: Path = BACKEND_ROOT / "knowledge" / "query_examples.yaml"

    # Retrieval (max entries per category passed to SQL generation)
    TOP_K_SCHEMA: int = 4
    TOP_K_GLOSSARY: int = 4
    TOP_K_EXAMPLES: int = 3

    # Conversation memory: earlier question/SQL pairs given to the LLM for follow-up questions
    HISTORY_TURNS: int = 3

    # Per-user limits on /ask
    RATE_LIMIT_PER_MINUTE: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "3"))
    RATE_LIMIT_PER_DAY: int = int(os.getenv("RATE_LIMIT_PER_DAY", "30"))

    # Auth (Supabase Auth) - the anon key is the public-safe key, same one used in the
    # frontend. Verifying tokens against Supabase's own /auth/v1/user endpoint means we never
    # need to know Supabase's JWT signing scheme/secret ourselves.
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
    SUPABASE_ANON_KEY: str = os.getenv("SUPABASE_ANON_KEY", "")
    # Dev-only bypass: when false, every request is treated as a fixed local dev user instead
    # of requiring a real Supabase login. The auth code path stays intact - flip this back to
    # true (the default) to re-enable the real login requirement.
    REQUIRE_AUTH: bool = os.getenv("REQUIRE_AUTH", "true").lower() == "true"


settings = Settings()

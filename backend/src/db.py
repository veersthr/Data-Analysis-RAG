"""Database connection layer. Switches between SQLite (dev) and Postgres (prod) on DB_MODE."""
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from src.config import settings

_engine: Engine | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is not None:
        return _engine

    if settings.DB_MODE == "sqlite":
        _engine = create_engine(f"sqlite:///{settings.DB_PATH}")
    elif settings.DB_MODE == "postgres":
        if not settings.DATABASE_URL:
            raise RuntimeError("DB_MODE=postgres requires DATABASE_URL to be set")
        _engine = create_engine(settings.DATABASE_URL)
    else:
        raise ValueError(f"Unknown DB_MODE: {settings.DB_MODE!r}")

    return _engine

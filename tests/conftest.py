"""Test setup: never touch the real database, Groq account, or login settings in backend/.env.

Environment variables take priority over .env, so this must run before any src module is imported.
"""
import os
import sys
import tempfile
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

_tmp_dir = tempfile.TemporaryDirectory()
_db_path = Path(_tmp_dir.name) / "test.db"

os.environ.update(
    DB_MODE="sqlite",
    DB_PATH=str(_db_path),
    GROQ_API_KEY="test-key",
    REQUIRE_AUTH="false",
)

from data import build_sample_db  # noqa: E402

build_sample_db.DB_PATH = _db_path
build_sample_db.build()

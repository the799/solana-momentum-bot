"""Smoke tests."""

import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.settings import Settings
from database import sqlite_db
from database.models import TokenRecord
from ai_generator.generator import generate_concept, generate_batch
from metadata.ipfs import validate_metadata, build_metadata


def test_settings():
    s = Settings(DATABASE_PATH=":memory:")
    assert s.REAL_TRANSACTIONS_ENABLED is False


def test_db_init_and_token():
    tmp = tempfile.mktemp(suffix=".db")
    sqlite_db.set_db_path(tmp)
    sqlite_db.init_db()
    tok = TokenRecord(name="Test", symbol="TST", description="desc")
    tid = sqlite_db.add_token(tok)
    assert tid > 0
    assert len(sqlite_db.list_tokens()) == 1
    os.remove(tmp)
    sqlite_db.set_db_path("")


def test_ai_generate():
    c = generate_concept()
    assert c["name"] and c["symbol"]
    assert len(generate_batch(3)) == 3


def test_metadata_validate():
    meta = build_metadata("A", "A", "d", "https://x")
    assert validate_metadata(meta) == []
"""SQLite persistence for the launcher."""

import sqlite3
import os
from contextlib import contextmanager
from config.settings import settings

_DB_PATH = None


def set_db_path(path: str):
    global _DB_PATH
    _DB_PATH = path


def get_db_path() -> str:
    return _DB_PATH or settings.DATABASE_PATH


@contextmanager
def connect():
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    os.makedirs(os.path.dirname(get_db_path()) or ".", exist_ok=True)
    with connect() as conn:
        c = conn.cursor()
        c.execute("""CREATE TABLE IF NOT EXISTS tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT, symbol TEXT, description TEXT, image_path TEXT,
            metadata_uri TEXT, mint_address TEXT, creator_wallet TEXT,
            created_at TEXT, status TEXT, launch_signature TEXT, error TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS launches (
            id INTEGER PRIMARY KEY AUTOINCREMENT, token_id INTEGER,
            mint_address TEXT, signature TEXT, sol_spent REAL, status TEXT,
            created_at TEXT, confirmed_at TEXT, error TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS wallets (
            id INTEGER PRIMARY KEY AUTOINCREMENT, label TEXT, public_key TEXT,
            encrypted_private_key TEXT, is_default INTEGER, created_at TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, wallet_public_key TEXT,
            signature TEXT, kind TEXT, amount_sol REAL, status TEXT, created_at TEXT)""")


def add_token(tok) -> int:
    with connect() as conn:
        c = conn.cursor()
        c.execute(
            "INSERT INTO tokens (name,symbol,description,image_path,metadata_uri,mint_address,creator_wallet,created_at,status,launch_signature,error) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (tok.name, tok.symbol, tok.description, tok.image_path, tok.metadata_uri,
             tok.mint_address, tok.creator_wallet, tok.created_at.isoformat(),
             tok.status, tok.launch_signature, tok.error))
        return c.lastrowid


def list_tokens():
    with connect() as conn:
        rows = conn.execute("SELECT * FROM tokens ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]


def update_token_status(tok_id, status, mint=None, sig=None, error=None):
    with connect() as conn:
        conn.execute(
            "UPDATE tokens SET status=?, mint_address=COALESCE(?,mint_address), launch_signature=COALESCE(?,launch_signature), error=COALESCE(?,error) WHERE id=?",
            (status, mint, sig, error, tok_id))


def add_launch(rec) -> int:
    with connect() as conn:
        c = conn.cursor()
        c.execute(
            "INSERT INTO launches (token_id,mint_address,signature,sol_spent,status,created_at,confirmed_at,error) VALUES (?,?,?,?,?,?,?,?)",
            (rec.token_id, rec.mint_address, rec.signature, rec.sol_spent, rec.status,
             rec.created_at.isoformat(), rec.confirmed_at.isoformat() if rec.confirmed_at else None, rec.error))
        return c.lastrowid


def list_launches():
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM launches ORDER BY id DESC").fetchall()]


def add_wallet(w) -> int:
    with connect() as conn:
        c = conn.cursor()
        c.execute(
            "INSERT INTO wallets (label,public_key,encrypted_private_key,is_default,created_at) VALUES (?,?,?,?,?)",
            (w.label, w.public_key, w.encrypted_private_key, int(w.is_default), w.created_at.isoformat()))
        return c.lastrowid


def list_wallets():
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM wallets ORDER BY id DESC").fetchall()]
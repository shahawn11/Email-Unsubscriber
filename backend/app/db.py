"""Minimal encrypted token store.

For the public-SaaS build this will grow (per-user rows keyed to your real
auth provider, key rotation, Postgres). For now: one row per connected
mailbox, OAuth token JSON encrypted at rest with Fernet.
"""
import base64
import hashlib
import json
import sqlite3
import time
from contextlib import contextmanager

from cryptography.fernet import Fernet

from .config import get_settings


def _fernet() -> Fernet:
    s = get_settings()
    key = s.fernet_key
    if not key:
        # Dev fallback: derive a stable key from the session secret.
        digest = hashlib.sha256(s.session_secret.encode()).digest()
        key = base64.urlsafe_b64encode(digest).decode()
    return Fernet(key)


@contextmanager
def _conn():
    s = get_settings()
    conn = sqlite3.connect(s.db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with _conn() as c:
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                provider TEXT NOT NULL,
                token_blob BLOB NOT NULL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )
            """
        )


def save_account(email: str, provider: str, token: dict) -> int:
    blob = _fernet().encrypt(json.dumps(token).encode())
    now = time.time()
    with _conn() as c:
        cur = c.execute(
            """
            INSERT INTO accounts (email, provider, token_blob, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(email) DO UPDATE SET
                token_blob=excluded.token_blob,
                provider=excluded.provider,
                updated_at=excluded.updated_at
            """,
            (email, provider, blob, now, now),
        )
        if cur.lastrowid:
            return cur.lastrowid
        row = c.execute("SELECT id FROM accounts WHERE email=?", (email,)).fetchone()
        return int(row["id"])


def get_account(account_id: int) -> dict | None:
    with _conn() as c:
        row = c.execute("SELECT * FROM accounts WHERE id=?", (account_id,)).fetchone()
    if not row:
        return None
    token = json.loads(_fernet().decrypt(row["token_blob"]).decode())
    return {"id": row["id"], "email": row["email"], "provider": row["provider"], "token": token}


def update_token(account_id: int, token: dict) -> None:
    blob = _fernet().encrypt(json.dumps(token).encode())
    with _conn() as c:
        c.execute(
            "UPDATE accounts SET token_blob=?, updated_at=? WHERE id=?",
            (blob, time.time(), account_id),
        )

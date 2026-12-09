"""SQLite tenant registry & billing event store for Sahaab Control Plane."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone


def init_db(db_path: str) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tenants (
                slug TEXT PRIMARY KEY,
                studio_name TEXT NOT NULL,
                owner_name TEXT NOT NULL,
                owner_email TEXT NOT NULL,
                plan_code TEXT NOT NULL,
                subscription_status TEXT NOT NULL DEFAULT 'trialing',
                provisioning_status TEXT NOT NULL DEFAULT 'provisioning',
                provisioning_error TEXT NOT NULL DEFAULT '',
                language TEXT NOT NULL DEFAULT 'en',
                max_users INTEGER NOT NULL DEFAULT 5,
                max_projects INTEGER NOT NULL DEFAULT 25,
                trial_ends_on TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        # Ensure columns exist on upgraded SQLite DBs
        cols = {row[1] for row in conn.execute("PRAGMA table_info(tenants)").fetchall()}
        if "provisioning_status" not in cols:
            conn.execute("ALTER TABLE tenants ADD COLUMN provisioning_status TEXT NOT NULL DEFAULT 'ready'")
        if "provisioning_error" not in cols:
            conn.execute("ALTER TABLE tenants ADD COLUMN provisioning_error TEXT NOT NULL DEFAULT ''")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS webhook_events (
                event_id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                tenant_slug TEXT,
                received_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


@contextmanager
def get_conn(db_path: str):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def trial_end_iso(days: int = 14) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).date().isoformat()

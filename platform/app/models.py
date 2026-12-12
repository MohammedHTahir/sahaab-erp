"""SQLite tenant registry, contact inquiries & billing event store for Sahaab Control Plane."""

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
                billing_cycle TEXT NOT NULL DEFAULT 'month',
                billing_provider TEXT NOT NULL DEFAULT 'whop',
                subscription_status TEXT NOT NULL DEFAULT 'trialing',
                paddle_customer_id TEXT NOT NULL DEFAULT '',
                paddle_subscription_id TEXT NOT NULL DEFAULT '',
                whop_user_id TEXT NOT NULL DEFAULT '',
                whop_membership_id TEXT NOT NULL DEFAULT '',
                current_period_end TEXT NOT NULL DEFAULT '',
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
        # Idempotent schema migrations for existing SQLite databases
        cols = {row[1] for row in conn.execute("PRAGMA table_info(tenants)").fetchall()}
        migrations = {
            "provisioning_status": "ALTER TABLE tenants ADD COLUMN provisioning_status TEXT NOT NULL DEFAULT 'ready'",
            "provisioning_error": "ALTER TABLE tenants ADD COLUMN provisioning_error TEXT NOT NULL DEFAULT ''",
            "billing_cycle": "ALTER TABLE tenants ADD COLUMN billing_cycle TEXT NOT NULL DEFAULT 'month'",
            "billing_provider": "ALTER TABLE tenants ADD COLUMN billing_provider TEXT NOT NULL DEFAULT 'whop'",
            "paddle_customer_id": "ALTER TABLE tenants ADD COLUMN paddle_customer_id TEXT NOT NULL DEFAULT ''",
            "paddle_subscription_id": "ALTER TABLE tenants ADD COLUMN paddle_subscription_id TEXT NOT NULL DEFAULT ''",
            "whop_user_id": "ALTER TABLE tenants ADD COLUMN whop_user_id TEXT NOT NULL DEFAULT ''",
            "whop_membership_id": "ALTER TABLE tenants ADD COLUMN whop_membership_id TEXT NOT NULL DEFAULT ''",
            "current_period_end": "ALTER TABLE tenants ADD COLUMN current_period_end TEXT NOT NULL DEFAULT ''",
        }
        for col, ddl in migrations.items():
            if col not in cols:
                conn.execute(ddl)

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

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS contact_inquiries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                company TEXT NOT NULL DEFAULT '',
                message TEXT NOT NULL,
                language TEXT NOT NULL DEFAULT 'en',
                email_sent INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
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

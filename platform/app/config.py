"""Environment-driven configuration for Sahaab Control Plane (zero hardcoded secrets)."""

from __future__ import annotations

import os
from dataclasses import dataclass

PLANS: dict[str, dict] = {
    "starter": {"code": "starter", "name": "Starter Studio", "price_usd": 49, "max_users": 5, "max_projects": 25},
    "workshop": {"code": "workshop", "name": "Design Workshop", "price_usd": 129, "max_users": 20, "max_projects": 250},
    "atelier": {"code": "atelier", "name": "Enterprise Atelier", "price_usd": 299, "max_users": 100, "max_projects": 2000},
}

RESERVED_SLUGS = {
    "www", "api", "app", "admin", "mail", "smtp", "cad", "status", "billing", "support", "docs", "sahaab", "root"
}


@dataclass
class Settings:
    base_domain: str = os.getenv("SAHAAB_BASE_DOMAIN", "sahaab.app")
    db_path: str = os.getenv("SAHAAB_CP_DB", "/tmp/sahaab-control-plane.sqlite3")
    bench_dir: str = os.getenv("SAHAAB_BENCH_DIR", "/home/frappe/sahaab-bench")
    db_root_username: str = os.getenv("MARIADB_ROOT_USER", "root")
    db_root_password: str = os.getenv("MARIADB_ROOT_PASSWORD", "")
    paddle_webhook_secret: str = os.getenv("PADDLE_WEBHOOK_SECRET", "")
    dry_run_provisioning: bool = os.getenv("SAHAAB_DRY_RUN", "1") == "1"


def get_settings() -> Settings:
    return Settings(
        base_domain=os.getenv("SAHAAB_BASE_DOMAIN", "sahaab.app"),
        db_path=os.getenv("SAHAAB_CP_DB", "/tmp/sahaab-control-plane.sqlite3"),
        bench_dir=os.getenv("SAHAAB_BENCH_DIR", "/home/frappe/sahaab-bench"),
        db_root_username=os.getenv("MARIADB_ROOT_USER", "root"),
        db_root_password=os.getenv("MARIADB_ROOT_PASSWORD", ""),
        paddle_webhook_secret=os.getenv("PADDLE_WEBHOOK_SECRET", ""),
        dry_run_provisioning=os.getenv("SAHAAB_DRY_RUN", "1") == "1",
    )

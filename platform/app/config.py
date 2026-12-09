"""Environment-driven configuration for Sahaab Control Plane (zero hardcoded secrets)."""

from __future__ import annotations

import os
from dataclasses import dataclass

# Default public Paddle Sandbox Price IDs (override with Live Price IDs via env when going live)
DEFAULT_SANDBOX_PRICE_IDS: dict[str, str] = {
    "starter": "pri_01m9d0w7e3t3w5nbmdjmnztxwt",
    "workshop": "pri_01m9d0w7p87vef1aw5dm6m8bep",
    "atelier": "pri_01m9d0w7yq3t05dnwvvv60f3ss",
}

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
    paddle_env: str = os.getenv("PADDLE_ENV", "sandbox")
    paddle_client_token: str = os.getenv("PADDLE_CLIENT_TOKEN", "")
    paddle_webhook_secret: str = os.getenv("PADDLE_WEBHOOK_SECRET", "")
    paddle_price_id_starter: str = os.getenv("PADDLE_PRICE_ID_STARTER", DEFAULT_SANDBOX_PRICE_IDS["starter"])
    paddle_price_id_workshop: str = os.getenv("PADDLE_PRICE_ID_WORKSHOP", DEFAULT_SANDBOX_PRICE_IDS["workshop"])
    paddle_price_id_atelier: str = os.getenv("PADDLE_PRICE_ID_ATELIER", DEFAULT_SANDBOX_PRICE_IDS["atelier"])
    dry_run_provisioning: bool = os.getenv("SAHAAB_DRY_RUN", "1") == "1"

    def price_id_for(self, plan_code: str) -> str:
        mapping = {
            "starter": self.paddle_price_id_starter,
            "workshop": self.paddle_price_id_workshop,
            "atelier": self.paddle_price_id_atelier,
        }
        return mapping.get(plan_code, self.paddle_price_id_workshop)


def get_settings() -> Settings:
    return Settings(
        base_domain=os.getenv("SAHAAB_BASE_DOMAIN", "sahaab.app"),
        db_path=os.getenv("SAHAAB_CP_DB", "/tmp/sahaab-control-plane.sqlite3"),
        bench_dir=os.getenv("SAHAAB_BENCH_DIR", "/home/frappe/sahaab-bench"),
        db_root_username=os.getenv("MARIADB_ROOT_USER", "root"),
        db_root_password=os.getenv("MARIADB_ROOT_PASSWORD", ""),
        paddle_env=(os.getenv("PADDLE_ENV", "sandbox") or "sandbox").strip().lower(),
        paddle_client_token=os.getenv("PADDLE_CLIENT_TOKEN", "").strip(),
        paddle_webhook_secret=os.getenv("PADDLE_WEBHOOK_SECRET", "").strip(),
        paddle_price_id_starter=os.getenv("PADDLE_PRICE_ID_STARTER", DEFAULT_SANDBOX_PRICE_IDS["starter"]).strip(),
        paddle_price_id_workshop=os.getenv("PADDLE_PRICE_ID_WORKSHOP", DEFAULT_SANDBOX_PRICE_IDS["workshop"]).strip(),
        paddle_price_id_atelier=os.getenv("PADDLE_PRICE_ID_ATELIER", DEFAULT_SANDBOX_PRICE_IDS["atelier"]).strip(),
        dry_run_provisioning=os.getenv("SAHAAB_DRY_RUN", "1") == "1",
    )

"""Environment-driven configuration for Sahaab Control Plane (zero hardcoded secrets)."""

from __future__ import annotations

import os
from dataclasses import dataclass

# Public Paddle Sandbox Price IDs (used automatically when PADDLE_ENV=sandbox)
DEFAULT_SANDBOX_PRICE_IDS: dict[str, str] = {
    "starter": "pri_01m9d0w7e3t3w5nbmdjmnztxwt",
    "workshop": "pri_01m9d0w7p87vef1aw5dm6m8bep",
    "atelier": "pri_01m9d0w7yq3t05dnwvvv60f3ss",
}

DEFAULT_SANDBOX_ANNUAL_PRICE_IDS: dict[str, str] = {
    "starter": "pri_01m9gxxh12qx7h9xwt3ajdjz1t",
    "workshop": "pri_01m9gxxh9pjzspdf9gtfy7jdak",
    "atelier": "pri_01m9gxxj2z2sf1ym56b9ptfc5k",
}

# Public Paddle Live Price IDs (used automatically when PADDLE_ENV=live)
DEFAULT_LIVE_PRICE_IDS: dict[str, str] = {
    "starter": "pri_01m9gydty140bqq0bjzwxnmr1q",
    "workshop": "pri_01m9gyfkc8xtxzcykjykxjrmzw",
    "atelier": "pri_01m9gyhhmeq829dxea0wv66j2j",
}

DEFAULT_LIVE_ANNUAL_PRICE_IDS: dict[str, str] = {
    "starter": "pri_01m9gyeatf65r6ycbcxyt6wtmh",
    "workshop": "pri_01m9gyg3yhsep9hjpk9kmcv828",
    "atelier": "pri_01m9gyj51811npsfsvja8ka500",
}

PLANS: dict[str, dict] = {
    "starter": {
        "code": "starter",
        "name": "Starter Studio",
        "price_usd": 49,
        "price_annual_usd": 468,
        "price_annual_monthly_usd": 39,
        "max_users": 5,
        "max_projects": 25,
    },
    "workshop": {
        "code": "workshop",
        "name": "Design Workshop",
        "price_usd": 129,
        "price_annual_usd": 1236,
        "price_annual_monthly_usd": 103,
        "max_users": 20,
        "max_projects": 250,
    },
    "atelier": {
        "code": "atelier",
        "name": "Enterprise Atelier",
        "price_usd": 299,
        "price_annual_usd": 2868,
        "price_annual_monthly_usd": 239,
        "max_users": 100,
        "max_projects": 2000,
    },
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
    paddle_api_key: str = os.getenv("PADDLE_API_KEY", "")
    paddle_client_token: str = os.getenv("PADDLE_CLIENT_TOKEN", "")
    paddle_webhook_secret: str = os.getenv("PADDLE_WEBHOOK_SECRET", "")
    paddle_price_id_starter: str = ""
    paddle_price_id_workshop: str = ""
    paddle_price_id_atelier: str = ""
    paddle_price_id_starter_annual: str = ""
    paddle_price_id_workshop_annual: str = ""
    paddle_price_id_atelier_annual: str = ""
    resend_api_key: str = os.getenv("RESEND_API_KEY", "")
    resend_from_email: str = os.getenv("RESEND_FROM_EMAIL", "Sahaab Studio <noreply@sahaab.app>")
    resend_reply_to: str = os.getenv("RESEND_REPLY_TO", "hello@sahaab.app")
    support_email: str = os.getenv("SAHAAB_SUPPORT_EMAIL", "hello@sahaab.app")
    dry_run_provisioning: bool = os.getenv("SAHAAB_DRY_RUN", "1") == "1"

    @property
    def paddle_api_base(self) -> str:
        return "https://sandbox-api.paddle.com" if self.paddle_env == "sandbox" else "https://api.paddle.com"

    def price_id_for(self, plan_code: str, interval: str = "month") -> str:
        norm_interval = "year" if str(interval or "").strip().lower() in ("year", "annual", "yearly") else "month"
        if norm_interval == "year":
            mapping = {
                "starter": self.paddle_price_id_starter_annual,
                "workshop": self.paddle_price_id_workshop_annual,
                "atelier": self.paddle_price_id_atelier_annual,
            }
            return mapping.get(plan_code, self.paddle_price_id_workshop_annual)
        mapping = {
            "starter": self.paddle_price_id_starter,
            "workshop": self.paddle_price_id_workshop,
            "atelier": self.paddle_price_id_atelier,
        }
        return mapping.get(plan_code, self.paddle_price_id_workshop)


def get_settings() -> Settings:
    paddle_env = (os.getenv("PADDLE_ENV", "sandbox") or "sandbox").strip().lower()
    default_monthly = DEFAULT_LIVE_PRICE_IDS if paddle_env == "live" else DEFAULT_SANDBOX_PRICE_IDS
    default_annual = DEFAULT_LIVE_ANNUAL_PRICE_IDS if paddle_env == "live" else DEFAULT_SANDBOX_ANNUAL_PRICE_IDS
    return Settings(
        base_domain=os.getenv("SAHAAB_BASE_DOMAIN", "sahaab.app"),
        db_path=os.getenv("SAHAAB_CP_DB", "/tmp/sahaab-control-plane.sqlite3"),
        bench_dir=os.getenv("SAHAAB_BENCH_DIR", "/home/frappe/sahaab-bench"),
        db_root_username=os.getenv("MARIADB_ROOT_USER", "root"),
        db_root_password=os.getenv("MARIADB_ROOT_PASSWORD", ""),
        paddle_env=paddle_env,
        paddle_api_key=os.getenv("PADDLE_API_KEY", "").strip(),
        paddle_client_token=os.getenv("PADDLE_CLIENT_TOKEN", "").strip(),
        paddle_webhook_secret=os.getenv("PADDLE_WEBHOOK_SECRET", "").strip(),
        paddle_price_id_starter=os.getenv("PADDLE_PRICE_ID_STARTER", default_monthly["starter"]).strip(),
        paddle_price_id_workshop=os.getenv("PADDLE_PRICE_ID_WORKSHOP", default_monthly["workshop"]).strip(),
        paddle_price_id_atelier=os.getenv("PADDLE_PRICE_ID_ATELIER", default_monthly["atelier"]).strip(),
        paddle_price_id_starter_annual=os.getenv(
            "PADDLE_PRICE_ID_STARTER_ANNUAL", default_annual["starter"]
        ).strip(),
        paddle_price_id_workshop_annual=os.getenv(
            "PADDLE_PRICE_ID_WORKSHOP_ANNUAL", default_annual["workshop"]
        ).strip(),
        paddle_price_id_atelier_annual=os.getenv(
            "PADDLE_PRICE_ID_ATELIER_ANNUAL", default_annual["atelier"]
        ).strip(),
        resend_api_key=os.getenv("RESEND_API_KEY", "").strip(),
        resend_from_email=os.getenv("RESEND_FROM_EMAIL", "Sahaab Studio <noreply@sahaab.app>").strip(),
        resend_reply_to=os.getenv("RESEND_REPLY_TO", "hello@sahaab.app").strip(),
        support_email=os.getenv("SAHAAB_SUPPORT_EMAIL", "hello@sahaab.app").strip(),
        dry_run_provisioning=os.getenv("SAHAAB_DRY_RUN", "1") == "1",
    )

"""Sahaab Multi-Tenant SaaS Control Plane FastAPI App."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from urllib.parse import quote

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .config import PLANS, RESERVED_SLUGS, get_settings
from .models import get_conn, init_db, now_iso, trial_end_iso
from .provisioner import provision_bench_site, sync_tenant_subscription_to_site

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,31}$")


class ProvisionRequest(BaseModel):
    studio_name: str = Field(..., min_length=2, max_length=120)
    slug: str = Field(..., min_length=3, max_length=32)
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=160)
    password: str = Field(default="", max_length=128)
    plan_code: str = Field(default="workshop")
    language: str = Field(default="en")


class CheckoutRequest(BaseModel):
    tenant_slug: str
    plan_code: str
    return_url: str = ""
    cancel_url: str = ""


def verify_paddle_signature(raw_body: bytes, signature_header: str, secret: str) -> bool:
    if not secret:
        return False
    parts = dict(item.split("=", 1) for item in signature_header.split(";") if "=" in item)
    ts = parts.get("ts", "")
    h1 = parts.get("h1", "")
    if not ts or not h1:
        return False
    signed = f"{ts}:".encode("utf-8") + raw_body
    expected = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, h1)


def create_app() -> FastAPI:
    app = FastAPI(title="Sahaab Control Plane", version="1.0.0")

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        return JSONResponse(status_code=500, content={"detail": f"Server error: {str(exc)[:240]}"})

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "sahaab-control-plane"}

    @app.get("/api/v1/plans")
    def list_plans():
        return {"plans": list(PLANS.values())}

    @app.post("/api/v1/trials/provision")
    def provision_trial(payload: ProvisionRequest, background_tasks: BackgroundTasks):
        settings = get_settings()
        init_db(settings.db_path)

        slug = payload.slug.strip().lower()
        if not SLUG_RE.match(slug) or slug in RESERVED_SLUGS:
            raise HTTPException(status_code=400, detail="Invalid or reserved workspace subdomain slug.")
        if payload.plan_code not in PLANS:
            raise HTTPException(status_code=400, detail="Unknown plan_code.")
        if payload.password and len(payload.password.strip()) < 8:
            raise HTTPException(status_code=400, detail="Password must be at least 8 characters.")
        if not settings.dry_run_provisioning and not settings.db_root_password:
            raise HTTPException(
                status_code=503,
                detail="Provisioner database credentials are not configured yet on the server.",
            )

        plan = PLANS[payload.plan_code]
        trial_end = trial_end_iso(14)
        initial_status = "ready" if settings.dry_run_provisioning else "provisioning"

        with get_conn(settings.db_path) as conn:
            exists = conn.execute("SELECT slug, provisioning_status FROM tenants WHERE slug = ?", (slug,)).fetchone()
            if exists:
                if exists["provisioning_status"] == "failed":
                    conn.execute("DELETE FROM tenants WHERE slug = ?", (slug,))
                else:
                    raise HTTPException(status_code=409, detail="Workspace subdomain is already taken.")
            conn.execute(
                """
                INSERT INTO tenants
                (slug, studio_name, owner_name, owner_email, plan_code, subscription_status, provisioning_status, provisioning_error, language, max_users, max_projects, trial_ends_on, created_at)
                VALUES (?, ?, ?, ?, ?, 'trialing', ?, '', ?, ?, ?, ?, ?)
                """,
                (
                    slug,
                    payload.studio_name.strip(),
                    payload.full_name.strip(),
                    payload.email.strip().lower(),
                    payload.plan_code,
                    initial_status,
                    payload.language or "en",
                    plan["max_users"],
                    plan["max_projects"],
                    trial_end,
                    now_iso(),
                ),
            )

        if settings.dry_run_provisioning:
            res = provision_bench_site(
                settings, slug, payload.plan_code, payload.full_name.strip(),
                payload.email.strip().lower(), payload.password, payload.language or "en", trial_end
            )
        else:
            background_tasks.add_task(
                provision_bench_site,
                settings, slug, payload.plan_code, payload.full_name.strip(),
                payload.email.strip().lower(), payload.password, payload.language or "en", trial_end,
            )
            res = {"site_name": f"{slug}.{settings.base_domain}", "mode": "live", "status": "provisioning"}

        return {
            "slug": slug,
            "workspace_url": f"https://{slug}.{settings.base_domain}",
            "plan_code": payload.plan_code,
            "trial_ends_on": trial_end,
            "provisioning_status": initial_status,
            "provisioning": res,
        }

    @app.get("/api/v1/trials/status/{slug}")
    def get_trial_status(slug: str):
        settings = get_settings()
        init_db(settings.db_path)
        with get_conn(settings.db_path) as conn:
            row = conn.execute(
                "SELECT slug, studio_name, owner_email, plan_code, provisioning_status, provisioning_error, trial_ends_on FROM tenants WHERE slug = ?",
                (slug.lower(),),
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Workspace not found")
            data = dict(row)
            data["workspace_url"] = f"https://{data['slug']}.{settings.base_domain}"
            return data

    @app.get("/api/v1/tenants/{slug}")
    def get_tenant(slug: str):
        settings = get_settings()
        init_db(settings.db_path)
        with get_conn(settings.db_path) as conn:
            row = conn.execute("SELECT * FROM tenants WHERE slug = ?", (slug.lower(),)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Tenant not found")
            return dict(row)

    @app.get("/api/v1/billing/config")
    def billing_config(plan: str = "workshop", tenant: str = ""):
        settings = get_settings()
        init_db(settings.db_path)
        plan_code = plan if plan in PLANS else "workshop"
        plan_info = PLANS[plan_code]
        owner_email = ""
        studio_name = ""
        if tenant:
            with get_conn(settings.db_path) as conn:
                row = conn.execute("SELECT owner_email, studio_name FROM tenants WHERE slug = ?", (tenant.lower(),)).fetchone()
                if row:
                    owner_email = row["owner_email"]
                    studio_name = row["studio_name"]
        return {
            "paddle_env": settings.paddle_env,
            "client_token_configured": bool(settings.paddle_client_token),
            "client_token": settings.paddle_client_token,
            "price_id": settings.price_id_for(plan_code),
            "plan": plan_info,
            "tenant_slug": tenant.lower(),
            "owner_email": owner_email,
            "studio_name": studio_name,
        }

    @app.post("/api/v1/billing/checkout")
    def create_checkout(payload: CheckoutRequest):
        settings = get_settings()
        init_db(settings.db_path)
        if payload.plan_code not in PLANS:
            raise HTTPException(status_code=400, detail="Unknown plan_code")
        cancel = quote(payload.cancel_url or f"https://{settings.base_domain}/pricing", safe="")
        ret = quote(payload.return_url or f"https://{payload.tenant_slug}.{settings.base_domain}/desk/sahaab/subscription-billing?upgraded=1", safe="")
        return {
            "tenant_slug": payload.tenant_slug,
            "plan_code": payload.plan_code,
            "price_id": settings.price_id_for(payload.plan_code),
            "paddle_env": settings.paddle_env,
            "checkout_url": f"https://{settings.base_domain}/checkout?plan={payload.plan_code}&tenant={payload.tenant_slug}&return_url={ret}&cancel_url={cancel}",
        }

    @app.post("/api/v1/webhooks/paddle")
    async def paddle_webhook(request: Request, paddle_signature: str = Header(default="", alias="Paddle-Signature")):
        settings = get_settings()
        init_db(settings.db_path)
        raw = await request.body()
        if not verify_paddle_signature(raw, paddle_signature, settings.paddle_webhook_secret):
            raise HTTPException(status_code=401, detail="Invalid Paddle webhook signature")

        event = json.loads(raw.decode("utf-8"))
        event_id = str(event.get("event_id") or "")
        event_type = str(event.get("event_type") or "")
        custom = (event.get("data") or {}).get("custom_data") or {}
        slug = str(custom.get("tenant_slug") or "").lower()
        plan_code = str(custom.get("plan_code") or "")
        synced_status = None

        with get_conn(settings.db_path) as conn:
            if event_id and conn.execute("SELECT event_id FROM webhook_events WHERE event_id = ?", (event_id,)).fetchone():
                return {"ok": True, "duplicate": True}
            if event_id:
                conn.execute(
                    "INSERT INTO webhook_events (event_id, event_type, tenant_slug, received_at) VALUES (?, ?, ?, ?)",
                    (event_id, event_type, slug, now_iso()),
                )
            if slug and event_type in ("subscription.activated", "subscription.updated", "transaction.completed"):
                synced_status = "active"
                plan = PLANS.get(plan_code)
                if plan:
                    conn.execute(
                        "UPDATE tenants SET subscription_status='active', plan_code=?, max_users=?, max_projects=? WHERE slug=?",
                        (plan_code, plan["max_users"], plan["max_projects"], slug),
                    )
                else:
                    conn.execute("UPDATE tenants SET subscription_status='active' WHERE slug=?", (slug,))
            elif slug and event_type == "subscription.past_due":
                synced_status = "past_due"
                conn.execute("UPDATE tenants SET subscription_status='past_due' WHERE slug=?", (slug,))
            elif slug and event_type == "subscription.canceled":
                synced_status = "cancelled"
                conn.execute("UPDATE tenants SET subscription_status='cancelled' WHERE slug=?", (slug,))

        if slug and synced_status:
            sync_tenant_subscription_to_site(settings, slug, plan_code or None, synced_status)

        return {"ok": True, "event_type": event_type, "tenant_slug": slug, "subscription_status": synced_status}

    return app


app = create_app()

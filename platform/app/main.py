"""Sahaab Multi-Tenant SaaS Control Plane FastAPI App."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request as UrlRequest, urlopen

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .config import PLANS, RESERVED_SLUGS, Settings, get_settings
from .email_service import send_billing_lifecycle_email, send_contact_inquiry_emails
from .models import get_conn, init_db, now_iso, trial_end_iso
from .provisioner import provision_bench_site, sync_tenant_subscription_to_site

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,31}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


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
    interval: str = "month"
    return_url: str = ""
    cancel_url: str = ""


class PortalRequest(BaseModel):
    tenant_slug: str


class ContactRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=160)
    company: str = Field(default="", max_length=140)
    message: str = Field(..., min_length=5, max_length=4000)
    language: str = Field(default="en")
    website: str = Field(default="", max_length=200)  # Honeypot anti-spam field


def _norm_interval(interval: str | None) -> str:
    return "year" if str(interval or "").strip().lower() in ("year", "annual", "yearly") else "month"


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


def _create_paddle_portal_session(
    settings: Settings, customer_id: str, subscription_id: str = ""
) -> dict:
    """Create a temporary Paddle Customer Portal session via Paddle Billing API."""
    if not settings.paddle_api_key:
        raise HTTPException(
            status_code=503,
            detail="Paddle server API key (PADDLE_API_KEY) is not configured yet on the server.",
        )
    if not customer_id:
        raise HTTPException(
            status_code=400,
            detail="No active Paddle billing profile found for this workspace yet. Activate a paid plan first.",
        )
    body: dict = {}
    if subscription_id:
        body["subscription_ids"] = [subscription_id]

    url = f"{settings.paddle_api_base}/customers/{customer_id}/portal-sessions"
    req = UrlRequest(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {settings.paddle_api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "SahaabControlPlane/1.1",
        },
        method="POST",
    )
    try:
        with urlopen(req, timeout=20) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8")[:240]
        except Exception:
            pass
        raise HTTPException(status_code=502, detail=f"Paddle portal session request failed ({exc.code}): {err_body}")
    except (URLError, TimeoutError, ValueError, OSError) as exc:
        raise HTTPException(status_code=502, detail=f"Unable to reach Paddle API: {str(exc)[:180]}")

    data = payload.get("data") or {}
    urls = data.get("urls") or {}
    general = urls.get("general") or {}
    overview = general.get("overview") or ""
    if not overview:
        raise HTTPException(status_code=502, detail="Paddle did not return a customer portal URL.")
    return {
        "portal_url": overview,
        "subscriptions": urls.get("subscriptions") or [],
        "paddle_env": settings.paddle_env,
    }


def create_app() -> FastAPI:
    app = FastAPI(title="Sahaab Control Plane", version="1.2.0")

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        return JSONResponse(status_code=500, content={"detail": f"Server error: {str(exc)[:240]}"})

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "sahaab-control-plane"}

    @app.get("/api/v1/email/status")
    def email_status():
        settings = get_settings()
        return {
            "resend_configured": bool(settings.resend_api_key),
            "from_email": settings.resend_from_email,
            "support_email": settings.support_email,
        }

    @app.post("/api/v1/contact")
    def submit_contact(payload: ContactRequest):
        settings = get_settings()
        init_db(settings.db_path)

        # Silent success if honeypot field was filled by an automated bot
        if (payload.website or "").strip():
            return {"ok": True, "delivered": False}

        email = payload.email.strip().lower()
        if not EMAIL_RE.match(email):
            raise HTTPException(status_code=400, detail="Please enter a valid work email address.")

        name = payload.name.strip()
        company = payload.company.strip()
        message = payload.message.strip()
        language = (payload.language or "en").strip()

        email_res = send_contact_inquiry_emails(
            settings,
            name=name,
            email=email,
            company=company,
            message=message,
            language=language,
        )
        delivered = bool((email_res.get("internal") or {}).get("sent"))

        with get_conn(settings.db_path) as conn:
            conn.execute(
                """
                INSERT INTO contact_inquiries (name, email, company, message, language, email_sent, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (name, email, company, message, language, 1 if delivered else 0, now_iso()),
            )

        return {"ok": True, "delivered": delivered}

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
        studio_name = payload.studio_name.strip()
        full_name = payload.full_name.strip()
        owner_email = payload.email.strip().lower()
        lang = payload.language or "en"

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
                (slug, studio_name, owner_name, owner_email, plan_code, billing_cycle, subscription_status, provisioning_status, provisioning_error, language, max_users, max_projects, trial_ends_on, created_at)
                VALUES (?, ?, ?, ?, ?, 'month', 'trialing', ?, '', ?, ?, ?, ?, ?)
                """,
                (
                    slug,
                    studio_name,
                    full_name,
                    owner_email,
                    payload.plan_code,
                    initial_status,
                    lang,
                    plan["max_users"],
                    plan["max_projects"],
                    trial_end,
                    now_iso(),
                ),
            )

        if settings.dry_run_provisioning:
            res = provision_bench_site(
                settings, slug, payload.plan_code, full_name,
                owner_email, payload.password, lang, trial_end, studio_name=studio_name
            )
        else:
            background_tasks.add_task(
                provision_bench_site,
                settings, slug, payload.plan_code, full_name,
                owner_email, payload.password, lang, trial_end, studio_name=studio_name,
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
    def billing_config(plan: str = "workshop", tenant: str = "", interval: str = "month"):
        settings = get_settings()
        init_db(settings.db_path)
        plan_code = plan if plan in PLANS else "workshop"
        norm_interval = _norm_interval(interval)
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
            "interval": norm_interval,
            "price_id": settings.price_id_for(plan_code, norm_interval),
            "price_ids": {
                "month": settings.price_id_for(plan_code, "month"),
                "year": settings.price_id_for(plan_code, "year"),
            },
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
        norm_interval = _norm_interval(payload.interval)
        cancel = quote(payload.cancel_url or f"https://{settings.base_domain}/pricing", safe="")
        ret = quote(payload.return_url or f"https://{payload.tenant_slug}.{settings.base_domain}/desk/sahaab/subscription-billing?upgraded=1", safe="")
        return {
            "tenant_slug": payload.tenant_slug,
            "plan_code": payload.plan_code,
            "interval": norm_interval,
            "price_id": settings.price_id_for(payload.plan_code, norm_interval),
            "paddle_env": settings.paddle_env,
            "checkout_url": (
                f"https://{settings.base_domain}/checkout?plan={payload.plan_code}"
                f"&interval={norm_interval}&tenant={payload.tenant_slug}&return_url={ret}&cancel_url={cancel}"
            ),
        }

    @app.post("/api/v1/billing/portal")
    def create_portal(payload: PortalRequest):
        settings = get_settings()
        init_db(settings.db_path)
        slug = payload.tenant_slug.strip().lower()
        with get_conn(settings.db_path) as conn:
            row = conn.execute(
                "SELECT paddle_customer_id, paddle_subscription_id FROM tenants WHERE slug = ?",
                (slug,),
            ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Workspace not found.")
        return _create_paddle_portal_session(
            settings,
            customer_id=str(row["paddle_customer_id"] or ""),
            subscription_id=str(row["paddle_subscription_id"] or ""),
        )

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
        data = event.get("data") or {}
        custom = data.get("custom_data") or {}
        slug = str(custom.get("tenant_slug") or "").lower()
        plan_code = str(custom.get("plan_code") or "")
        customer_id = str(data.get("customer_id") or "")
        subscription_id = (
            str(data.get("id") or "")
            if event_type.startswith("subscription.")
            else str(data.get("subscription_id") or "")
        )
        billing_cycle_obj = data.get("billing_cycle") or {}
        interval = _norm_interval(custom.get("billing_cycle") or billing_cycle_obj.get("interval") or "month")
        period = data.get("current_billing_period") or {}
        period_end = str(period.get("ends_at") or "")[:10]
        synced_status = None
        tenant_row = None

        with get_conn(settings.db_path) as conn:
            if event_id and conn.execute("SELECT event_id FROM webhook_events WHERE event_id = ?", (event_id,)).fetchone():
                return {"ok": True, "duplicate": True}
            if event_id:
                conn.execute(
                    "INSERT INTO webhook_events (event_id, event_type, tenant_slug, received_at) VALUES (?, ?, ?, ?)",
                    (event_id, event_type, slug, now_iso()),
                )

            if not slug and (subscription_id or customer_id):
                match = conn.execute(
                    "SELECT slug, plan_code FROM tenants WHERE (paddle_subscription_id != '' AND paddle_subscription_id = ?) OR (paddle_customer_id != '' AND paddle_customer_id = ?) LIMIT 1",
                    (subscription_id, customer_id),
                ).fetchone()
                if match:
                    slug = match["slug"]
                    if not plan_code:
                        plan_code = match["plan_code"]

            if slug and event_type in ("subscription.created", "subscription.activated", "subscription.updated", "transaction.completed"):
                synced_status = "active"
                plan = PLANS.get(plan_code)
                if plan:
                    conn.execute(
                        """
                        UPDATE tenants
                        SET subscription_status='active',
                            plan_code=?,
                            billing_cycle=?,
                            max_users=?,
                            max_projects=?,
                            paddle_customer_id=CASE WHEN ?!='' THEN ? ELSE paddle_customer_id END,
                            paddle_subscription_id=CASE WHEN ?!='' THEN ? ELSE paddle_subscription_id END,
                            current_period_end=CASE WHEN ?!='' THEN ? ELSE current_period_end END
                        WHERE slug=?
                        """,
                        (
                            plan_code,
                            interval,
                            plan["max_users"],
                            plan["max_projects"],
                            customer_id,
                            customer_id,
                            subscription_id,
                            subscription_id,
                            period_end,
                            period_end,
                            slug,
                        ),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE tenants
                        SET subscription_status='active',
                            billing_cycle=?,
                            paddle_customer_id=CASE WHEN ?!='' THEN ? ELSE paddle_customer_id END,
                            paddle_subscription_id=CASE WHEN ?!='' THEN ? ELSE paddle_subscription_id END,
                            current_period_end=CASE WHEN ?!='' THEN ? ELSE current_period_end END
                        WHERE slug=?
                        """,
                        (interval, customer_id, customer_id, subscription_id, subscription_id, period_end, period_end, slug),
                    )
            elif slug and event_type in ("subscription.past_due", "subscription.paused"):
                synced_status = "past_due" if event_type == "subscription.past_due" else "paused"
                conn.execute("UPDATE tenants SET subscription_status=? WHERE slug=?", (synced_status, slug))
            elif slug and event_type == "subscription.canceled":
                synced_status = "cancelled"
                conn.execute("UPDATE tenants SET subscription_status='cancelled' WHERE slug=?", (slug,))

            if slug:
                row = conn.execute(
                    "SELECT studio_name, owner_name, owner_email, plan_code, billing_cycle, current_period_end, language FROM tenants WHERE slug = ?",
                    (slug,),
                ).fetchone()
                if row:
                    tenant_row = dict(row)

        if slug and synced_status:
            sync_tenant_subscription_to_site(
                settings,
                slug,
                plan_code or None,
                synced_status,
                billing_cycle=interval,
                paddle_customer_id=customer_id or None,
                paddle_subscription_id=subscription_id or None,
                current_period_end=period_end or None,
            )

        # Send transactional billing lifecycle emails on key state transitions
        if tenant_row and event_type in ("subscription.activated", "subscription.past_due", "subscription.canceled"):
            kind_map = {
                "subscription.activated": "activated",
                "subscription.past_due": "past_due",
                "subscription.canceled": "cancelled",
            }
            send_billing_lifecycle_email(
                settings,
                event_kind=kind_map[event_type],
                owner_name=tenant_row["owner_name"],
                owner_email=tenant_row["owner_email"],
                studio_name=tenant_row["studio_name"],
                slug=slug,
                plan_code=tenant_row["plan_code"],
                billing_cycle=tenant_row["billing_cycle"],
                current_period_end=tenant_row["current_period_end"],
                language=tenant_row["language"],
            )

        return {
            "ok": True,
            "event_type": event_type,
            "tenant_slug": slug,
            "subscription_status": synced_status,
            "paddle_customer_id": customer_id,
            "paddle_subscription_id": subscription_id,
        }

    return app


app = create_app()

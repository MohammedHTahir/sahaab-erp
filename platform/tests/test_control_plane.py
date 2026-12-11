"""Unit tests for Sahaab Control Plane: Provisioning, Paddle Billing, Customer Portal & Resend Emails."""

from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path

from fastapi.testclient import TestClient

from app import email_service, main as cp_main
from app.main import create_app


def _sign(payload: bytes, secret: str, ts: str = "1733688000") -> str:
    sig = hmac.new(secret.encode("utf-8"), f"{ts}:".encode("utf-8") + payload, hashlib.sha256).hexdigest()
    return f"ts={ts};h1={sig}"


def test_provision_checkout_portal_paddle_and_resend_emails(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "cp.sqlite3"
    secret = "pdl_test_signing_secret_unit"
    monkeypatch.setenv("SAHAAB_CP_DB", str(db_file))
    monkeypatch.setenv("SAHAAB_DRY_RUN", "1")
    monkeypatch.setenv("PADDLE_WEBHOOK_SECRET", secret)
    monkeypatch.setenv("PADDLE_API_KEY", "unit_test_paddle_api_key")
    monkeypatch.setenv("RESEND_API_KEY", "unit_test_resend_api_key")
    monkeypatch.setenv("SAHAAB_SUPPORT_EMAIL", "hello@sahaab.app")

    sent_emails: list[dict] = []

    def fake_send_resend(settings, *, to, subject, html, text="", reply_to="", tags=None):
        sent_emails.append({
            "to": to,
            "subject": subject,
            "reply_to": reply_to,
            "tags": tags or [],
            "has_rtl": 'dir="rtl"' in html,
        })
        return {"sent": True, "id": f"re_msg_{len(sent_emails)}"}

    monkeypatch.setattr(email_service, "send_resend_email", fake_send_resend)

    client = TestClient(create_app())

    assert client.get("/health").status_code == 200
    assert len(client.get("/api/v1/plans").json()["plans"]) == 3
    estatus = client.get("/api/v1/email/status").json()
    assert estatus["resend_configured"] is True
    assert estatus["support_email"] == "hello@sahaab.app"

    # Contact form sends internal alert + prospect confirmation & persists to SQLite
    c_ok = client.post("/api/v1/contact", json={
        "name": "Omar Haddad",
        "email": "omar@atelier-haddad.example",
        "company": "Atelier Haddad",
        "message": "We build 40 walnut staircases per year and need AutoCAD DXF to CNC cutlists.",
        "language": "ar",
    })
    assert c_ok.status_code == 200 and c_ok.json()["delivered"] is True
    assert len(sent_emails) == 2
    assert sent_emails[0]["to"] == "hello@sahaab.app"
    assert sent_emails[0]["reply_to"] == "omar@atelier-haddad.example"
    assert sent_emails[1]["to"] == "omar@atelier-haddad.example"
    assert sent_emails[1]["has_rtl"] is True

    # Honeypot spam submissions silently skipped (0 emails sent)
    before_spam = len(sent_emails)
    spam = client.post("/api/v1/contact", json={
        "name": "Bot",
        "email": "bot@spam.example",
        "message": "Buy cheap links",
        "website": "https://spam.example",
    })
    assert spam.status_code == 200 and spam.json()["delivered"] is False
    assert len(sent_emails) == before_spam

    # Reject reserved slug
    bad = client.post("/api/v1/trials/provision", json={
        "studio_name": "Admin Studio",
        "slug": "admin",
        "full_name": "Test Owner",
        "email": "owner@example.com",
        "plan_code": "workshop",
    })
    assert bad.status_code == 400

    # Provision valid studio workspace (dispatches Arabic RTL welcome email)
    ok = client.post("/api/v1/trials/provision", json={
        "studio_name": "Atelier Noor Staircases",
        "slug": "atelier-noor",
        "full_name": "Layla Mansoor",
        "email": "layla@atelier-noor.example",
        "plan_code": "starter",
        "language": "ar",
    })
    assert ok.status_code == 200
    assert ok.json()["workspace_url"] == "https://atelier-noor.sahaab.app"
    assert sent_emails[-1]["to"] == "layla@atelier-noor.example"
    assert sent_emails[-1]["has_rtl"] is True

    # Duplicate slug rejected
    dup = client.post("/api/v1/trials/provision", json={
        "studio_name": "Atelier Noor 2",
        "slug": "atelier-noor",
        "full_name": "Other",
        "email": "other@example.com",
        "plan_code": "starter",
    })
    assert dup.status_code == 409

    # Billing config returns both monthly and annual price IDs
    bcfg_m = client.get("/api/v1/billing/config?plan=atelier&interval=month&tenant=atelier-noor")
    bcfg_y = client.get("/api/v1/billing/config?plan=atelier&interval=year&tenant=atelier-noor")
    assert bcfg_m.status_code == 200 and bcfg_y.status_code == 200
    assert bcfg_m.json()["price_id"] != bcfg_y.json()["price_id"]
    assert bcfg_y.json()["interval"] == "year"

    # Checkout URL includes interval=year and clean cancel_url
    chk = client.post("/api/v1/billing/checkout", json={
        "tenant_slug": "atelier-noor",
        "plan_code": "atelier",
        "interval": "year",
        "cancel_url": "https://atelier-noor.sahaab.app/desk/sahaab/subscription-billing?cancelled=1",
    })
    assert chk.status_code == 200
    assert "interval=year" in chk.json()["checkout_url"]
    assert "cancel_url=" in chk.json()["checkout_url"]

    # Portal rejected cleanly before customer has a paid Paddle customer_id
    assert client.post("/api/v1/billing/portal", json={"tenant_slug": "atelier-noor"}).status_code == 400

    # Unsigned webhook rejected
    payload = json.dumps({
        "event_id": "evt_1001",
        "event_type": "subscription.activated",
        "data": {
            "id": "sub_01test123",
            "customer_id": "ctm_01test456",
            "billing_cycle": {"interval": "year", "frequency": 1},
            "current_billing_period": {"ends_at": "2027-12-10T00:00:00Z"},
            "custom_data": {"tenant_slug": "atelier-noor", "plan_code": "atelier", "billing_cycle": "year"},
        },
    }).encode("utf-8")
    assert client.post("/api/v1/webhooks/paddle", content=payload).status_code == 401

    # Valid signed Paddle webhook upgrades tenant & sends activation email
    wh = client.post("/api/v1/webhooks/paddle", content=payload, headers={"Paddle-Signature": _sign(payload, secret)})
    assert wh.status_code == 200
    tenant = client.get("/api/v1/tenants/atelier-noor").json()
    assert tenant["subscription_status"] == "active"
    assert tenant["plan_code"] == "atelier"
    assert tenant["billing_cycle"] == "year"
    assert tenant["paddle_customer_id"] == "ctm_01test456"
    assert tenant["paddle_subscription_id"] == "sub_01test123"
    assert sent_emails[-1]["to"] == "layla@atelier-noor.example"
    assert "Enterprise Atelier" in sent_emails[-1]["subject"]

    # Customer Portal session creation works once customer_id is saved
    called = {}

    def fake_portal(settings, customer_id, subscription_id=""):
        called["customer_id"] = customer_id
        called["subscription_id"] = subscription_id
        return {"portal_url": "https://customer-portal.paddle.com/cpl_test", "subscriptions": [], "paddle_env": "live"}

    monkeypatch.setattr(cp_main, "_create_paddle_portal_session", fake_portal)
    portal = client.post("/api/v1/billing/portal", json={"tenant_slug": "atelier-noor"})
    assert portal.status_code == 200
    assert called == {"customer_id": "ctm_01test456", "subscription_id": "sub_01test123"}

    # Portal cancellation webhook WITHOUT custom_data matches by paddle_subscription_id & sends cancel email
    cancel_payload = json.dumps({
        "event_id": "evt_1002",
        "event_type": "subscription.canceled",
        "data": {"id": "sub_01test123", "customer_id": "ctm_01test456"},
    }).encode("utf-8")
    cwh = client.post("/api/v1/webhooks/paddle", content=cancel_payload, headers={"Paddle-Signature": _sign(cancel_payload, secret)})
    assert cwh.status_code == 200
    assert client.get("/api/v1/tenants/atelier-noor").json()["subscription_status"] == "cancelled"
    assert "cancelled" in sent_emails[-1]["subject"].lower()

"""Unit tests for Sahaab Control Plane: Provisioning, Paddle Billing, Customer Portal & Resend Emails."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from pathlib import Path

from fastapi.testclient import TestClient

from app import email_service, main as cp_main
from app.main import create_app


def _sign(payload: bytes, secret: str, ts: str = "1733688000") -> str:
    sig = hmac.new(secret.encode("utf-8"), f"{ts}:".encode("utf-8") + payload, hashlib.sha256).hexdigest()
    return f"ts={ts};h1={sig}"


def _sign_whop(payload: bytes, secret: str, msg_id: str = "msg_whop_test_1", ts: str | None = None) -> dict[str, str]:
    ts = ts or str(int(time.time()))
    signed = f"{msg_id}.{ts}.".encode("utf-8") + payload
    sig_b64 = base64.b64encode(hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).digest()).decode("ascii")
    return {
        "webhook-id": msg_id,
        "webhook-timestamp": ts,
        "webhook-signature": f"v1,{sig_b64}",
    }


def test_provision_checkout_portal_paddle_and_resend_emails(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "cp.sqlite3"
    secret = "pdl_test_signing_secret_unit"
    monkeypatch.setenv("SAHAAB_CP_DB", str(db_file))
    monkeypatch.setenv("SAHAAB_DRY_RUN", "1")
    monkeypatch.setenv("BILLING_PROVIDER", "paddle")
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


def test_whop_billing_checkout_webhook_portal_and_emails(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "cp_whop.sqlite3"
    whop_secret = "ws_unit_test_secret_sahaab_12345"
    monkeypatch.setenv("SAHAAB_CP_DB", str(db_file))
    monkeypatch.setenv("SAHAAB_DRY_RUN", "1")
    monkeypatch.setenv("BILLING_PROVIDER", "whop")
    monkeypatch.setenv("WHOP_API_KEY", "whop_unit_test_api_key")
    monkeypatch.setenv("WHOP_WEBHOOK_SECRET", whop_secret)
    monkeypatch.setenv("WHOP_PLAN_ID_STARTER", "plan_unit_starter_m")
    monkeypatch.setenv("WHOP_PLAN_ID_WORKSHOP", "plan_unit_workshop_m")
    monkeypatch.setenv("WHOP_PLAN_ID_ATELIER", "plan_unit_atelier_m")
    monkeypatch.setenv("WHOP_PLAN_ID_STARTER_ANNUAL", "plan_unit_starter_y")
    monkeypatch.setenv("WHOP_PLAN_ID_WORKSHOP_ANNUAL", "plan_unit_workshop_y")
    monkeypatch.setenv("WHOP_PLAN_ID_ATELIER_ANNUAL", "plan_unit_atelier_y")
    monkeypatch.setenv("RESEND_API_KEY", "unit_test_resend_key")

    sent_emails: list[dict] = []

    def fake_send_resend(settings, *, to, subject, html, text="", reply_to="", tags=None):
        sent_emails.append({"to": to, "subject": subject, "html": html})
        return {"sent": True, "id": f"re_whop_{len(sent_emails)}"}

    monkeypatch.setattr(email_service, "send_resend_email", fake_send_resend)

    client = TestClient(create_app())

    # Provision studio workspace
    p = client.post("/api/v1/trials/provision", json={
        "studio_name": "Cedar & Brass Millwork",
        "slug": "cedar-brass",
        "full_name": "Tariq Al-Mansour",
        "email": "tariq@cedarbrass.example",
        "plan_code": "starter",
        "language": "en",
    })
    assert p.status_code == 200

    # Billing config returns Whop provider & distinct monthly/annual plan IDs
    cfg_m = client.get("/api/v1/billing/config?plan=atelier&interval=month&tenant=cedar-brass").json()
    cfg_y = client.get("/api/v1/billing/config?plan=atelier&interval=year&tenant=cedar-brass").json()
    assert cfg_m["billing_provider"] == "whop"
    assert cfg_m["whop_configured"] is True
    assert cfg_m["whop_plan_id"] == "plan_unit_atelier_m"
    assert cfg_y["whop_plan_id"] == "plan_unit_atelier_y"

    # Whop hosted checkout session creation
    captured: dict = {}

    def fake_whop_checkout(settings, *, plan_id, redirect_url, metadata):
        captured["plan_id"] = plan_id
        captured["redirect_url"] = redirect_url
        captured["metadata"] = metadata
        return {
            "checkout_id": "ch_unit_123",
            "purchase_url": "https://whop.com/checkout/plan_unit_atelier_y?session=ch_unit_123",
            "plan_id": plan_id,
            "provider": "whop",
        }

    monkeypatch.setattr(cp_main, "_create_whop_checkout_configuration", fake_whop_checkout)
    sess = client.post("/api/v1/billing/whop-session", json={
        "tenant_slug": "cedar-brass",
        "plan_code": "atelier",
        "interval": "year",
        "email": "tariq@cedarbrass.example",
    })
    assert sess.status_code == 200
    assert sess.json()["purchase_url"].startswith("https://whop.com/checkout/")
    assert captured["plan_id"] == "plan_unit_atelier_y"
    assert captured["metadata"]["tenant_slug"] == "cedar-brass"
    assert captured["metadata"]["plan_code"] == "atelier"
    assert captured["metadata"]["billing_cycle"] == "year"

    # Unsigned Whop webhook rejected with 401
    act_payload = json.dumps({
        "id": "msg_act_001",
        "type": "membership.activated",
        "data": {
            "id": "mem_whop_999",
            "user": {"id": "user_whop_777"},
            "plan": {"id": "plan_unit_atelier_y"},
            "renewal_period_end": "2027-12-12T00:00:00Z",
            "metadata": {"tenant_slug": "cedar-brass", "plan_code": "atelier", "billing_cycle": "year"},
        },
    }).encode("utf-8")
    assert client.post("/api/v1/webhooks/whop", content=act_payload).status_code == 401

    # Valid signed Whop membership.activated webhook upgrades tenant & sends Resend activation email
    headers = _sign_whop(act_payload, whop_secret, msg_id="msg_act_001")
    r_act = client.post("/api/v1/webhooks/whop", content=act_payload, headers=headers)
    assert r_act.status_code == 200
    assert r_act.json()["duplicate"] is False

    # Replay same webhook ID is safely deduplicated
    r_dup = client.post("/api/v1/webhooks/whop", content=act_payload, headers=headers)
    assert r_dup.status_code == 200 and r_dup.json()["duplicate"] is True

    tenant = client.get("/api/v1/tenants/cedar-brass").json()
    assert tenant["billing_provider"] == "whop"
    assert tenant["subscription_status"] == "active"
    assert tenant["plan_code"] == "atelier"
    assert tenant["billing_cycle"] == "year"
    assert tenant["whop_user_id"] == "user_whop_777"
    assert tenant["whop_membership_id"] == "mem_whop_999"
    assert "Enterprise Atelier" in sent_emails[-1]["subject"]

    # Portal resolves Whop membership manage_url
    monkeypatch.setattr(
        cp_main,
        "_create_whop_portal_session",
        lambda settings, membership_id="": {"portal_url": f"https://whop.com/orders/{membership_id}", "provider": "whop"},
    )
    portal = client.post("/api/v1/billing/portal", json={"tenant_slug": "cedar-brass"})
    assert portal.status_code == 200
    assert portal.json()["portal_url"] == "https://whop.com/orders/mem_whop_999"

    # Payment failed email mentions Whop (not Paddle)
    fail_payload = json.dumps({
        "id": "msg_fail_002",
        "type": "payment.failed",
        "data": {"membership_id": "mem_whop_999", "user_id": "user_whop_777"},
    }).encode("utf-8")
    r_fail = client.post("/api/v1/webhooks/whop", content=fail_payload, headers=_sign_whop(fail_payload, whop_secret, msg_id="msg_fail_002"))
    assert r_fail.status_code == 200
    assert client.get("/api/v1/tenants/cedar-brass").json()["subscription_status"] == "past_due"
    assert "Whop" in sent_emails[-1]["html"]
    assert "Paddle" not in sent_emails[-1]["html"]

    # Deactivation without metadata matches via whop_membership_id & marks cancelled
    deact_payload = json.dumps({
        "id": "msg_deact_003",
        "type": "membership.deactivated",
        "data": {"id": "mem_whop_999", "user": {"id": "user_whop_777"}},
    }).encode("utf-8")
    r_deact = client.post("/api/v1/webhooks/whop", content=deact_payload, headers=_sign_whop(deact_payload, whop_secret, msg_id="msg_deact_003"))
    assert r_deact.status_code == 200
    assert client.get("/api/v1/tenants/cedar-brass").json()["subscription_status"] == "cancelled"
    assert "cancelled" in sent_emails[-1]["subject"].lower()

"""Unit tests for Sahaab Multi-Tenant Control Plane, Annual Pricing, Customer Portal & Paddle Webhooks."""

from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path

from fastapi.testclient import TestClient

from app import main as cp_main
from app.main import create_app


def _sign(payload: bytes, secret: str, ts: str = "1733688000") -> str:
    sig = hmac.new(secret.encode("utf-8"), f"{ts}:".encode("utf-8") + payload, hashlib.sha256).hexdigest()
    return f"ts={ts};h1={sig}"


def test_provision_checkout_portal_and_signed_paddle_webhook(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "cp.sqlite3"
    secret = "pdl_test_signing_secret_unit"
    monkeypatch.setenv("SAHAAB_CP_DB", str(db_file))
    monkeypatch.setenv("SAHAAB_DRY_RUN", "1")
    monkeypatch.setenv("PADDLE_WEBHOOK_SECRET", secret)
    monkeypatch.setenv("PADDLE_API_KEY", "unit_test_paddle_api_key")

    client = TestClient(create_app())

    assert client.get("/health").status_code == 200
    assert len(client.get("/api/v1/plans").json()["plans"]) == 3

    # Reject reserved slug
    bad = client.post("/api/v1/trials/provision", json={
        "studio_name": "Admin Studio",
        "slug": "admin",
        "full_name": "Test Owner",
        "email": "owner@example.com",
        "plan_code": "workshop",
    })
    assert bad.status_code == 400

    # Provision valid studio workspace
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

    # Duplicate slug rejected
    dup = client.post("/api/v1/trials/provision", json={
        "studio_name": "Atelier Noor 2",
        "slug": "atelier-noor",
        "full_name": "Other",
        "email": "other@example.com",
        "plan_code": "starter",
    })
    assert dup.status_code == 409

    # Billing config returns both monthly and annual Sandbox price IDs
    bcfg_m = client.get("/api/v1/billing/config?plan=atelier&interval=month&tenant=atelier-noor")
    bcfg_y = client.get("/api/v1/billing/config?plan=atelier&interval=year&tenant=atelier-noor")
    assert bcfg_m.status_code == 200 and bcfg_y.status_code == 200
    assert bcfg_m.json()["price_id"] != bcfg_y.json()["price_id"]
    assert bcfg_y.json()["interval"] == "year"
    assert bcfg_y.json()["owner_email"] == "layla@atelier-noor.example"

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
    pre_portal = client.post("/api/v1/billing/portal", json={"tenant_slug": "atelier-noor"})
    assert pre_portal.status_code == 400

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

    # Valid signed Paddle webhook upgrades tenant & persists customer_id + subscription_id + billing_cycle
    wh = client.post("/api/v1/webhooks/paddle", content=payload, headers={"Paddle-Signature": _sign(payload, secret)})
    assert wh.status_code == 200
    tenant = client.get("/api/v1/tenants/atelier-noor").json()
    assert tenant["subscription_status"] == "active"
    assert tenant["plan_code"] == "atelier"
    assert tenant["billing_cycle"] == "year"
    assert tenant["max_users"] == 100
    assert tenant["paddle_customer_id"] == "ctm_01test456"
    assert tenant["paddle_subscription_id"] == "sub_01test123"
    assert tenant["current_period_end"] == "2027-12-10"

    # Customer Portal session creation works once customer_id is saved (mocking Paddle HTTP call)
    called = {}

    def fake_portal(settings, customer_id, subscription_id=""):
        called["customer_id"] = customer_id
        called["subscription_id"] = subscription_id
        return {"portal_url": "https://sandbox-customer-portal.paddle.com/cpl_test", "subscriptions": [], "paddle_env": "sandbox"}

    monkeypatch.setattr(cp_main, "_create_paddle_portal_session", fake_portal)
    portal = client.post("/api/v1/billing/portal", json={"tenant_slug": "atelier-noor"})
    assert portal.status_code == 200
    assert portal.json()["portal_url"].startswith("https://")
    assert called == {"customer_id": "ctm_01test456", "subscription_id": "sub_01test123"}

    # Portal cancellation webhook WITHOUT custom_data still matches by paddle_subscription_id
    cancel_payload = json.dumps({
        "event_id": "evt_1002",
        "event_type": "subscription.canceled",
        "data": {"id": "sub_01test123", "customer_id": "ctm_01test456"},
    }).encode("utf-8")
    cwh = client.post("/api/v1/webhooks/paddle", content=cancel_payload, headers={"Paddle-Signature": _sign(cancel_payload, secret)})
    assert cwh.status_code == 200
    assert client.get("/api/v1/tenants/atelier-noor").json()["subscription_status"] == "cancelled"

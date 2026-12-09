"""Unit tests for Sahaab Multi-Tenant Control Plane & Paddle Webhook Verification."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


def test_provision_checkout_and_signed_paddle_webhook(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "cp.sqlite3"
    secret = "pdl_test_signing_secret_unit"
    monkeypatch.setenv("SAHAAB_CP_DB", str(db_file))
    monkeypatch.setenv("SAHAAB_DRY_RUN", "1")
    monkeypatch.setenv("PADDLE_WEBHOOK_SECRET", secret)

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
    body = ok.json()
    assert body["workspace_url"] == "https://atelier-noor.sahaab.app"

    # Duplicate slug rejected
    dup = client.post("/api/v1/trials/provision", json={
        "studio_name": "Atelier Noor 2",
        "slug": "atelier-noor",
        "full_name": "Other",
        "email": "other@example.com",
        "plan_code": "starter",
    })
    assert dup.status_code == 409

    # Billing config returns Paddle environment & Sandbox price ID
    bcfg = client.get("/api/v1/billing/config?plan=atelier&tenant=atelier-noor")
    assert bcfg.status_code == 200
    assert bcfg.json()["plan"]["code"] == "atelier"
    assert bcfg.json()["price_id"].startswith("pri_")
    assert bcfg.json()["owner_email"] == "layla@atelier-noor.example"

    # Checkout URL includes clean cancel_url
    chk = client.post("/api/v1/billing/checkout", json={
        "tenant_slug": "atelier-noor",
        "plan_code": "atelier",
        "cancel_url": "https://atelier-noor.sahaab.app/desk/sahaab/subscription-billing?cancelled=1",
    })
    assert chk.status_code == 200
    assert "cancel_url=" in chk.json()["checkout_url"]

    # Unsigned webhook rejected
    payload = json.dumps({
        "event_id": "evt_1001",
        "event_type": "subscription.activated",
        "data": {"custom_data": {"tenant_slug": "atelier-noor", "plan_code": "atelier"}},
    }).encode("utf-8")
    assert client.post("/api/v1/webhooks/paddle", content=payload).status_code == 401

    # Valid signed Paddle webhook upgrades tenant to active Enterprise Atelier
    ts = "1733688000"
    sig = hmac.new(secret.encode("utf-8"), f"{ts}:".encode("utf-8") + payload, hashlib.sha256).hexdigest()
    wh = client.post(
        "/api/v1/webhooks/paddle",
        content=payload,
        headers={"Paddle-Signature": f"ts={ts};h1={sig}"},
    )
    assert wh.status_code == 200
    tenant = client.get("/api/v1/tenants/atelier-noor").json()
    assert tenant["subscription_status"] == "active"
    assert tenant["plan_code"] == "atelier"
    assert tenant["max_users"] == 100

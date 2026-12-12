"""Tenant Subscription, Plan Limits & Billing Portal API for Sahaab SaaS (Whop / Paddle)."""

from __future__ import annotations

from datetime import date
import json
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

import frappe
from frappe import _
from frappe.utils import cint


SAHAAB_PLANS = [
    {
        "code": "starter",
        "name": "Starter Studio",
        "price_monthly_usd": 49,
        "price_annual_usd": 468,
        "price_annual_monthly_usd": 39,
        "max_users": 5,
        "max_projects": 25,
        "highlights": [
            "Browser 3D CAD Studio (.DXF, .OBJ, .STL, .GLB)",
            "Parametric Staircases, Furniture & Cabinetry",
            "1-Click Cutlists, BOMs & Client Quotations",
            "41 Languages with full Arabic/Persian RTL",
        ],
    },
    {
        "code": "workshop",
        "name": "Design Workshop",
        "price_monthly_usd": 129,
        "price_annual_usd": 1236,
        "price_annual_monthly_usd": 103,
        "max_users": 20,
        "max_projects": 250,
        "highlights": [
            "Everything in Starter Studio",
            "CadQuery + FreeCAD Precision .DWG/.STEP/.IGES Engine",
            "Workshop CNC Work Orders, Stock & Purchasing",
            "Site Surveys, Installations, Snags & Mobile App",
        ],
    },
    {
        "code": "atelier",
        "name": "Enterprise Atelier",
        "price_monthly_usd": 299,
        "price_annual_usd": 2868,
        "price_annual_monthly_usd": 239,
        "max_users": 100,
        "max_projects": 2000,
        "highlights": [
            "Everything in Design Workshop",
            "Multi-Showroom & Multi-Workshop Accounting",
            "Sahaab Flow AI Copilot (20 Audited Studio Tools)",
            "Dedicated SLA, Custom Print Branding & Priority CAD Workers",
        ],
    },
]


def _trial_days_left(trial_ends_on: str) -> int | None:
    if not trial_ends_on:
        return None
    try:
        return (date.fromisoformat(trial_ends_on[:10]) - date.today()).days
    except ValueError:
        return None


@frappe.whitelist()
def get_billing_summary() -> dict:
    if not frappe.session.user or frappe.session.user == "Guest":
        frappe.throw(_("Authentication required"), frappe.AuthenticationError)

    conf = frappe.local.conf or {}
    plan_code = str(conf.get("sahaab_plan_code") or "trial")
    status = str(conf.get("sahaab_subscription_status") or "trialing")
    billing_cycle = str(conf.get("sahaab_billing_cycle") or "month")
    trial_ends_on = str(conf.get("sahaab_trial_ends_on") or "")
    current_period_end = str(conf.get("sahaab_current_period_end") or "")
    days_left = _trial_days_left(trial_ends_on) if status == "trialing" else None
    max_users = cint(conf.get("sahaab_max_users") or 5)
    max_projects = cint(conf.get("sahaab_max_projects") or 25)
    active_users = frappe.db.count("User", {"enabled": 1, "user_type": "System User", "name": ["not in", ["Administrator", "Guest"]]})
    active_projects = frappe.db.count("Interior Design Project")

    return {
        "plan_code": plan_code,
        "billing_cycle": billing_cycle,
        "subscription_status": status,
        "trial_ends_on": trial_ends_on,
        "trial_days_left": days_left,
        "is_trial_expired": bool(status == "trialing" and days_left is not None and days_left < 0),
        "current_period_end": current_period_end,
        "has_billing_portal": bool(
            conf.get("sahaab_has_billing_portal")
            or conf.get("sahaab_whop_membership_id")
            or conf.get("sahaab_paddle_customer_id")
        ),
        "billing_provider": str(conf.get("sahaab_billing_provider") or "whop"),
        "usage": {
            "users": active_users,
            "max_users": max_users,
            "projects": active_projects,
            "max_projects": max_projects,
        },
        "plans": SAHAAB_PLANS,
        "control_plane_url": str(conf.get("sahaab_control_plane_url") or "https://sahaab.app"),
    }


@frappe.whitelist(methods=["POST"])
def create_upgrade_checkout(plan_code: str, interval: str = "month") -> dict:
    """Request an upgrade checkout URL from Sahaab Control Plane with clean cancel_url."""
    if not frappe.session.user or frappe.session.user == "Guest":
        frappe.throw(_("Authentication required"), frappe.AuthenticationError)

    norm_interval = "year" if str(interval or "").strip().lower() in ("year", "annual", "yearly") else "month"
    conf = frappe.local.conf or {}
    cp_url = str(conf.get("sahaab_control_plane_url") or "https://sahaab.app").rstrip("/")
    tenant_slug = str(conf.get("sahaab_tenant_slug") or "")
    site_host = frappe.utils.get_url().rstrip("/")
    return_url = f"{site_host}/desk/sahaab/subscription-billing?upgraded=1"
    cancel_url = f"{site_host}/desk/sahaab/subscription-billing?cancelled=1"

    if not tenant_slug:
        return {
            "checkout_url": (
                f"{cp_url}/checkout?plan={plan_code}&interval={norm_interval}"
                f"&return_url={quote(return_url, safe='')}&cancel_url={quote(cancel_url, safe='')}"
            ),
            "mode": "hosted_direct",
        }

    payload = json.dumps({
        "tenant_slug": tenant_slug,
        "plan_code": plan_code,
        "interval": norm_interval,
        "return_url": return_url,
        "cancel_url": cancel_url,
    }).encode("utf-8")
    req = Request(
        f"{cp_url}/api/v1/billing/checkout",
        data=payload,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, ValueError, OSError) as exc:
        frappe.throw(_("Unable to start billing checkout: {0}").format(str(exc)[:200]))


@frappe.whitelist(methods=["POST"])
def create_billing_portal_session() -> dict:
    """Create a billing customer portal session link for invoices, cards & cancellation."""
    if not frappe.session.user or frappe.session.user == "Guest":
        frappe.throw(_("Authentication required"), frappe.AuthenticationError)

    conf = frappe.local.conf or {}
    cp_url = str(conf.get("sahaab_control_plane_url") or "https://sahaab.app").rstrip("/")
    tenant_slug = str(conf.get("sahaab_tenant_slug") or "")
    if not tenant_slug:
        frappe.throw(_("Billing portal is available on provisioned studio workspaces after activating a paid plan."))

    payload = json.dumps({"tenant_slug": tenant_slug}).encode("utf-8")
    req = Request(
        f"{cp_url}/api/v1/billing/portal",
        data=payload,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except HTTPError as exc:
        detail = ""
        try:
            body = json.loads(exc.read().decode("utf-8"))
            detail = body.get("detail") or ""
        except Exception:
            pass
        frappe.throw(detail or _("Billing portal is available after activating a paid plan."))
    except (URLError, TimeoutError, ValueError, OSError) as exc:
        frappe.throw(_("Unable to open billing portal: {0}").format(str(exc)[:200]))

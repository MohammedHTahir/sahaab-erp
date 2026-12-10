"""SaaS tenant resource limits & trial/subscription enforcement for Sahaab studios."""

from __future__ import annotations

from datetime import date

import frappe
from frappe import _

RESOURCE_CONFIG = {
    "enabled_users": {
        "doctype": "User",
        "fallback_key": "sahaab_max_users",
        "filters": {"enabled": 1, "user_type": "System User", "name": ["not in", ["Administrator", "Guest"]]},
    },
    "customers": {
        "doctype": "Customer",
        "fallback_key": None,
        "filters": {"disabled": 0},
    },
    "design_projects": {
        "doctype": "Interior Design Project",
        "fallback_key": "sahaab_max_projects",
        "filters": {"status": ["!=", "Cancelled"]},
    },
}


def is_trial_expired(conf: dict | None = None) -> bool:
    conf = conf if conf is not None else (frappe.get_site_config() or {})
    status = str(conf.get("sahaab_subscription_status") or "").strip().lower()
    if status != "trialing":
        return False
    trial_end_str = str(conf.get("sahaab_trial_ends_on") or "").strip()
    if not trial_end_str:
        return False
    try:
        return date.today() > date.fromisoformat(trial_end_str[:10])
    except ValueError:
        return False


def _check_subscription_active(conf: dict):
    status = str(conf.get("sahaab_subscription_status") or "").strip().lower()
    if status in ("cancelled", "paused"):
        frappe.throw(
            _("Your Sahaab subscription is {0}. Reactivate your plan in Subscription & Billing to create new records.").format(
                _(status)
            ),
            frappe.ValidationError,
        )
    if is_trial_expired(conf):
        frappe.throw(
            _("Your 14-day Sahaab free trial has ended. Upgrade in Subscription & Billing to continue creating new records."),
            frappe.ValidationError,
        )


def _check_limit(metric: str, label: str):
    if getattr(frappe.flags, "in_install", False) or getattr(frappe.flags, "in_migrate", False):
        return
    conf = frappe.get_site_config() or {}
    # Only enforce subscription status on SaaS tenant sites that declare a tenant slug
    if conf.get("sahaab_tenant_slug"):
        _check_subscription_active(conf)

    limits = conf.get("sahaab_plan_limits") or {}
    cfg = RESOURCE_CONFIG[metric]
    max_val = limits.get(metric)
    if max_val is None and cfg.get("fallback_key"):
        max_val = conf.get(cfg["fallback_key"])
    if max_val is None:
        return
    if not frappe.db.exists("DocType", cfg["doctype"]):
        return
    current = int(frappe.db.count(cfg["doctype"], cfg["filters"]))
    if current >= int(max_val):
        frappe.throw(
            _("Plan limit reached for {0} ({1}/{2}). Upgrade your Sahaab plan in Subscription & Billing.").format(
                _(label), current, max_val
            ),
            frappe.ValidationError,
        )


def enforce_user_limit(doc, method=None):
    if getattr(doc, "user_type", None) == "System User" and doc.name not in {"Administrator", "Guest"}:
        _check_limit("enabled_users", "Studio Users")


def enforce_customer_limit(doc, method=None):
    _check_limit("customers", "Client Accounts")


def enforce_design_project_limit(doc, method=None):
    _check_limit("design_projects", "Active Design Projects")

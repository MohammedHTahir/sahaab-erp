"""SaaS tenant resource limits for Sahaab studios."""

from __future__ import annotations

import frappe
from frappe import _

RESOURCE_CONFIG = {
    "enabled_users": {
        "doctype": "User",
        "filters": {"enabled": 1, "user_type": "System User", "name": ["not in", ["Administrator", "Guest"]]},
    },
    "customers": {
        "doctype": "Customer",
        "filters": {"disabled": 0},
    },
    "design_projects": {
        "doctype": "Interior Design Project",
        "filters": {"status": ["!=", "Cancelled"]},
    },
}


def _check_limit(metric: str, label: str):
    if getattr(frappe.flags, "in_install", False) or getattr(frappe.flags, "in_migrate", False):
        return
    conf = frappe.get_site_config() or {}
    limits = conf.get("sahaab_plan_limits") or {}
    max_val = limits.get(metric)
    if max_val is None:
        return
    cfg = RESOURCE_CONFIG[metric]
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
